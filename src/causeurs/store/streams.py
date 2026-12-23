"""The stream: short notes about what an agent or the salon is doing, kept for browsers."""

import json
from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Any, cast

from peewee import CharField, ForeignKeyField, TextField

from causeurs.facts.enums import StreamKind, SummaryStep
from causeurs.facts.records import RowBound, StreamEntryFacts, TimedEntry
from causeurs.store.agents import Agent
from causeurs.store.db import BaseModel, UtcDateTimeField
from causeurs.store.salon import Salon


class StreamEntry(BaseModel):
    salon = ForeignKeyField(Salon, null=True, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, null=True, on_delete="CASCADE")
    kind = CharField()
    data = TextField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "created_at", "id"), False),)


def add_entry(
    salon_id: int | None,
    agent_id: int | None,
    kind: StreamKind,
    data: Mapping[str, Any],
    now: datetime,
) -> None:
    StreamEntry.create(
        salon=salon_id,
        agent=agent_id,
        kind=kind.value,
        data=json.dumps(data, ensure_ascii=False),
        created_at=now,
    )


def entries(salon_id: int, agent_id: int | None = None) -> list[StreamEntryFacts]:
    """The salon's entries in order, or only one agent's."""
    query = StreamEntry.select().where(StreamEntry.salon == salon_id)
    if agent_id is not None:
        query = query.where(StreamEntry.agent == agent_id)
    return [_facts(row) for row in query.order_by(StreamEntry.id)]


def entries_of_kind(salon_id: int, kind: StreamKind) -> list[StreamEntryFacts]:
    """The salon's entries of that kind, every agent's, in order."""
    query = StreamEntry.select().where(
        (StreamEntry.salon == salon_id) & (StreamEntry.kind == kind.value)
    )
    return [_facts(row) for row in query.order_by(StreamEntry.id)]


def summary_under_way(salon_id: int) -> int | None:
    """The last event the summary now being written covers; None when none is being written."""
    entries = entries_of_kind(salon_id, StreamKind.SUMMARY)
    if not entries or entries[-1].data["step"] != SummaryStep.BEGAN.value:
        return None
    return int(entries[-1].data["upto_seq"])


def entries_beyond(
    salon_id: int,
    kinds: Collection[StreamKind],
    bound: RowBound | None,
    limit: int,
) -> list[TimedEntry]:
    """The salon's entries of those kinds beyond the bound, a page at a time."""
    query = StreamEntry.select().where(
        (StreamEntry.salon == salon_id) & StreamEntry.kind.in_([kind.value for kind in kinds])
    )
    if bound is not None:
        query = query.where(_beyond(bound))
    newest_first = bound is None or bound.older
    order = (
        (StreamEntry.created_at.desc(), StreamEntry.id.desc())
        if newest_first
        else (StreamEntry.created_at, StreamEntry.id)
    )
    return [
        TimedEntry(row_id=row.id, entry=_facts(row)) for row in query.order_by(*order).limit(limit)
    ]


def _beyond(bound: RowBound) -> Any:
    """The rows strictly on the bound's side of (at, row_id), an equal time falling to the id."""
    if bound.older:
        return (StreamEntry.created_at < bound.at) | (
            (StreamEntry.created_at == bound.at) & (StreamEntry.id < bound.row_id)
        )
    return (StreamEntry.created_at > bound.at) | (
        (StreamEntry.created_at == bound.at) & (StreamEntry.id > bound.row_id)
    )


def timed_entries_of_kind(salon_id: int, kind: StreamKind) -> list[TimedEntry]:
    """The salon's entries of that kind, oldest first: a few are read whole."""
    query = StreamEntry.select().where(
        (StreamEntry.salon == salon_id) & (StreamEntry.kind == kind.value)
    )
    rows = query.order_by(StreamEntry.created_at, StreamEntry.id)
    return [TimedEntry(row_id=row.id, entry=_facts(row)) for row in rows]


def _facts(row: StreamEntry) -> StreamEntryFacts:
    return StreamEntryFacts(
        agent_id=row.agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        kind=StreamKind(row.kind),
        data=cast(Mapping[str, Any], json.loads(row.data)),
        created_at=row.created_at,
    )
