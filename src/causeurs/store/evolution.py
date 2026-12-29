"""The evolution log: every change to an agent, written in one transaction with the change. Part of the agents' owner; its own module because it links to salons."""  # noqa: E501  # the plan's exact module docstring

import json
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from typing import Any, cast

from peewee import CharField, ForeignKeyField, IntegerField, TextField

from causeurs.catalog.blueprint import blueprint_from, blueprint_values
from causeurs.facts.enums import AgentKind, ChangeAuthor, ChangeKind
from causeurs.facts.records import (
    AgentFacts,
    Blueprint,
    Cause,
    ChangeFacts,
    FieldChange,
    FieldValue,
    LogPage,
    RowBound,
    Stamp,
)
from causeurs.rules.evolution import with_note
from causeurs.store.agents import Agent, agent_facts, get_agent
from causeurs.store.db import BaseModel, UtcDateTimeField, database
from causeurs.store.salon import Salon

STANDING_KINDS = (ChangeKind.CREATED.value, ChangeKind.RESET.value, ChangeKind.CHANGED.value)


class AgentChange(BaseModel):
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    kind = CharField()
    field = CharField(default="")
    before = TextField(null=True)
    after = TextField(null=True)
    snapshot = TextField(default="{}")
    author = CharField()
    salon = ForeignKeyField(Salon, null=True, on_delete="SET NULL")
    reason = TextField(default="")
    created_at = UtcDateTimeField()
    moved_by_seq = IntegerField(null=True)
    moved_by = CharField(default="")

    class Meta:
        indexes = ((("agent", "created_at", "id"), False),)


def _values(blueprint: Blueprint) -> dict[str, Any]:
    """The agent row's columns for a blueprint."""
    return {
        "name": blueprint.name,
        "hue": blueprint.hue.value,
        "role": blueprint.profile.role,
        "company": blueprint.profile.company,
        "politeness": blueprint.profile.politeness,
        "intensity": blueprint.profile.intensity,
        "verbosity": blueprint.profile.verbosity,
        "curiosity": blueprint.profile.curiosity,
        "contrarianism": blueprint.profile.contrarianism,
        "knowledge": blueprint.profile.knowledge,
        "positions": blueprint.profile.positions,
        "motivation": blueprint.profile.motivation,
        "assumptions": blueprint.profile.assumptions,
        "model": blueprint.model,
        "temperature": blueprint.temperature,
        "max_tokens": blueprint.max_tokens,
        "reasoning_effort": blueprint.reasoning_effort.value,
        "token_cap": blueprint.token_cap,
        "takes_notes": blueprint.takes_notes,
        "changes_itself": blueprint.changes_itself,
    }


def _record_change(
    agent_id: int,
    kind: ChangeKind,
    stamp: Stamp,
    change: FieldChange,
    cause: Cause | None = None,
) -> None:
    """One evolution-log row for a field change; before and after are JSON, None is SQL NULL."""
    AgentChange.create(
        agent=agent_id,
        kind=kind.value,
        field=change.field,
        before=None if change.before is None else json.dumps(change.before, ensure_ascii=False),
        after=None if change.after is None else json.dumps(change.after, ensure_ascii=False),
        snapshot="{}",
        author=stamp.author.value,
        salon=stamp.salon_id,
        reason="" if cause is None else cause.reason,
        moved_by_seq=None if cause is None else cause.moved_by_seq,
        moved_by="" if cause is None else cause.moved_by,
        created_at=stamp.now,
    )


def _record_snapshot(
    agent_id: int, kind: ChangeKind, stamp: Stamp, snapshot: Mapping[str, FieldValue]
) -> None:
    """One evolution-log row carrying a blueprint snapshot as JSON."""
    AgentChange.create(
        agent=agent_id,
        kind=kind.value,
        field="",
        before=None,
        after=None,
        snapshot=json.dumps(snapshot, ensure_ascii=False),
        author=stamp.author.value,
        salon=stamp.salon_id,
        reason="",
        moved_by_seq=None,
        moved_by="",
        created_at=stamp.now,
    )


