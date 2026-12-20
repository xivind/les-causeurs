"""The evolution log: every change to an agent, written in one transaction with the change. Part of the agents' owner; its own module because it links to salons."""  # noqa: E501  # the plan's exact module docstring

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

from peewee import CharField, ForeignKeyField, TextField

from causeurs.catalog.blueprint import blueprint_from, blueprint_values
from causeurs.facts.enums import AgentKind, ChangeAuthor, ChangeKind
from causeurs.facts.records import (
    AgentFacts,
    Blueprint,
    ChangeFacts,
    FieldChange,
    FieldValue,
    RowBound,
)
from causeurs.store.agents import Agent, agent_facts, get_agent
from causeurs.store.db import BaseModel, UtcDateTimeField, database
from causeurs.store.salon import Salon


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
    }


@dataclass(frozen=True)
class _Stamp:
    """When a record was written, and the salon it was written from."""

    now: datetime
    salon_id: int | None


def _record(
    agent_id: int,
    kind: ChangeKind,
    stamp: _Stamp,
    change: FieldChange | None = None,
    snapshot: Mapping[str, FieldValue] | None = None,
) -> None:
    """One evolution-log row; before, after and snapshot are JSON, None is SQL NULL."""
    AgentChange.create(
        agent=agent_id,
        kind=kind.value,
        field="" if change is None else change.field,
        before=None if change is None else json.dumps(change.before, ensure_ascii=False),
        after=None if change is None else json.dumps(change.after, ensure_ascii=False),
        snapshot=json.dumps(snapshot or {}, ensure_ascii=False),
        author=ChangeAuthor.YOU.value,
        salon=stamp.salon_id,
        reason="",
        created_at=stamp.now,
    )


def add_agent(blueprint: Blueprint, now: datetime) -> AgentFacts:
    """Store a new member and its first record, in one transaction."""
    with database.atomic():
        agent = Agent.create(**_values(blueprint), kind=AgentKind.MEMBER.value, created_at=now)
        _record(
            agent.id, ChangeKind.CREATED, _Stamp(now, None), snapshot=blueprint_values(blueprint)
        )
    return agent_facts(agent)


def update_agent(
    agent_id: int,
    blueprint: Blueprint,
    changes: Sequence[FieldChange],
    now: datetime,
    salon_id: int | None = None,
) -> AgentFacts:
    """Store the blueprint and one CHANGED record per change, in one transaction."""
    with database.atomic():
        Agent.update(**_values(blueprint)).where(Agent.id == agent_id).execute()
        for change in changes:
            _record(agent_id, ChangeKind.CHANGED, _Stamp(now, salon_id), change=change)
    return get_agent(agent_id)


def reset_agent(
    agent_id: int, blueprint: Blueprint, now: datetime, salon_id: int | None = None
) -> AgentFacts:
    """Store the blueprint and a RESET record with its snapshot, in one transaction."""
    with database.atomic():
        Agent.update(**_values(blueprint)).where(Agent.id == agent_id).execute()
        _record(
            agent_id,
            ChangeKind.RESET,
            _Stamp(now, salon_id),
            snapshot=blueprint_values(blueprint),
        )
    return get_agent(agent_id)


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
    )


def changes(agent_id: int) -> list[ChangeFacts]:
    """The agent's records, newest first."""
    rows = AgentChange.select().where(AgentChange.agent == agent_id).order_by(AgentChange.id.desc())
    return [_change_facts(row) for row in rows]


def changes_beyond(
    agent_ids: Collection[int],
    since: datetime,
    until: datetime | None,
    bound: RowBound | None,
    limit: int,
) -> list[ChangeFacts]:
    """The cast's changes within the window and beyond the bound, a page at a time."""
    if not agent_ids:
        return []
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
