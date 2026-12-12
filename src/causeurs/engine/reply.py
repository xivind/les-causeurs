"""One turn's outcome: the model call, one repair attempt, and the tokens both cost."""

from dataclasses import dataclass
from typing import Literal

from causeurs.facts.chat import ChatMessage, ChatRequest, ChatResult
from causeurs.llm.client import ModelCallError, ModelClient
from causeurs.prompts.reply import REPAIR_TEXT, Reply, ReplyError, parse_reply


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
) -> ReplyOutcome:
    return ReplyOutcome(
        None,
        _usage(*results),
        failure=failure,
        detail=detail,
        reasoning_text=_reasoning_text(*results),
        reasoning_dropped=_dropped(*results),
    )


async def _repair(
    client: ModelClient, request: ChatRequest, first: ChatResult, error: ReplyError
) -> ReplyOutcome:
    repair = ChatRequest(
        model=request.model,
        messages=(
            *request.messages,
            ChatMessage("assistant", first.text),
            ChatMessage("user", REPAIR_TEXT.format(error=error)),
        ),
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        reasoning_effort=request.reasoning_effort,
    )
    try:
        second = await client.chat(repair)
    except ModelCallError as call_error:
        return _failed("budget" if call_error.budget else "call", str(call_error), first)
    both = (first, second)
    if second.finish_reason == "length":
        return _failed("cut_off", "cut off", *both)
    if not second.text:
        return _failed("call", f"empty response (finish_reason: {second.finish_reason})", *both)
    try:
        reply = parse_reply(second.text)
    except ReplyError as second_error:
        return _failed("invalid", str(second_error), *both)
    return ReplyOutcome(
        reply,
        _usage(*both),
        reasoning_text=_reasoning_text(*both),
        reasoning_dropped=_dropped(*both),
    )


async def get_reply(client: ModelClient, request: ChatRequest) -> ReplyOutcome:
    """Call the model; if the reply does not validate, ask once more with the reason."""
    try:
        result = await client.chat(request)
    except ModelCallError as error:
        return _failed("budget" if error.budget else "call", str(error))
    if result.finish_reason == "length":
        return _failed("cut_off", "cut off", result)
    if not result.text:
        return _failed("call", f"empty response (finish_reason: {result.finish_reason})", result)
    try:
        reply = parse_reply(result.text)
    except ReplyError as error:
        return await _repair(client, request, result, error)
    return ReplyOutcome(
        reply,
        _usage(result),
        reasoning_text=_reasoning_text(result),
        reasoning_dropped=_dropped(result),
    )
