"""The structured reply an agent returns: its schema and validation."""

from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from causeurs.facts.enums import Stance, Thread, Tone


def folded(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


class ReplyError(Exception):
    """A reply that does not fit the schema; str(error) is a short reason."""


class ReactionItem(BaseModel):
    message: int
    emoji: str


class ReportItem(BaseModel):
    message: int
    relevance: int = Field(ge=0, le=10)
    challenged: bool
    stance: Stance
    thread: Thread
    moved: bool
    tone: Tone

    @field_validator("stance", "thread", "tone", mode="before")
    @classmethod
    def _enum_ignores_case(cls, value: object) -> object:
        return folded(value)


class ChangeItem(BaseModel):
    field: str
    old: str = ""
    new: str = ""
    reason: str = ""
    moved_by: int | None = None

    @field_validator("field", mode="before")
    @classmethod
    def _field_is_folded(cls, value: object) -> object:
        return folded(value)

    @field_validator("old", "new", "reason", mode="before")
    @classmethod
    def _text(cls, value: object) -> object:
        if value is None:
            return ""
        if isinstance(value, bool):
            return value
        if isinstance(value, int | float):
            return str(value)
        if isinstance(value, str):
            return value.strip()
        return value


class NoteItem(BaseModel):
    kind: Literal["memory", "knowledge"]
    text: str

    @field_validator("kind", mode="before")
    @classmethod
    def _kind_is_folded(cls, value: object) -> object:
        return folded(value)

    @field_validator("text")
    @classmethod
    def _text_is_trimmed(cls, value: str) -> str:
        return value.strip()


class Reply(BaseModel):
    message: str | None = None
    quote: int | None = None
    mentions: list[str] = Field(default_factory=list)
    reactions: list[ReactionItem] = Field(default_factory=list)
    hand: Literal["up", "down"] | None = None
    reports: list[ReportItem] = Field(default_factory=list)
    note: NoteItem | None = None
    change: ChangeItem | None = None

    @field_validator("mentions", "reactions", "reports", mode="before")
    @classmethod
    def _null_is_empty(cls, value: object) -> object:
        return [] if value is None else value

    @field_validator("hand", mode="before")
    @classmethod
    def _hand_ignores_case(cls, value: object) -> object:
        return folded(value)

    @field_validator("note", mode="before")
    @classmethod
    def _note_without_text_is_none(cls, value: object) -> object:
        return (
            None if isinstance(value, dict) and not str(value.get("text") or "").strip() else value
        )

    @field_validator("message")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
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
