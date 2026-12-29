"""One turn's outcome: the model call, one repair attempt, and the tokens both cost."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

from causeurs.facts.chat import ChatMessage, ChatRequest, ChatResult
from causeurs.llm.client import ModelCallError, ModelClient
from causeurs.prompts.guard import GuardVerdict, parse_verdict
from causeurs.prompts.reply import Reply, ReplyError, parse_reply
from causeurs.prompts.tidying import Tidied, parse_tidied
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.texts import failures as texts
from causeurs.texts.prompt import REPAIR_TEXT

Failure = Literal["call", "invalid", "budget", "cut_off"]


@dataclass(frozen=True)
class UsageNumbers:
    """The tokens one turn cost, cached prompt tokens counted apart."""

    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    reasoning_tokens: int = 0


def _why(failure: Failure | None, detail: str | None, usage: UsageNumbers) -> str:
    """Why a call gave nothing the app can use, in words; empty when it did."""
    if failure is None:
        return ""
    if failure == "cut_off":
        return texts.CUT_OFF.format(
            tokens=usage.completion_tokens, reasoning=usage.reasoning_tokens
        )
    return texts.NOT_VALID if failure == "invalid" else texts.CALL_FAILED.format(detail=detail)


def too_long(text: str, limit: int) -> str:
    """What is wrong with a text over that many tokens, in words; empty when it fits."""
    tokens = estimate_tokens(text)
    return texts.TOO_LONG.format(tokens=tokens, limit=limit) if tokens > limit else ""


@dataclass(frozen=True)
class ReplyOutcome:
    """What one turn produced. reply is None when the turn failed; detail then says why."""

    reply: Reply | None
    usage: UsageNumbers
    failure: Failure | None = None
    detail: str | None = None
    reasoning_text: str = ""
    refused_effort: str | None = None

    @property
    def why(self) -> str:
        return _why(self.failure, self.detail, self.usage)


@dataclass(frozen=True)
class TidiedOutcome:
    """What one tidying call produced. tidied is None when the call failed; detail then says why."""

    tidied: Tidied | None
    usage: UsageNumbers
    failure: Failure | None = None
    detail: str | None = None
    reasoning_text: str = ""
    refused_effort: str | None = None

    @property
    def why(self) -> str:
        return _why(self.failure, self.detail, self.usage)


@dataclass(frozen=True)
class TextOutcome:
    """What one plain-text call produced. text is None when there is none to use."""

    text: str | None
    usage: UsageNumbers
    failure: Failure | None = None
    detail: str | None = None
    reasoning_text: str = ""
    refused_effort: str | None = None

    @property
    def why(self) -> str:
        """Why there is no text, in words; empty when there is."""
        if self.failure == "invalid":
            return self.detail or ""
        return _why(self.failure, self.detail, self.usage)

    @property
    def answered(self) -> bool:
        """Whether the model answered at all, usable or not."""
        return self.failure not in ("call", "budget")


@dataclass(frozen=True)
class VerdictOutcome:
    """What the guard said. verdict is None when the call failed; detail then says why."""

    verdict: GuardVerdict | None
    usage: UsageNumbers
    failure: Failure | None = None
    detail: str | None = None

    @property
    def why(self) -> str:
        return _why(self.failure, self.detail, self.usage)

    @property
    def logged(self) -> str:
        """Why, for the log: with what was wrong in a reply that did not parse."""
        return f"{self.why} ({self.detail})" if self.failure == "invalid" else self.why

    @property
    def answered(self) -> bool:
        """Whether the model answered at all, usable or not."""
        return self.failure not in ("call", "budget")


@dataclass(frozen=True)
class RepairBudget:
    """How a repair call is fitted under the salon's cap: reserve its tokens, then release them."""

    reserve: Callable[[int], bool]
    release: Callable[[int], None]


Parsed = TypeVar("Parsed")


@dataclass(frozen=True)
class _Attempt(Generic[Parsed]):
    """One call, and one repair if the reply did not parse: the value and what both cost."""

    value: Parsed | None
    usage: UsageNumbers
    failure: Failure | None = None
    detail: str | None = None
    reasoning_text: str = ""
    refused_effort: str | None = None


def _usage(*results: ChatResult) -> UsageNumbers:
    return UsageNumbers(
        sum(result.prompt_tokens for result in results),
        sum(result.cached_tokens for result in results),
        sum(result.completion_tokens for result in results),
        sum(result.reasoning_tokens for result in results),
    )


def _reasoning_text(*results: ChatResult) -> str:
    return "\n\n".join(text for text in (result.reasoning_text for result in results) if text)


def _refused(*results: ChatResult) -> str | None:
    """The reasoning effort the model refused, as it was sent."""
    return next((r.refused_effort for r in results if r.refused_effort is not None), None)