def add_agent(blueprint: Blueprint, stamp: Stamp) -> AgentFacts:
    """Store a new member and its first record, in one transaction."""
    with database.atomic():
        agent = Agent.create(
            **_values(blueprint), kind=AgentKind.MEMBER.value, created_at=stamp.now
        )
        _record_snapshot(agent.id, ChangeKind.CREATED, stamp, blueprint_values(blueprint))
    return agent_facts(agent)


def change_agent(
    agent_id: int,
    changes: Sequence[FieldChange],
    stamp: Stamp,
    cause: Cause | None = None,
) -> AgentFacts:
    """Store the changed fields and one CHANGED record for each, in one transaction."""
    with database.atomic():
        if changes:
            Agent.update(**{change.field: change.after for change in changes}).where(
                Agent.id == agent_id
            ).execute()
        for change in changes:
            _record_change(agent_id, ChangeKind.CHANGED, stamp, change, cause)
    return get_agent(agent_id)


def add_note(agent_id: int, field: str, note: str, stamp: Stamp) -> AgentFacts:
    """Store one more note in that field, and a NOTED record of it alone, in one transaction."""
    folded = " ".join(note.split())
    with database.atomic():
        agent = Agent.get_by_id(agent_id)
        notes = with_note(str(getattr(agent, field)), folded)
        Agent.update(**{field: notes}).where(Agent.id == agent_id).execute()
        _record_change(agent_id, ChangeKind.NOTED, stamp, FieldChange(field, None, folded))
    return get_agent(agent_id)


def tidy_notes(agent_id: int, changes: Sequence[FieldChange], stamp: Stamp) -> bool:
    """Store the tidied notes and a TIDIED record for each that changed; False, and nothing stored, when a field no longer holds what the agent read."""  # noqa: E501  # the plan's exact docstring
    with database.atomic():
        agent = Agent.get_by_id(agent_id)
        for change in changes:
            if str(getattr(agent, change.field)) != str(change.before):
                return False
        for change in changes:
            if change.after == change.before:
                continue
            Agent.update(**{change.field: change.after}).where(Agent.id == agent_id).execute()
            _record_change(agent_id, ChangeKind.TIDIED, stamp, change)
    return True


def reset_agent(
    agent_id: int, blueprint: Blueprint, cleared: Sequence[FieldChange], stamp: Stamp
) -> AgentFacts:
    """Store the blueprint, clear the notes given, and record both, in one transaction."""
    with database.atomic():
        Agent.update(**_values(blueprint)).where(Agent.id == agent_id).execute()
        for change in cleared:
            Agent.update(**{change.field: change.after}).where(Agent.id == agent_id).execute()
            _record_change(agent_id, ChangeKind.CHANGED, stamp, change)
        _record_snapshot(agent_id, ChangeKind.RESET, stamp, blueprint_values(blueprint))
    return get_agent(agent_id)


def last_change_id() -> int:
    """The newest record's id, 0 when there is none."""
    row = AgentChange.select(AgentChange.id).order_by(AgentChange.id.desc()).first()
    return 0 if row is None else row.id


def _value(text: str | None) -> FieldValue | None:
    return None if text is None else cast(FieldValue, json.loads(text))


def _change_facts(row: AgentChange) -> ChangeFacts:
    return ChangeFacts(
        id=row.id,
        agent_id=row.agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        kind=ChangeKind(row.kind),
        field=row.field,
        before=_value(row.before),
        after=_value(row.after),
        snapshot=cast(Mapping[str, FieldValue], json.loads(row.snapshot)),
        author=ChangeAuthor(row.author),
        salon_id=row.salon_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        reason=row.reason,
        created_at=row.created_at,
        moved_by_seq=row.moved_by_seq,
        moved_by=row.moved_by,
    )


def changes_after(agent_id: int, change_id: int) -> list[ChangeFacts]:
    """The agent's records newer than that one, newest first."""
    rows = (
        AgentChange.select()
        .where((AgentChange.agent == agent_id) & (AgentChange.id > change_id))
        .order_by(AgentChange.id.desc())
    )
    return [_change_facts(row) for row in rows]


