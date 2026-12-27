"""The Salon stream's lines: one stored row to one line in the app's own words, or none."""

import string
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from causeurs.facts.enums import (
    AgentState,
    AuthorKind,
    ChangeAuthor,
    ChangeKind,
    EventKind,
    GuardCategory,
    Limit,
    LineGroup,
    LineKey,
    LineSource,
    Mode,
    PauseReason,
    Phase,
    Problem,
    SalonChange,
    SalonState,
    StreamKind,
    SummaryStep,
)
from causeurs.facts.records import (
    ChangeFacts,
    FieldValue,
    LineContext,
    NameSpan,
    StreamCursor,
    StreamLine,
    TimedEntry,
    TimedEvent,
)
from causeurs.texts import arc as arc_texts
from causeurs.texts import stream as texts
from causeurs.texts import toasts as toast_texts
from causeurs.texts.agents import EFFORT_LABELS, FIELD_LABELS
from causeurs.texts.guard import GUARD_RULE_NAMES
from causeurs.texts.prompt import CHAIR_NAME, MODE_NAMES


@dataclass(frozen=True)
class _Atom:
    text: str
    agent_id: int | None


_Field = str | _Atom | tuple[_Atom, ...]


@dataclass(frozen=True)
class _Made:
    key: LineKey
    group: LineGroup
    text: str
    names: tuple[NameSpan, ...]


class _Writer:
    def __init__(self) -> None:
        self._parts: list[str] = []
        self._spans: list[NameSpan] = []
        self._length = 0

    def literal(self, text: str) -> None:
        self._parts.append(text)
        self._length += len(text)

    def atom(self, atom: _Atom) -> None:
        start = self._length
        self.literal(atom.text)
        if atom.agent_id is not None:
            self._spans.append(NameSpan(start, self._length, atom.agent_id))

    def atoms(self, atoms: Sequence[_Atom]) -> None:
        last = len(atoms) - 1
        for index, atom in enumerate(atoms):
            if index:
                self.literal(texts.NAMES_LAST_JOIN if index == last else texts.NAMES_JOIN)
            self.atom(atom)

    def done(self) -> tuple[str, tuple[NameSpan, ...]]:
        return "".join(self._parts), tuple(self._spans)


_FORMATTER = string.Formatter()


def _fill(template: str, fields: Mapping[str, _Field]) -> tuple[str, tuple[NameSpan, ...]]:
    writer = _Writer()
    for literal, field, _, _ in _FORMATTER.parse(template):
        if literal:
            writer.literal(literal)
        if field is not None:
            value = fields[field]
            if isinstance(value, str):
                writer.literal(value)
            elif isinstance(value, _Atom):
                writer.atom(value)
            else:
                writer.atoms(value)
    return writer.done()


def _made(
    key: LineKey,
    group: LineGroup,
    template: str,
    fields: Mapping[str, _Field] | None = None,
) -> _Made:
    text, names = _fill(template, {} if fields is None else fields)
    return _Made(key=key, group=group, text=text, names=names)


def _name_atom(
    context: LineContext, name: str, agent_id: int | None = None, *, subject: bool = False
) -> _Atom:
    if name == CHAIR_NAME:
        return _Atom(texts.CHAIR_SUBJECT if subject else texts.CHAIR_OBJECT, None)
    if agent_id is None:
        agent_id = next((key for key, value in context.names.items() if value == name), None)
    return _Atom(name, agent_id)


def _agent_atom(context: LineContext, agent_id: int, *, subject: bool = False) -> _Atom:
    return _name_atom(context, context.names[agent_id], agent_id, subject=subject)


def _named_entry(
    timed: TimedEntry, context: LineContext, key: LineKey, group: LineGroup, template: str
) -> _Made | None:
    if timed.entry.agent_id is None:
        return None
    return _made(key, group, template, {"name": _agent_atom(context, timed.entry.agent_id)})


