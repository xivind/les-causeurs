"""The model client: one interface for every model call, and an OpenAI-compatible client."""

import logging
from dataclasses import replace
from typing import Protocol

import openai
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion, ChatCompletionMessage, ChatCompletionMessageParam

from causeurs.catalog.records import MODEL_LIST_TIMEOUT_SECONDS, MODEL_TIMEOUT_SECONDS
from causeurs.facts.chat import ChatMessage, ChatRequest, ChatResult
from causeurs.prompts.tokens import estimate_tokens
from causeurs.texts.errors import (
    CALL_NOT_CONNECTED,
    CALL_OVER_BUDGET,
    CALL_STATUS,
    CALL_TIMED_OUT,
)

logger = logging.getLogger(__name__)

_SERVER_ERROR = 500
_BAD_REQUEST = 400


class ModelCallError(Exception):
    """A model call failed; str(error) says why, without any prompt text."""

    def __init__(self, reason: str, *, retryable: bool = False, budget: bool = False) -> None:
        super().__init__(reason)
        self.retryable = retryable
        self.budget = budget


class _ReasoningRefused(ModelCallError):
    """The endpoint refused the reasoning_effort field."""


PAYMENT_REQUIRED = 402
BUDGET_WORDS = ("budget", "credit")


def is_budget_error(status_code: int, text: str) -> bool:
    """Whether the endpoint says the budget or the credits are spent."""
    return status_code == PAYMENT_REQUIRED or any(word in text.casefold() for word in BUDGET_WORDS)


def _innermost(error: BaseException) -> BaseException:
    """The deepest exception behind a connection failure, by cause, else context."""
    found = error
    while found.__cause__ is not None:
        found = found.__cause__
    if found is error and error.__context__ is not None:
        found = error.__context__
    return found


class ModelClient(Protocol):
    async def chat(self, request: ChatRequest) -> ChatResult: ...

    async def models(self) -> list[str]: ...


def _to_param(message: ChatMessage) -> ChatCompletionMessageParam:
    if message.role == "system":
        return {"role": "system", "content": message.content}
    if message.role == "user":
        return {"role": "user", "content": message.content}
    return {"role": "assistant", "content": message.content}


def _cached_tokens(response: ChatCompletion) -> int:
    usage = response.usage
    if usage is None:
        return 0
    details = usage.prompt_tokens_details
    if details is not None and details.cached_tokens is not None:
        return details.cached_tokens
    deepseek_hits = getattr(usage, "prompt_cache_hit_tokens", None)
    return deepseek_hits if isinstance(deepseek_hits, int) else 0


def _reasoning_tokens(response: ChatCompletion) -> int:
    usage = response.usage
    if usage is None:
        return 0
    details = usage.completion_tokens_details
    if details is not None and details.reasoning_tokens is not None:
        return details.reasoning_tokens
    return 0


def _reasoning_text(message: ChatCompletionMessage) -> str:
    for field in ("reasoning_content", "reasoning"):
        value = getattr(message, field, None)
        if isinstance(value, str) and value:
            return value
    return ""


class OpenAIModelClient:
    """Calls an OpenAI-compatible endpoint. Our retry rule: one retry on a timeout or a 5xx."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = MODEL_TIMEOUT_SECONDS,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self._client = client or AsyncOpenAI(
            base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0
        )
        self._refused_efforts: set[tuple[str, str | None]] = set()

    async def chat(self, request: ChatRequest) -> ChatResult:
        """One call. A model may refuse one reasoning effort and take another, so only the one it
        refused is left out from then on, and every result made without it says so."""
        asked = (request.model, request.reasoning_effort)
        if asked not in self._refused_efforts:
            try:
                return await self._call_with_retry(request)
            except _ReasoningRefused:
                self._refused_efforts.add(asked)
                logger.info(
                    "Model refuses reasoning_effort %s, sent without it from now: %s",
                    request.reasoning_effort,
                    request.model,
                )
        result = await self._call_with_retry(replace(request, reasoning_effort=None))
        return replace(result, refused_effort=request.reasoning_effort)

    async def models(self) -> list[str]:
        """The ids the endpoint's /v1/models returns for the key, sorted without regard to case."""
        try:
            response = await self._client.models.list(timeout=MODEL_LIST_TIMEOUT_SECONDS)
        except openai.APITimeoutError as error:
            raise ModelCallError(CALL_TIMED_OUT) from error
        except openai.APIStatusError as error:
            raise ModelCallError(CALL_STATUS.format(status=error.status_code)) from error
        except openai.APIConnectionError as error:
            cause = _innermost(error)
            reason = str(cause) or type(cause).__name__
            raise ModelCallError(CALL_NOT_CONNECTED.format(reason=reason)) from error
        return sorted((model.id for model in response.data), key=str.casefold)

    async def _call_with_retry(self, request: ChatRequest) -> ChatResult:
        try:
            return await self._call(request)
        except ModelCallError as error:
            if not error.retryable:
                raise
            logger.info("Retrying model call after: %s", error)
            return await self._call(request)

    async def _call(self, request: ChatRequest) -> ChatResult:
        try:
            response = await self._client.chat.completions.create(
                model=request.model,
                messages=[_to_param(message) for message in request.messages],
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                response_format=openai.omit if request.plain_text else {"type": "json_object"},
                extra_body=(
                    {"reasoning_effort": request.reasoning_effort}
                    if request.reasoning_effort
                    else None
                ),
            )
        except openai.APITimeoutError as error:
            raise ModelCallError(CALL_TIMED_OUT, retryable=True) from error
        except openai.APIStatusError as error:
            text = f"{error.message} {error.body}"
            if is_budget_error(error.status_code, text):
                raise ModelCallError(
                    CALL_OVER_BUDGET.format(status=error.status_code), budget=True
                ) from error
            if (
                error.status_code == _BAD_REQUEST
                and request.reasoning_effort is not None
                and "reasoning" in text.casefold()
            ):
                raise _ReasoningRefused(CALL_STATUS.format(status=error.status_code)) from error
            retryable = error.status_code >= _SERVER_ERROR
            raise ModelCallError(
                CALL_STATUS.format(status=error.status_code), retryable=retryable
            ) from error
        except openai.APIConnectionError as error:
            cause = _innermost(error)
            reason = str(cause) or type(cause).__name__
            raise ModelCallError(CALL_NOT_CONNECTED.format(reason=reason)) from error
        choice = response.choices[0] if response.choices else None
        finish_reason = choice.finish_reason if choice is not None else None
        logger.debug("Model call finished: %s, finish_reason %s", request.model, finish_reason)
        if finish_reason == "length":
            logger.warning("Model reply cut off at its length limit: %s", request.model)
        text = (choice.message.content if choice is not None else None) or ""
        usage = response.usage
        if usage is None:
            logger.warning("Model response had no usage; tokens estimated")
            prompt_text = "".join(message.content for message in request.messages)
            return ChatResult(
                text,
                estimate_tokens(prompt_text),
                estimate_tokens(text),
                finish_reason=finish_reason,
                reasoning_text=_reasoning_text(choice.message) if choice is not None else "",
            )
        return ChatResult(
            text,
            usage.prompt_tokens,
            usage.completion_tokens,
            _cached_tokens(response),
            _reasoning_tokens(response),
            finish_reason,
            _reasoning_text(choice.message) if choice is not None else "",
        )
