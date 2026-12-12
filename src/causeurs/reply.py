"""The structured reply an agent returns: its schema, validation, and one repair attempt."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.model_client import ModelCallError, ModelClient

REPAIR_TEXT = (
    "Your reply was not a valid JSON object of the required shape ({error}). "
    "Reply again with only the JSON object."
)


class ReplyError(Exception):
    """A reply that does not fit the schema; str(error) is a short reason."""


class ReactionItem(BaseModel):
    message: int
    emoji: str


class Reply(BaseModel):
    message: str | None = None
    quote: int | None = None
    mentions: list[str] = Field(default_factory=list)
    reactions: list[ReactionItem] = Field(default_factory=list)
    hand: Literal["up", "down"] | None = None

    @field_validator("mentions", "reactions", mode="before")
    @classmethod
    def _null_is_empty(cls, value: object) -> object:
        return [] if value is None else value

    @field_validator("hand", mode="before")
    @classmethod
    def _hand_ignores_case(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("message")
    @classmethod
    def _blank_is_silence(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()


def extract_json(text: str) -> str:
    """Strip a Markdown code fence and any prose around the outermost {...}."""
    stripped = text.strip()
    if stripped.startswith("```"):
        _, _, stripped = stripped.partition("\n")
        if stripped.endswith("```"):
            stripped = stripped[:-3]
        stripped = stripped.strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def parse_reply(text: str) -> Reply:
    try:
        return Reply.model_validate_json(extract_json(text))
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        message = first["msg"]
        raise ReplyError(f"{where}: {message}" if where else message) from error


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