_EventBuilder = Callable[[Mapping[str, Any], LineContext], _Made | None]
_SalonChangeBuilder = Callable[[Mapping[str, Any], LineContext], _Made]


def _message_event(data: Mapping[str, Any], context: LineContext) -> _Made | None:
    if data["author_kind"] == AuthorKind.RAPPORTEUR.value:
        return None
    author = _name_atom(context, data["author_name"], data["author_id"], subject=True)
    mentions = tuple(_agent_atom(context, agent_id) for agent_id in data["mention_ids"])
    if data["quote_seq"] is not None:
        quoted = _name_atom(context, data["quote_author"])
        if mentions:
            return _made(
                LineKey.REPLIED_MENTIONING,
                LineGroup.MESSAGES,
                texts.REPLIED_MENTIONING,
                {"author": author, "quoted": quoted, "names": mentions},
            )
        return _made(
            LineKey.REPLIED,
            LineGroup.MESSAGES,
            texts.REPLIED,
            {"author": author, "quoted": quoted},
        )
    if mentions:
        return _made(
            LineKey.SENT_MENTIONING,
            LineGroup.MESSAGES,
            texts.SENT_MENTIONING,
            {"author": author, "names": mentions},
        )
    return _made(LineKey.SENT, LineGroup.MESSAGES, texts.SENT, {"author": author})


def _reaction_event(data: Mapping[str, Any], context: LineContext) -> _Made | None:
    author = _name_atom(context, data["author_name"], data["author_id"], subject=True)
    target = _name_atom(context, data["message_author"])
    return _made(
        LineKey.REACTED,
        LineGroup.MESSAGES,
        texts.REACTED,
        {"author": author, "target": target},
    )


def _left_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    return _made(LineKey.LEFT, LineGroup.CHANGES, texts.LEFT)


def _returned_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    return _made(LineKey.RETURNED, LineGroup.CHANGES, texts.RETURNED)


def _topic_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    if data["value"]:
        return _made(LineKey.TOPIC, LineGroup.CHANGES, texts.TOPIC)
    return _made(LineKey.TOPIC_CLEARED, LineGroup.CHANGES, texts.TOPIC_CLEARED)


def _goal_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    if data["value"]:
        return _made(LineKey.GOAL, LineGroup.CHANGES, texts.GOAL)
    return _made(LineKey.GOAL_CLEARED, LineGroup.CHANGES, texts.GOAL_CLEARED)


def _mode_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    mode = MODE_NAMES[Mode(data["value"])]
    return _made(LineKey.MODE, LineGroup.CHANGES, texts.MODE, {"mode": mode})


def _invited_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    """The name alone: the longest agent's name the value holds, else what precedes the role."""
    value: str = data["value"]
    matches = [
        name for name in context.names.values() if value == name or value.startswith(f"{name} (")
    ]
    name = max(matches, key=len) if matches else value.split(" (", 1)[0]
    return _made(
        LineKey.INVITED, LineGroup.CHANGES, texts.INVITED, {"name": _name_atom(context, name)}
    )


def _snoozed_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    name = _name_atom(context, data["value"])
    return _made(LineKey.SNOOZED, LineGroup.CHANGES, texts.SNOOZED, {"name": name})


def _woken_change(data: Mapping[str, Any], context: LineContext) -> _Made:
    name = _name_atom(context, data["value"])
    return _made(LineKey.WOKEN, LineGroup.CHANGES, texts.WOKEN, {"name": name})


_SALON_CHANGE_LINES: Mapping[SalonChange, _SalonChangeBuilder] = {
    SalonChange.CHAIR_LEFT: _left_change,
    SalonChange.CHAIR_RETURNED: _returned_change,
    SalonChange.TOPIC: _topic_change,
    SalonChange.GOAL: _goal_change,
    SalonChange.MODE: _mode_change,
    SalonChange.INVITED: _invited_change,
    SalonChange.SNOOZED: _snoozed_change,
    SalonChange.WOKEN: _woken_change,
}


