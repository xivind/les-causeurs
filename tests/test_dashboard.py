"""The dashboard's data: the Chair's limit changes, the salons an edit came from, the figures."""

import random
from dataclasses import replace
from datetime import timedelta

import pytest
from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient
from peewee import SqliteDatabase

from causeurs.engine import EngineOptions
from causeurs.engine.orders import SetLimit, apply_order
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import ChangeKind, Limit, Mode, Phase, StreamKind, UsageKind
from causeurs.facts.records import SalonFigures, SalonStateFacts, UsageTotals
from causeurs.hub import Hub, HubItem, StatusUpdate
from causeurs.modes import PRESETS
from causeurs.rules.arc import ArcSettings
from causeurs.services.salons import SalonNotFound
from causeurs.store import evolution as evolution_store
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.store.salon import NewMessage, NewUsage, add_message, add_state, record_usage
from causeurs.wiring import Parts, build_in_memory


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

    first = apply_order(recorder, SetLimit(Limit.TOKEN_CAP, 600_000), PRESETS)
    clock.advance(5)
    second = apply_order(recorder, SetLimit(Limit.MAX_AGENTS, 4), PRESETS)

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

    refused = apply_order(recorder, SetLimit(Limit.TOKEN_CAP, 600_000), PRESETS)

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
    records = evolution_store.changes_after(sally.id, 0)
    assert [(record.kind, record.salon_id) for record in records] == [
        (ChangeKind.RESET, salon.id),
        (ChangeKind.CHANGED, None),
        (ChangeKind.CHANGED, salon.id),
        (ChangeKind.CREATED, None),
    ]


def _state(message_seq: int, phase: Phase, stage: int) -> SalonStateFacts:
    """An arc state with its measures at zero, for a test to replace as needed."""
    return SalonStateFacts(
        message_seq=message_seq,
        phase=phase,
        taking_sides=0.0,
        disagreement=0.0,
        heat=0.0,
        stage=stage,
        moved_since_debate=False,
        answers=0.0,
        forks=0.0,
        repeats=0.0,
        ignores=0.0,
        servile=0,
        episodes=(),
    )


def test_the_figures_of_a_new_salon() -> None:
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))
    cast = [
        parts.agents.create(name, "test-model") for name in ("Sally Fisher", "Tom Berg", "Ida Lund")
    ]
    salon = parts.salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [agent.id for agent in cast]
    )

    assert parts.salons.figures(salon.id) == SalonFigures(
        phase=None,
        heat=None,
        disagreement=None,
        stage=None,
        ceiling=4,
        messages=0,
        usage=UsageTotals(0, 0, 0, 0),
        token_cap=500_000,
    )


def test_the_figures_as_stored() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    sally = parts.agents.create("Sally Fisher", "test-model")
    tom = parts.agents.create("Tom Berg", "test-model")
    ida = parts.agents.create("Ida Lund", "test-model")
    salon = parts.salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [sally.id, tom.id, ida.id]
    )
    other = parts.salons.create_salon("Another topic", Mode.FREE_FLOOR, [sally.id, tom.id])
    add_message(salon.id, NewMessage(None, "Welcome.", None, (), 1, clock.now()))
    add_message(salon.id, NewMessage(sally, "Words are labels.", None, (), 1, clock.now()))
    add_message(salon.id, NewMessage(tom, "And labels are words.", None, (), 1, clock.now()))
    add_message(other.id, NewMessage(sally, "Elsewhere.", None, (), 1, clock.now()))
    record_usage(salon.id, NewUsage(sally.id, UsageKind.SPEAKING, 1_000, 0, 100, clock.now()))
    record_usage(salon.id, NewUsage(tom.id, UsageKind.LISTENING, 2_000, 1_200, 200, clock.now()))
    record_usage(salon.id, NewUsage(sally.id, UsageKind.GUARD, 500, 0, 50, clock.now()))
    record_usage(other.id, NewUsage(sally.id, UsageKind.SPEAKING, 9_000, 0, 900, clock.now()))
    add_state(salon.id, replace(_state(1, Phase.OPENING, 0), heat=0.1), clock.now())
    add_state(
        salon.id,
        replace(_state(2, Phase.EXPLORING, 2), taking_sides=0.2, disagreement=0.4, heat=0.2),
        clock.now(),
    )
    add_state(
        salon.id,
        replace(_state(3, Phase.DEBATE, 0), taking_sides=0.6, disagreement=0.7, heat=0.42),
        clock.now(),
    )

    figures = parts.salons.figures(salon.id)

    assert figures == SalonFigures(
        phase=Phase.DEBATE,
        heat=0.42,
        disagreement=0.7,
        stage=2,
        ceiling=4,
        messages=3,
        usage=UsageTotals(3, 3_500, 1_200, 350),
        token_cap=500_000,
    )
    assert (
        figures.usage.prompt_tokens + figures.usage.completion_tokens
        == parts.salons.salon_tokens(salon.id)
    )


def _salon_with_low_sides(parts: Parts, clock: FakeClock) -> int:
    """A Free floor salon whose last state takes sides at 0.4, below the default sides_min."""
    sally = parts.agents.create("Sally Fisher", "test-model")
    tom = parts.agents.create("Tom Berg", "test-model")
    salon = parts.salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [sally.id, tom.id]
    )
    add_state(
        salon.id,
        replace(_state(1, Phase.DEBATE, 2), taking_sides=0.4, disagreement=0.7, heat=0.3),
        clock.now(),
    )
    return salon.id


def test_the_figures_follow_the_settings() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    salon_id = _salon_with_low_sides(parts, clock)

    before = parts.salons.figures(salon_id)

    assert before.ceiling == 4
    assert before.disagreement is None
    assert parts.settings.save("mode.free_floor.glasl_ceiling", "5").ok
    after = parts.salons.figures(salon_id)

    assert after.ceiling == 5
    assert after.disagreement is None


def test_the_figures_follow_the_options() -> None:
    clock = FakeClock()
    options = EngineOptions(arc=replace(ArcSettings(), sides_min=0.3))
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0), options=options)
    salon_id = _salon_with_low_sides(parts, clock)

    assert parts.salons.figures(salon_id).disagreement == 0.7


def test_the_stage_is_the_last_reported_in_the_salon() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    sally = parts.agents.create("Sally Fisher", "test-model")
    tom = parts.agents.create("Tom Berg", "test-model")
    salon = parts.salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [sally.id, tom.id]
    )
    other = parts.salons.create_salon("Another topic", Mode.FREE_FLOOR, [sally.id, tom.id])
    add_state(salon.id, _state(1, Phase.OPENING, 1), clock.now())
    add_state(salon.id, _state(2, Phase.EXPLORING, 3), clock.now())
    add_state(salon.id, _state(3, Phase.EXPLORING, 0), clock.now())
    add_state(other.id, _state(4, Phase.DEBATE, 5), clock.now())

    assert parts.salons.figures(salon.id).stage == 3


def test_the_disagreement_shows_at_sides_min() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    sally = parts.agents.create("Sally Fisher", "test-model")
    tom = parts.agents.create("Tom Berg", "test-model")
    salon = parts.salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [sally.id, tom.id]
    )
    add_state(
        salon.id,
        replace(_state(1, Phase.DEBATE, 2), taking_sides=ArcSettings().sides_min, disagreement=0.7),
        clock.now(),
    )

    assert parts.salons.figures(salon.id).disagreement == 0.7


def test_the_figures_of_an_unknown_salon() -> None:
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))

    with pytest.raises(SalonNotFound):
        parts.salons.figures(9_999)
