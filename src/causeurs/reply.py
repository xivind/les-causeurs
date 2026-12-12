"""One turn's outcome: the model call, one repair attempt, and the tokens both cost."""

from dataclasses import dataclass
from typing import Literal

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.llm.client import ModelCallError, ModelClient
from causeurs.prompts.reply import REPAIR_TEXT, Reply, ReplyError, parse_reply


@dataclass(frozen=True)
class ReplyOutcome:
    """What one turn produced. reply is None when the turn failed; detail then says why."""

    reply: Reply | None
    prompt_tokens: int
    completion_tokens: int
    failure: Literal["call", "invalid"] | None = None
    detail: str | None = None


async def get_reply(client: ModelClient, request: ChatRequest) -> ReplyOutcome:
    """Call the model; if the reply does not validate, ask once more with the reason."""
    try:
        result = await client.chat(request)
    except ModelCallError as error:
        return ReplyOutcome(None, 0, 0, failure="call", detail=str(error))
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
                result.prompt_tokens,
                result.completion_tokens,
                failure="call",
                detail=str(call_error),
            )
        prompt_tokens = result.prompt_tokens + second.prompt_tokens
        completion_tokens = result.completion_tokens + second.completion_tokens
        try:
            return ReplyOutcome(parse_reply(second.text), prompt_tokens, completion_tokens)
        except ReplyError as second_error:
            return ReplyOutcome(
                None,
                prompt_tokens,
                completion_tokens,
                failure="invalid",
                detail=str(second_error),
            )
    return ReplyOutcome(reply, result.prompt_tokens, result.completion_tokens)
