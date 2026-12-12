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


@dataclass(frozen=True)
class ReplyOutcome:
    """What one turn produced. reply is None when the turn failed; detail then says why."""

    reply: Reply | None
    usage: UsageNumbers
    failure: Literal["call", "invalid"] | None = None
    detail: str | None = None
    reasoning_text: str = ""


def _usage(result: ChatResult) -> UsageNumbers:
    return UsageNumbers(result.prompt_tokens, result.cached_tokens, result.completion_tokens)


async def get_reply(client: ModelClient, request: ChatRequest) -> ReplyOutcome:
    """Call the model; if the reply does not validate, ask once more with the reason."""
    try:
        result = await client.chat(request)
    except ModelCallError as error:
        return ReplyOutcome(None, UsageNumbers(0, 0, 0), failure="call", detail=str(error))
    try:
        reply = parse_reply(result.text)
    except ReplyError as error:
        repair = ChatRequest(
            model=request.model,
            messages=(
                *request.messages,
                ChatMessage("assistant", result.text),
                ChatMessage("user", REPAIR_TEXT.format(error=error)),
            ),
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            reasoning_effort=request.reasoning_effort,
        )
        try:
            second = await client.chat(repair)
        except ModelCallError as call_error:
            return ReplyOutcome(
                None,
                _usage(result),
                failure="call",
                detail=str(call_error),
                reasoning_text=result.reasoning_text,
            )
        usage = UsageNumbers(
            result.prompt_tokens + second.prompt_tokens,
            result.cached_tokens + second.cached_tokens,
            result.completion_tokens + second.completion_tokens,
        )
        reasoning_text = "\n\n".join(
            text for text in (result.reasoning_text, second.reasoning_text) if text
        )
        try:
            return ReplyOutcome(parse_reply(second.text), usage, reasoning_text=reasoning_text)
        except ReplyError as second_error:
            return ReplyOutcome(
                None,
                usage,
                failure="invalid",
                detail=str(second_error),
                reasoning_text=reasoning_text,
            )
    return ReplyOutcome(reply, _usage(result), reasoning_text=result.reasoning_text)
