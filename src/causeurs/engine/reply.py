"""One turn's outcome: the model call, one repair attempt, and the tokens both cost."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

from causeurs.facts.chat import ChatMessage, ChatRequest, ChatResult
from causeurs.llm.client import ModelCallError, ModelClient
from causeurs.prompts.guard import GuardVerdict, parse_verdict
from causeurs.prompts.reply import Reply, ReplyError, parse_reply
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.texts.prompt import REPAIR_TEXT
from causeurs.texts.toasts import (
    SUMMARY_CALL_FAILED,
    SUMMARY_CUT_OFF,
    SUMMARY_EMPTY,
    SUMMARY_TOO_LONG,
)


@dataclass(frozen=True)
class UsageNumbers:
    """The tokens one turn cost, cached prompt tokens counted apart."""

    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    reasoning_tokens: int = 0


@dataclass(frozen=True)
class ReplyOutcome:
    """What one turn produced. reply is None when the turn failed; detail then says why."""

    reply: Reply | None
    usage: UsageNumbers
    failure: Literal["call", "invalid", "budget", "cut_off"] | None = None
    detail: str | None = None
    reasoning_text: str = ""
    reasoning_dropped: bool = False


@dataclass(frozen=True)
class TextOutcome:
    """What one plain-text call produced. text is None when the call failed; detail says why."""

    text: str | None
    usage: UsageNumbers
    failure: Literal["call", "invalid", "budget", "cut_off"] | None = None
    detail: str | None = None
    reasoning_text: str = ""
    reasoning_dropped: bool = False

    def lost_because(self, limit: int) -> str:
        """Why there is no summary to keep, in words; empty when the text is good."""
        if self.text is not None:
            tokens = estimate_tokens(self.text)
            return SUMMARY_TOO_LONG.format(tokens=tokens, limit=limit) if tokens > limit else ""
        if self.failure == "cut_off":
            return SUMMARY_CUT_OFF.format(
                tokens=self.usage.completion_tokens, reasoning=self.usage.reasoning_tokens
            )
        return SUMMARY_CALL_FAILED


@dataclass(frozen=True)
class VerdictOutcome:
    """What the guard said. verdict is None when the call failed; detail then says why."""

    verdict: GuardVerdict | None
    usage: UsageNumbers
    failure: Literal["call", "invalid", "budget", "cut_off"] | None = None
    detail: str | None = None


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
    failure: Literal["call", "invalid", "budget", "cut_off"] | None = None
    detail: str | None = None
    reasoning_text: str = ""
    reasoning_dropped: bool = False


def _usage(*results: ChatResult) -> UsageNumbers:
    return UsageNumbers(
        sum(result.prompt_tokens for result in results),
        sum(result.cached_tokens for result in results),
        sum(result.completion_tokens for result in results),
        sum(result.reasoning_tokens for result in results),
    )


def _reasoning_text(*results: ChatResult) -> str:
    return "\n\n".join(text for text in (result.reasoning_text for result in results) if text)


def _dropped(*results: ChatResult) -> bool:
    return any(result.reasoning_dropped for result in results)


def _failed(
    failure: Literal["call", "invalid", "budget", "cut_off"],
    detail: str,
    *results: ChatResult,
) -> _Attempt[Any]:
    return _Attempt(
        None,
        _usage(*results),
        failure=failure,
        detail=detail,
        reasoning_text=_reasoning_text(*results),
        reasoning_dropped=_dropped(*results),
    )


def _read(
    result: ChatResult, parse: Callable[[str], Parsed], *earlier: ChatResult
) -> _Attempt[Parsed]:
    """One result, read: a cut-off or empty reply fails, unparseable text is invalid."""
    results = (*earlier, result)
    if result.finish_reason == "length":
        return _failed("cut_off", "cut off", *results)
    if not result.text:
        return _failed("call", f"empty response (finish_reason: {result.finish_reason})", *results)
    try:
        value = parse(result.text)
    except ReplyError as error:
        return _Attempt(
            None,
            _usage(*results),
            failure="invalid",
            detail=str(error),
            reasoning_text=_reasoning_text(*results),
            reasoning_dropped=_dropped(*results),
        )
    return _Attempt(
        value,
        _usage(*results),
        reasoning_text=_reasoning_text(*results),
        reasoning_dropped=_dropped(*results),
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
        reasoning_dropped=attempt.reasoning_dropped,
    )


async def get_text(client: ModelClient, request: ChatRequest) -> TextOutcome:
    """Call the model for plain text: nothing to parse, so nothing to repair."""
    try:
        result = await client.chat(request)
    except ModelCallError as error:
        return TextOutcome(
            None,
            UsageNumbers(0, 0, 0),
            failure="budget" if error.budget else "call",
            detail=str(error),
        )
    usage = _usage(result)
    reasoning_text = _reasoning_text(result)
    reasoning_dropped = _dropped(result)

    def failed(failure: Literal["call", "cut_off"], detail: str) -> TextOutcome:
        return TextOutcome(
            None,
            usage,
            failure=failure,
            detail=detail,
            reasoning_text=reasoning_text,
            reasoning_dropped=reasoning_dropped,
        )

    if result.finish_reason == "length":
        return failed("cut_off", "cut off")
    if not result.text:
        return failed("call", f"empty response (finish_reason: {result.finish_reason})")
    text = result.text.strip()
    if not text:
        return failed("call", SUMMARY_EMPTY)
    return TextOutcome(
        text,
        usage,
        reasoning_text=reasoning_text,
        reasoning_dropped=reasoning_dropped,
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