def _salon_change_event(data: Mapping[str, Any], context: LineContext) -> _Made | None:
    builder = _SALON_CHANGE_LINES.get(SalonChange(data["change"]))
    if builder is None:
        return None
    return builder(data, context)


_EVENT_LINES: Mapping[EventKind, _EventBuilder] = {
    EventKind.MESSAGE: _message_event,
    EventKind.REACTION: _reaction_event,
    EventKind.SALON_CHANGE: _salon_change_event,
}


def _state_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    if timed.entry.data["state"] != AgentState.SPENT.value:
        return None
    return _named_entry(timed, context, LineKey.CAP_REACHED, LineGroup.STATES, texts.CAP_REACHED)


def _hand_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    if not timed.entry.data["raised"]:
        return None
    return _named_entry(timed, context, LineKey.RAISED_HAND, LineGroup.STATES, texts.RAISED_HAND)


def _too_long_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    if timed.entry.data.get("outburst"):
        return _named_entry(
            timed, context, LineKey.OUTBURST_TOO_LONG, LineGroup.MESSAGES, texts.OUTBURST_TOO_LONG
        )
    return _named_entry(timed, context, LineKey.TOO_LONG, LineGroup.MESSAGES, texts.TOO_LONG)


_FAILED_LINES: Mapping[tuple[str, bool], tuple[LineKey, str]] = {
    ("call", False): (LineKey.CALL_FAILED, toast_texts.CALL_FAILED),
    ("cut_off", False): (LineKey.CUT_OFF, toast_texts.CUT_OFF),
    ("invalid", False): (LineKey.REPLY_INVALID, toast_texts.REPLY_INVALID),
    ("call", True): (LineKey.OUTBURST_CALL_FAILED, toast_texts.OUTBURST_CALL_FAILED),
    ("cut_off", True): (LineKey.OUTBURST_CUT_OFF, toast_texts.OUTBURST_CUT_OFF),
    ("invalid", True): (LineKey.OUTBURST_REPLY_INVALID, toast_texts.OUTBURST_REPLY_INVALID),
}


def _failed_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    if timed.entry.agent_id is None:
        return None
    data = timed.entry.data
    key, template = _FAILED_LINES[(data["failure"], bool(data["outburst"]))]
    fields: dict[str, _Field] = {"name": _agent_atom(context, timed.entry.agent_id)}
    if data["failure"] == "cut_off":
        fields |= {"tokens": f"{data['tokens']:,}", "reasoning": f"{data['reasoning']:,}"}
    return _made(key, LineGroup.MESSAGES, template, fields)


def _dozed_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    return _named_entry(timed, context, LineKey.DOZED, LineGroup.STATES, texts.DOZED)


def _woke_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    return _named_entry(timed, context, LineKey.WOKE, LineGroup.STATES, texts.WOKE)


def _cut_in_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    return _named_entry(timed, context, LineKey.CUT_IN, LineGroup.STATES, texts.CUT_IN)


def _burst_out_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    return _named_entry(timed, context, LineKey.BURST_OUT, LineGroup.STATES, texts.BURST_OUT)


def _report_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    data = timed.entry.data
    if not data["moved"] or timed.entry.agent_id is None:
        return None
    name = _agent_atom(context, timed.entry.agent_id)
    author = _name_atom(context, context.authors[data["message_seq"]])
    return _made(LineKey.MOVED, LineGroup.STATES, texts.MOVED, {"name": name, "author": author})


def _floor_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    agent_id = timed.entry.data["agent_id"]
    if agent_id is None:
        return None
    return _made(
        LineKey.FLOOR,
        LineGroup.CHANGES,
        texts.FLOOR,
        {"name": _agent_atom(context, agent_id)},
    )