def _failed(
    failure: Failure,
    detail: str | None,
    *results: ChatResult,
) -> _Attempt[Any]:
    return _Attempt(
        None,
        _usage(*results),
        failure=failure,
        detail=detail,
        reasoning_text=_reasoning_text(*results),
        refused_effort=_refused(*results),
    )


def _empty(result: ChatResult) -> str:
    return texts.EMPTY_REPLY.format(reason=result.finish_reason)


def _is_json(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict | list)
    except ValueError:
        return False


def _read(
    result: ChatResult, parse: Callable[[str], Parsed], *earlier: ChatResult
) -> _Attempt[Parsed]:
    """One result, read: a cut-off or empty reply fails, unparseable text is invalid."""
    results = (*earlier, result)
    if result.finish_reason == "length":
        return _failed("cut_off", None, *results)
    if not result.text:
        return _failed("call", _empty(result), *results)
    try:
        value = parse(result.text)
    except ReplyError as error:
        return _Attempt(
            None,
            _usage(*results),
            failure="invalid",
            detail=str(error),
            reasoning_text=_reasoning_text(*results),
            refused_effort=_refused(*results),
        )
    return _Attempt(
        value,
        _usage(*results),
        reasoning_text=_reasoning_text(*results),
        refused_effort=_refused(*results),
    )


async def _attempt(
    client: ModelClient,
    request: ChatRequest,
    parse: Callable[[str], Parsed],
    budget: RepairBudget,
) -> _Attempt[Parsed]:
    """Call the model; if the reply does not parse, ask once more if the repair fits the cap."""
    try:
        result = await client.chat(request)
    except ModelCallError as error:
        return _failed("budget" if error.budget else "call", str(error))
    first = _read(result, parse)
    if first.failure != "invalid":
        return first
    repair = ChatRequest(
        model=request.model,
        messages=(
            *request.messages,
            ChatMessage("assistant", result.text),
            ChatMessage("user", REPAIR_TEXT.format(error=first.detail)),
        ),
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        reasoning_effort=request.reasoning_effort,
    )
    amount = reservation(repair)
    if not budget.reserve(amount):
        return first
    try:
        second = await client.chat(repair)
    except ModelCallError as call_error:
        return _failed("budget" if call_error.budget else "call", str(call_error), result)
    finally:
        budget.release(amount)
    return _read(second, parse, result)


async def get_reply(
    client: ModelClient, request: ChatRequest, budget: RepairBudget
) -> ReplyOutcome:
    """Call the model; if the reply does not validate, ask once more if the repair fits the cap."""
    attempt = await _attempt(client, request, parse_reply, budget)
    return ReplyOutcome(
        attempt.value,
        attempt.usage,
        failure=attempt.failure,
        detail=attempt.detail,
        reasoning_text=attempt.reasoning_text,
        refused_effort=attempt.refused_effort,
    )


async def get_tidied(
    client: ModelClient, request: ChatRequest, budget: RepairBudget
) -> TidiedOutcome:
    """Call the model for tidied notes; an invalid answer is repaired as a reply is."""
    attempt = await _attempt(client, request, parse_tidied, budget)
    return TidiedOutcome(
        attempt.value,
        attempt.usage,
        failure=attempt.failure,
        detail=attempt.detail,
        reasoning_text=attempt.reasoning_text,
        refused_effort=attempt.refused_effort,
    )


async def get_text(client: ModelClient, request: ChatRequest) -> TextOutcome:
    """Call the model for plain text: nothing to parse, so nothing to repair. An empty reply is
    none, and neither is JSON, which some models send whatever they are asked for."""
    try:
        result = await client.chat(request)
    except ModelCallError as error:
        return TextOutcome(
            None,
            UsageNumbers(0, 0, 0),
            failure="budget" if error.budget else "call",
            detail=str(error),
        )
    text = result.text.strip()
    failure: Failure | None = None
    detail = None
    if result.finish_reason == "length":
        failure = "cut_off"
    elif not text:
        failure, detail = "invalid", _empty(result)
    elif _is_json(text):
        failure, detail = "invalid", texts.JSON_NOT_TEXT
    return TextOutcome(
        text if failure is None else None,
        _usage(result),
        failure=failure,
        detail=detail,
        reasoning_text=_reasoning_text(result),
        refused_effort=_refused(result),
    )


async def get_verdict(
    client: ModelClient, request: ChatRequest, budget: RepairBudget
) -> VerdictOutcome:
    """Ask the guard about one message; an invalid verdict is repaired as a reply is."""
    attempt = await _attempt(client, request, parse_verdict, budget)
    return VerdictOutcome(
        attempt.value,
        attempt.usage,
        failure=attempt.failure,
        detail=attempt.detail,
    )
