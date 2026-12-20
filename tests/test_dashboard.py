"""The dashboard's data: the Chair's limit changes, the salons an edit came from, the figures."""

import random
from datetime import timedelta

from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient
from peewee import SqliteDatabase

from causeurs.engine.orders import SetMaxAgents, SetTokenCap, apply_order
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import ChangeKind, Mode, StreamKind
from causeurs.hub import Hub, HubItem, StatusUpdate
from causeurs.modes import PRESETS
from causeurs.store import evolution as evolution_store
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.wiring import build_in_memory


class LimitCheckingHub(Hub):
    """Records what is published; a settings update must find its limit entry already stored."""

    def __init__(self, salon_id: int) -> None:
        super().__init__()
        self.salon_id = salon_id
        self.published: list[HubItem] = []
        self.settings_seen = 0

    def publish(self, item: HubItem) -> None:
        if isinstance(item, StatusUpdate) and item.kind == "settings":
            self.settings_seen += 1
            stored = streams.entries_of_kind(self.salon_id, StreamKind.LIMIT)
            assert len(stored) == self.settings_seen
        self.published.append(item)
        super().publish(item)


def test_a_limit_change_is_remembered(db: SqliteDatabase) -> None:
    sally, tom, ida = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_agent("Ida Lund"),
    )
    salon = make_salon(sally, tom, ida, token_cap=500_000, max_agents=6)
    clock = FakeClock()
    hub = LimitCheckingHub(salon.id)
    recorder = Recorder(salon.id, hub, clock)
    start = clock.now()

    first = apply_order(recorder, SetTokenCap(600_000), PRESETS)
    clock.advance(5)
    second = apply_order(recorder, SetMaxAgents(4), PRESETS)

    assert first.ok
    assert second.ok
    entries = streams.entries_of_kind(salon.id, StreamKind.LIMIT)
    assert [(entry.agent_id, dict(entry.data), entry.created_at) for entry in entries] == [
        (None, {"limit": "token_cap", "before": 500_000, "after": 600_000}, start),
        (None, {"limit": "max_agents", "before": 6, "after": 4}, start + timedelta(seconds=5)),
    ]
    settings = [
        (item.kind, item.payload) for item in hub.published if isinstance(item, StatusUpdate)
    ]
    assert settings == [("settings", {}), ("settings", {})]
    assert salon_store.events_from(salon.id, 1) == []

    refused = apply_order(recorder, SetTokenCap(600_000), PRESETS)

    assert not refused.ok
    assert len(streams.entries_of_kind(salon.id, StreamKind.LIMIT)) == 2


def test_an_edit_remembers_its_salon() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    sally = parts.agents.create("Sally Fisher", "test-model")
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, [sally.id])

    first = parts.agents.save(sally.id, {"politeness": "4"}, salon.id)
    second = parts.agents.save(sally.id, {"politeness": "6"})
    reset = parts.agents.reset(sally.id, salon.id)

    assert first.ok
    assert second.ok
    assert reset.ok
    records = evolution_store.changes(sally.id)
    assert [(record.kind, record.salon_id) for record in records] == [
        (ChangeKind.RESET, salon.id),
        (ChangeKind.CHANGED, None),
        (ChangeKind.CHANGED, salon.id),
        (ChangeKind.CREATED, None),
    ]
