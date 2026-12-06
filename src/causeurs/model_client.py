"""The model client: one interface for every model call, and an OpenAI-compatible client."""

import logging
import math
from dataclasses import dataclass
from typing import Literal, Protocol

import openai
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from causeurs.settings import MODEL_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)

_SERVER_ERROR = 500


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: tuple[ChatMessage, ...]
    temperature: float
    max_tokens: int
    reasoning_effort: str | None = None


@dataclass(frozen=True)
class ChatResult:
    text: str
    prompt_tokens: int
    completion_tokens: int


class ModelCallError(Exception):
    """A model call failed; str(error) says why, without any prompt text."""

    def __init__(self, reason: str, *, retryable: bool = False) -> None:
        super().__init__(reason)
        self.retryable = retryable


class ModelClient(Protocol):
    async def chat(self, request: ChatRequest) -> ChatResult: ...


def estimate_tokens(text: str) -> int:
    """Rough token count from text length, for responses that report no usage."""
    return math.ceil(len(text) / 4)


def _to_param(message: ChatMessage) -> ChatCompletionMessageParam:
    if message.role == "system":
        return {"role": "system", "content": message.content}
    if message.role == "user":
        return {"role": "user", "content": message.content}
    return {"role": "assistant", "content": message.content}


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

    async def chat(self, request: ChatRequest) -> ChatResult:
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
                response_format={"type": "json_object"},
                extra_body=(
                    {"reasoning_effort": request.reasoning_effort}
                    if request.reasoning_effort
                    else None
                ),
            )
        except openai.APITimeoutError as error:
            raise ModelCallError("timed out", retryable=True) from error
        except openai.APIStatusError as error:
            retryable = error.status_code >= _SERVER_ERROR
            raise ModelCallError(f"HTTP {error.status_code}", retryable=retryable) from error
        except openai.APIConnectionError as error:
            raise ModelCallError("connection failed") from error
        text = response.choices[0].message.content if response.choices else None
        if not text:
            raise ModelCallError("empty response")
        if response.usage is None:
            logger.warning("Model response had no usage; tokens estimated")
            prompt_text = "".join(message.content for message in request.messages)
            return ChatResult(text, estimate_tokens(prompt_text), estimate_tokens(text))
        return ChatResult(text, response.usage.prompt_tokens, response.usage.completion_tokens)