def _withheld_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    if timed.entry.agent_id is None:
        return None
    name = _agent_atom(context, timed.entry.agent_id)
    category = timed.entry.data.get("category")
    if category is None:
        why = timed.entry.data.get("why")  # an entry from before 2026-12-24 has none
        if why is None:
            template, fields = toast_texts.GUARD_FAILED, {"name": name}
        else:
            template, fields = toast_texts.GUARD_FAILED_WHY, {"name": name, "why": why}
        return _made(LineKey.GUARD_FAILED, LineGroup.MESSAGES, template, fields)
    return _made(
        LineKey.WITHHELD,
        LineGroup.MESSAGES,
        toast_texts.MESSAGE_WITHHELD,
        {"name": name, "rule": GUARD_RULE_NAMES[GuardCategory(category)]},
    )


def _phase_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    phase = arc_texts.PHASE_NAMES[Phase(timed.entry.data["phase"])]
    return _made(LineKey.PHASE, LineGroup.STATUS, arc_texts.PHASE_LINE, {"phase": phase})


def _problem_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    data = timed.entry.data
    problem = arc_texts.PROBLEM_STATES[Problem(data["problem"])]
    if data["began"]:
        return _made(
            LineKey.PROBLEM_BEGAN,
            LineGroup.STATUS,
            arc_texts.PROBLEM_BEGAN,
            {"problem": problem},
        )
    return _made(
        LineKey.PROBLEM_ENDED,
        LineGroup.STATUS,
        arc_texts.PROBLEM_ENDED,
        {"problem": problem},
    )


def _remark_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    problem = timed.entry.data.get("problem")
    if problem is None:
        return _made(LineKey.REMARKED_MIDPOINT, LineGroup.STATUS, texts.REMARKED_MIDPOINT)
    about = texts.REMARK_ABOUT[Problem(problem)]
    return _made(LineKey.REMARKED, LineGroup.STATUS, texts.REMARKED, {"about": about})


_SUMMARY_LINES: Mapping[SummaryStep, tuple[LineKey, str]] = {
    SummaryStep.WRITTEN: (LineKey.SUMMARIZED, texts.SUMMARIZED),
    SummaryStep.WITHHELD: (LineKey.SUMMARY_WITHHELD, texts.SUMMARY_WITHHELD),
    SummaryStep.FAILED: (LineKey.SUMMARY_LOST, texts.SUMMARY_LOST),
}


def _summary_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    step = SummaryStep(timed.entry.data["step"])
    line = _SUMMARY_LINES.get(step)
    if line is None:
        return None
    key, template = line
    return _made(key, LineGroup.STATUS, template)


_LIMIT_LINES: Mapping[Limit, tuple[LineKey, str]] = {
    Limit.TOKEN_CAP: (LineKey.TOKEN_CAP, texts.TOKEN_CAP),
    Limit.MAX_AGENTS: (LineKey.AGENT_LIMIT, texts.AGENT_LIMIT),
    Limit.CONVERSATION_LENGTH: (LineKey.CONVERSATION_LENGTH, texts.CONVERSATION_LENGTH),
    Limit.SUMMARY_LENGTH: (LineKey.SUMMARY_LENGTH, texts.SUMMARY_LENGTH),
}


def _limit_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    data = timed.entry.data
    key, template = _LIMIT_LINES[Limit(data["limit"])]
    return _made(
        key,
        LineGroup.CHANGES,
        template,
        {"before": f"{data['before']:,}", "after": f"{data['after']:,}"},
    )


def _paused_entry(data: Mapping[str, Any]) -> _Made:
    reason = data.get("reason")
    if reason is None:
        return _made(LineKey.PAUSED_PLAIN, LineGroup.STATUS, texts.PAUSED_PLAIN)
    if reason == PauseReason.CHAIR.value:
        return _made(LineKey.PAUSED, LineGroup.STATUS, texts.PAUSED)
    return _made(
        LineKey.PAUSED_BECAUSE,
        LineGroup.STATUS,
        texts.PAUSED_BECAUSE,
        {"reason": texts.PAUSE_REASONS[PauseReason(reason)]},
    )