def changes_page(
    agent_id: int,
    author: ChangeAuthor | None,
    before: int | None,
    limit: int,
) -> LogPage:
    """The agent's records by that author, older than that one, newest first, a page at a time."""
    query = AgentChange.select().where(AgentChange.agent == agent_id)
    if author is not None:
        query = query.where(AgentChange.author == author.value)
    if before is not None:
        query = query.where(AgentChange.id < before)
    rows = query.order_by(AgentChange.id.desc()).limit(limit + 1)
    records = [_change_facts(row) for row in rows]
    return LogPage(tuple(records[:limit]), len(records) > limit)


def own_change_in_salon(agent_id: int, salon_id: int) -> ChangeFacts | None:
    """The agent's newest record of its own made in that salon, or None."""
    row = (
        AgentChange.select()
        .where(
            (AgentChange.agent == agent_id)
            & (AgentChange.author == ChangeAuthor.AGENT.value)
            & (AgentChange.salon == salon_id)
        )
        .order_by(AgentChange.id.desc())
        .first()
    )
    return None if row is None else _change_facts(row)


def changes_in_salon(salon_id: int) -> list[ChangeFacts]:
    """Every agent's records made in that salon, oldest first."""
    rows = AgentChange.select().where(AgentChange.salon == salon_id).order_by(AgentChange.id)
    return [_change_facts(row) for row in rows]


def last_author(agent_id: int, field: str) -> ChangeAuthor:
    """Who wrote that field last: a reset writes them all, and the user made the agent."""
    row = (
        AgentChange.select(AgentChange.author)
        .where(
            (AgentChange.agent == agent_id)
            & ((AgentChange.field == field) | (AgentChange.kind == ChangeKind.RESET.value))
        )
        .order_by(AgentChange.id.desc())
        .first()
    )
    return ChangeAuthor.YOU if row is None else ChangeAuthor(row.author)


def standing_changes(agent_id: int) -> list[ChangeFacts]:
    """The records that say how the agent stands: its creation, its resets and its changed fields, newest first."""  # noqa: E501  # the plan's exact docstring
    rows = (
        AgentChange.select()
        .where((AgentChange.agent == agent_id) & AgentChange.kind.in_(STANDING_KINDS))
        .order_by(AgentChange.id.desc())
    )
    return [_change_facts(row) for row in rows]


def changes_beyond(
    agent_ids: Collection[int],
    since: datetime,
    until: datetime | None,
    bound: RowBound | None,
    limit: int,
) -> list[ChangeFacts]:
    """The cast's changes within the window and beyond the bound, a page at a time."""
    query = AgentChange.select().where(
        AgentChange.agent.in_(list(agent_ids)) & (AgentChange.created_at >= since)
    )
    if until is not None:
        query = query.where(AgentChange.created_at <= until)
    if bound is not None:
        query = query.where(_change_beyond(bound))
    newest_first = bound is None or bound.older
    order = (
        (AgentChange.created_at.desc(), AgentChange.id.desc())
        if newest_first
        else (AgentChange.created_at, AgentChange.id)
    )
    return [_change_facts(row) for row in query.order_by(*order).limit(limit)]


def _change_beyond(bound: RowBound) -> Any:
    """The changes strictly on the bound's side of (at, row_id), an equal time falling to the id."""
    if bound.older:
        return (AgentChange.created_at < bound.at) | (
            (AgentChange.created_at == bound.at) & (AgentChange.id < bound.row_id)
        )
    return (AgentChange.created_at > bound.at) | (
        (AgentChange.created_at == bound.at) & (AgentChange.id > bound.row_id)
    )


def first_blueprint(agent_id: int) -> Blueprint:
    """The blueprint from the agent's CREATED record."""
    row = (
        AgentChange.select()
        .where((AgentChange.agent == agent_id) & (AgentChange.kind == ChangeKind.CREATED.value))
        .order_by(AgentChange.id)
        .get()
    )
    return blueprint_from(cast(Mapping[str, FieldValue], json.loads(row.snapshot)))
