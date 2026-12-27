"""The rules of change: what an agent may change, what is the user's, and what is new."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from causeurs.facts.enums import ChangeAuthor, ChangeKind, ChangeRefusal
from causeurs.facts.records import (
    NOTE_FIELDS,
    TRAIT_SCALE,
    TRAITS,
    AgentFacts,
    Cause,
    ChangeFacts,
    FieldChange,
    FieldValue,
    SelfChange,
)
from causeurs.prompts.tokens import estimate_tokens

LINE_VIEWS = ("positions", "assumptions")
VIEWS = ("positions", "motivation", "assumptions")
OWN_FIELDS = (*VIEWS, *TRAITS)


@dataclass(frozen=True)
class EvolutionSettings:
    """How an agent remembers and changes: its notes' size, views' length and traits' limits."""

    memory_max_tokens: int = 600
    tidied_share: float = 0.67
    view_max_tokens: int = 300
    trait_step: int = 1
    trait_rest: int = 10
    trait_reach: int = 3


@dataclass(frozen=True)
class Wish:
    """A change an agent asks for; empty where it gave nothing."""

    field: str
    old: str
    new: str
    reason: str


@dataclass(frozen=True)
class Standing:
    """A field as it is, as the user last wrote it, and what an agent's change rests on."""

    now: FieldValue
    yours: FieldValue
    moved: bool
    messages_since: int | None


def fits(new: str, reason: str, settings: EvolutionSettings) -> bool:
    """Whether what the agent wrote for a change is short enough to be read at all."""
    limit = settings.view_max_tokens
    return estimate_tokens(new) <= limit and estimate_tokens(reason) <= limit


def _fold(text: str) -> str:
    """A line's text without a leading dash, white space runs as one space, case folded."""
    body = text[2:] if text.startswith("- ") else text
    return " ".join(body.split()).casefold()


def _one_line(text: str) -> str:
    """A new line on one line, its white space folded."""
    return " ".join(text.split())


def _judge_trait(
    wish: Wish, standing: Standing, settings: EvolutionSettings
) -> FieldChange | ChangeRefusal:
    try:
        number = int(wish.new.strip())
    except ValueError:
        return ChangeRefusal.NOT_A_NUMBER
    now = int(standing.now)
    if number == now:
        return ChangeRefusal.NOTHING_NEW
    if standing.messages_since is not None and standing.messages_since < settings.trait_rest:
        return ChangeRefusal.TOO_SOON
    if abs(number - now) > settings.trait_step:
        return ChangeRefusal.TOO_FAR_AT_ONCE
    yours = int(standing.yours)
    distance = abs(number - yours)
    if not 0 <= number <= TRAIT_SCALE or (
        distance > settings.trait_reach and distance >= abs(now - yours)
    ):
        return ChangeRefusal.OUT_OF_REACH
    return FieldChange(wish.field, now, number)


def _judge_line_view(wish: Wish, present: str) -> str | ChangeRefusal:
    lines = present.split("\n") if present else []
    if not wish.old and not wish.new:
        return ChangeRefusal.NOTHING_NEW
    if wish.old:
        wanted = _fold(wish.old)
        index = next((i for i, line in enumerate(lines) if _fold(line) == wanted), None)
        if index is None:
            return ChangeRefusal.NO_SUCH_LINE
        if wish.new:
            body = _one_line(wish.new)
            prefix = "- " if lines[index].startswith("- ") else ""
            lines[index] = prefix + body
        else:
            del lines[index]
    else:
        body = _one_line(wish.new)
        if not body:
            return ChangeRefusal.NOTHING_NEW
        if any(_fold(line) == _fold(body) for line in lines):
            return ChangeRefusal.NOTHING_NEW
        prefix = "- " if any(line.startswith("- ") for line in lines) else ""
        lines.append(prefix + body)
    return "\n".join(lines)


def _wish_refusal(wish: Wish, settings: EvolutionSettings) -> ChangeRefusal | None:
    if wish.field not in OWN_FIELDS:
        return ChangeRefusal.UNKNOWN_FIELD
    if not wish.reason:
        return ChangeRefusal.NO_REASON
    if not fits(wish.new, wish.reason, settings):
        return ChangeRefusal.TOO_LONG
    return None


