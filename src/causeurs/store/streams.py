"""The stream: short notes about what an agent or the salon is doing, kept for browsers."""

import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any, cast

from peewee import CharField, ForeignKeyField, TextField

from causeurs.facts.enums import StreamKind
from causeurs.facts.records import StreamEntryFacts
from causeurs.store.agents import Agent
from causeurs.store.db import BaseModel, UtcDateTimeField
from causeurs.store.salon import Salon


class StreamEntry(BaseModel):
    salon = ForeignKeyField(Salon, null=True, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, null=True, on_delete="CASCADE")
    kind = CharField()
    data = TextField()
    created_at = UtcDateTimeField()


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


def _facts(row: StreamEntry) -> StreamEntryFacts:
    return StreamEntryFacts(
        agent_id=row.agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        kind=StreamKind(row.kind),
        data=cast(Mapping[str, Any], json.loads(row.data)),
        created_at=row.created_at,
    )