def _running_entry(timed: TimedEntry, context: LineContext, state: SalonState) -> _Made | None:
    if timed.row_id == context.started_row_id:
        if state is SalonState.RUNNING:
            return _made(LineKey.STARTED, LineGroup.STATUS, texts.STARTED)
        return _made(LineKey.STARTED_UNATTENDED, LineGroup.STATUS, texts.STARTED_UNATTENDED)
    if context.previous_states.get(timed.row_id) is SalonState.PAUSED:
        return _made(LineKey.RESUMED, LineGroup.STATUS, texts.RESUMED)
    return None


def _salon_state_entry(timed: TimedEntry, context: LineContext) -> _Made | None:
    data = timed.entry.data
    state = SalonState(data["state"])
    if state is SalonState.PAUSED:
        return _paused_entry(data)
    if state is SalonState.CLOSED:
        return _made(LineKey.CLOSED, LineGroup.STATUS, texts.CLOSED)
    if state in (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED):
        return _running_entry(timed, context, state)
    return None


_EntryBuilder = Callable[[TimedEntry, LineContext], _Made | None]
_ENTRY_LINES: Mapping[StreamKind, _EntryBuilder] = {
    StreamKind.STATE: _state_entry,
    StreamKind.HAND: _hand_entry,
    StreamKind.TOO_LONG: _too_long_entry,
    StreamKind.SALON_STATE: _salon_state_entry,
    StreamKind.FLOOR: _floor_entry,
    StreamKind.REPORT: _report_entry,
    StreamKind.DOZED: _dozed_entry,
    StreamKind.WOKE: _woke_entry,
    StreamKind.INTERJECTED: _cut_in_entry,
    StreamKind.BURST_OUT: _burst_out_entry,
    StreamKind.WITHHELD: _withheld_entry,
    StreamKind.PHASE: _phase_entry,
    StreamKind.PROBLEM: _problem_entry,
    StreamKind.REMARK: _remark_entry,
    StreamKind.LIMIT: _limit_entry,
    StreamKind.FAILED: _failed_entry,
    StreamKind.SUMMARY: _summary_entry,
}

ENTRY_KINDS: frozenset[StreamKind] = frozenset(_ENTRY_LINES)


def _format_value(field: str, value: FieldValue | None) -> str:
    if field == "reasoning_effort":
        return EFFORT_LABELS.get(str(value), str(value))
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, int):
        return f"{value:,}"
    return "" if value is None else str(value)


def _changed(change: ChangeFacts, context: LineContext) -> _Made:
    name = _agent_atom(context, change.agent_id)
    field = FIELD_LABELS[change.field].lower()
    other = change.salon_id if change.salon_id != context.salon_id else None
    if change.field in texts.FREE_TEXT_FIELDS:
        if other is not None:
            return _made(
                LineKey.AGENT_TEXT_CHANGED_ELSEWHERE,
                LineGroup.CHANGES,
                texts.AGENT_TEXT_CHANGED_ELSEWHERE,
                {"salon": context.salon_labels[other], "name": name, "field": field},
            )
        return _made(
            LineKey.AGENT_TEXT_CHANGED,
            LineGroup.CHANGES,
            texts.AGENT_TEXT_CHANGED,
            {"name": name, "field": field},
        )
    before = _format_value(change.field, change.before)
    after = _format_value(change.field, change.after)
    if other is not None:
        return _made(
            LineKey.AGENT_CHANGED_ELSEWHERE,
            LineGroup.CHANGES,
            texts.AGENT_CHANGED_ELSEWHERE,
            {
                "salon": context.salon_labels[other],
                "name": name,
                "field": field,
                "before": before,
                "after": after,
            },
        )
    return _made(
        LineKey.AGENT_CHANGED,
        LineGroup.CHANGES,
        texts.AGENT_CHANGED,
        {"name": name, "field": field, "before": before, "after": after},
    )