def _judge_view(wish: Wish, present: str, settings: EvolutionSettings) -> str | ChangeRefusal:
    if wish.field in LINE_VIEWS:
        result = _judge_line_view(wish, present)
        if isinstance(result, ChangeRefusal):
            return result
    else:
        if not wish.new.strip():
            return ChangeRefusal.NOTHING_NEW
        result = wish.new
    if result == present:
        return ChangeRefusal.NOTHING_NEW
    if estimate_tokens(result) > settings.view_max_tokens and len(result) >= len(present):
        return ChangeRefusal.TOO_LONG
    return result


def judge(
    wish: Wish, standing: Standing, settings: EvolutionSettings
) -> FieldChange | ChangeRefusal:
    """Whether an agent may make that change: a FieldChange, or why not."""
    refusal = _wish_refusal(wish, settings)
    if refusal is not None:
        return refusal
    if wish.field in TRAITS:
        return _judge_trait(wish, standing, settings)
    if not standing.moved:
        return ChangeRefusal.NO_MESSAGE
    present = str(standing.now)
    result = _judge_view(wish, present, settings)
    if isinstance(result, ChangeRefusal):
        return result
    return FieldChange(wish.field, present, result)


def value_of(agent: AgentFacts, field: str) -> FieldValue:
    """A field of the agent's profile, or one of its notes fields."""
    if field in NOTE_FIELDS:
        return str(getattr(agent, field))
    return getattr(agent.profile, field)  # type: ignore[no-any-return]  # a profile field


def with_note(notes: str, note: str) -> str:
    """The notes with one more, on a line of its own."""
    line = f"- {_one_line(note)}"
    return f"{notes}\n{line}" if notes else line


def yours(records: Sequence[ChangeFacts], field: str) -> FieldValue:
    """What the user last wrote in that field; records newest first."""
    for record in records:
        if record.author is not ChangeAuthor.YOU:
            continue
        if record.kind in (ChangeKind.CREATED, ChangeKind.RESET):
            if field in record.snapshot:
                return record.snapshot[field]
        elif record.kind is ChangeKind.CHANGED and record.field == field:
            return record.after if record.after is not None else ""
    return ""


def _cause_of(record: ChangeFacts) -> Cause:
    return Cause(record.reason, record.moved_by_seq, record.moved_by)


def self_changes(agent: AgentFacts, records: Sequence[ChangeFacts]) -> tuple[SelfChange, ...]:
    """The fields the agent holds otherwise than the user wrote them; records newest first."""
    changes: list[SelfChange] = []
    for field in OWN_FIELDS:
        now = value_of(agent, field)
        user_value = yours(records, field)
        if now == user_value:
            continue
        cause = next(
            _cause_of(record)
            for record in records
            if record.author is ChangeAuthor.AGENT
            and record.kind is ChangeKind.CHANGED
            and record.field == field
        )
        changes.append(SelfChange(field, user_value, now, cause))
    return tuple(changes)


def news(records: Sequence[ChangeFacts], woke_id: int) -> tuple[ChangeFacts, ...]:
    """What the agent noted and changed since it woke, oldest first. An edit by the user and a
    tidying bring its sections up to date, so nothing before one is new."""
    fresh: list[ChangeFacts] = []
    for record in records:
        if record.id <= woke_id:
            break
        if record.author is ChangeAuthor.YOU or record.kind is ChangeKind.TIDIED:
            break
        if record.kind in (ChangeKind.NOTED, ChangeKind.CHANGED):
            fresh.append(record)
    fresh.reverse()
    return tuple(fresh)


def _undo(agent: AgentFacts, record: ChangeFacts) -> AgentFacts:
    field = record.field
    if record.kind is ChangeKind.NOTED:
        notes = str(value_of(agent, field))
        line = f"- {_one_line(str(record.after or ''))}"
        if notes == line:
            notes = ""
        elif notes.endswith(f"\n{line}"):
            notes = notes[: -(len(line) + 1)]
        note_updates: dict[str, Any] = {field: notes}
        return replace(agent, **note_updates)
    before = record.before if record.before is not None else ""
    if field in NOTE_FIELDS:
        note_updates = {field: before}
        return replace(agent, **note_updates)
    profile_updates: dict[str, Any] = {field: before}
    profile = replace(agent.profile, **profile_updates)
    return replace(agent, profile=profile)


def before_news(agent: AgentFacts, fresh: Sequence[ChangeFacts]) -> AgentFacts:
    """The agent as it stood before what is new, so that its sections stay as they were."""
    for record in reversed(fresh):
        if record.kind in (ChangeKind.NOTED, ChangeKind.CHANGED):
            agent = _undo(agent, record)
    return agent