def _reset(change: ChangeFacts, context: LineContext) -> _Made:
    name = _agent_atom(context, change.agent_id)
    other = change.salon_id if change.salon_id != context.salon_id else None
    if other is not None:
        return _made(
            LineKey.AGENT_RESET_ELSEWHERE,
            LineGroup.CHANGES,
            texts.AGENT_RESET_ELSEWHERE,
            {"salon": context.salon_labels[other], "name": name},
        )
    return _made(LineKey.AGENT_RESET, LineGroup.CHANGES, texts.AGENT_RESET, {"name": name})


def _self_field(field: str) -> str:
    """A field as the agent's own line names it: memory notes are its memory."""
    return texts.SELF_FIELDS.get(field, FIELD_LABELS[field].lower())


def _self_changed(change: ChangeFacts, context: LineContext) -> _Made:
    name = _agent_atom(context, change.agent_id)
    field = _self_field(change.field)
    if change.field in texts.FREE_TEXT_FIELDS:
        return _made(
            LineKey.SELF_TEXT_CHANGED,
            LineGroup.CHANGES,
            texts.SELF_TEXT_CHANGED,
            {"name": name, "field": field},
        )
    return _made(
        LineKey.SELF_CHANGED,
        LineGroup.CHANGES,
        texts.SELF_CHANGED,
        {
            "name": name,
            "field": field,
            "before": _format_value(change.field, change.before),
            "after": _format_value(change.field, change.after),
        },
    )


def _self_noted(change: ChangeFacts, context: LineContext) -> _Made:
    return _made(
        LineKey.SELF_NOTED,
        LineGroup.CHANGES,
        texts.SELF_NOTED,
        {"name": _agent_atom(context, change.agent_id), "field": _self_field(change.field)},
    )


_ChangeBuilder = Callable[[ChangeFacts, LineContext], _Made]
_CHANGE_LINES: Mapping[ChangeKind, _ChangeBuilder] = {
    ChangeKind.CHANGED: _changed,
    ChangeKind.RESET: _reset,
}
_SELF_CHANGE_LINES: Mapping[ChangeKind, _ChangeBuilder] = {
    ChangeKind.CHANGED: _self_changed,
    ChangeKind.NOTED: _self_noted,
    ChangeKind.TIDIED: _self_noted,
}


def _line(at: datetime, source: LineSource, row_id: int, made: _Made) -> StreamLine:
    return StreamLine(
        cursor=StreamCursor(at=at, source=source, row_id=row_id),
        group=made.group,
        key=made.key,
        text=made.text,
        names=made.names,
    )


def event_line(timed: TimedEvent, context: LineContext) -> StreamLine | None:
    builder = _EVENT_LINES.get(timed.event.kind)
    if builder is None:
        return None
    made = builder(timed.event.data, context)
    if made is None:
        return None
    return _line(timed.created_at, LineSource.EVENT, timed.row_id, made)


def entry_line(timed: TimedEntry, context: LineContext) -> StreamLine | None:
    builder = _ENTRY_LINES.get(timed.entry.kind)
    if builder is None:
        return None
    made = builder(timed, context)
    if made is None:
        return None
    return _line(timed.entry.created_at, LineSource.ENTRY, timed.row_id, made)


def change_line(change: ChangeFacts, context: LineContext) -> StreamLine | None:
    if change.author is ChangeAuthor.YOU:
        builder = _CHANGE_LINES.get(change.kind)
    elif change.author is ChangeAuthor.AGENT:
        if change.salon_id != context.salon_id:
            return None
        builder = _SELF_CHANGE_LINES.get(change.kind)
    else:
        return None
    if builder is None:
        return None
    return _line(change.created_at, LineSource.CHANGE, change.id, builder(change, context))
