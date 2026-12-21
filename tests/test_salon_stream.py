"""The Salon stream: each owner's rows merged in time order, a page at a time."""

import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import pytest
from factories import T0
from fakes import FakeClock, FakeModelClient

from causeurs.catalog.blueprint import blueprint_of
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import (
    AgentState,
    Limit,
    LineGroup,
    LineSource,
    Mode,
    PauseReason,
    Phase,
    SalonState,
    Stance,
    StreamKind,
    Thread,
    Tone,
)
from causeurs.facts.records import (
    AgentFacts,
    FieldChange,
    ReportFacts,
    SalonFacts,
    StreamCursor,
    StreamLine,
)
from causeurs.services import salon_stream
from causeurs.services.salons import SalonNotFound
from causeurs.store import evolution as evolution_store
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.store.agents import get_agent
from causeurs.wiring import Parts, build_in_memory

ALL_GROUPS = set(LineGroup)


class StillClock(FakeClock):
    """A clock that never moves, so every row written shares one instant."""

    def advance(self, seconds: float) -> None:
        return


@dataclass(frozen=True)
class History:
    hana: AgentFacts
    carl: AgentFacts
    jonas: AgentFacts
    eva: AgentFacts
    salon_a: SalonFacts
    salon_b: SalonFacts
    a_started_at: datetime
    b_started_at: datetime
    b_closed_at: datetime
    a_closed_at: datetime | None


def write_history(parts: Parts, clock: FakeClock, close: bool) -> History:
    """Write the test history through the recorders and the stores; one second per row."""
    hana = parts.agents.create("Hana Okafor", "test-model")
    carl = parts.agents.create("Carl Mendes", "test-model")
    jonas = parts.agents.create("Jonas Berg", "test-model")
    eva = parts.agents.create("Eva Lindqvist", "test-model")
    salon_a = parts.salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [hana.id, carl.id, jonas.id]
    )
    salon_b = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [jonas.id, eva.id])
    rec_a = Recorder(salon_a.id, parts.hub, clock)
    rec_b = Recorder(salon_b.id, parts.hub, clock)

    def tick() -> datetime:
        clock.advance(1)
        return clock.now()

    a_started_at = tick()
    rec_a.set_salon_state(SalonState.RUNNING)
    tick()
    rec_a.set_agent_state(hana, AgentState.COMPOSING)
    tick()
    rec_a.post_message(hana, "Words are labels.", None, [carl.id], 1)
    tick()
    rec_a.set_hand(carl, True)
    tick()
    rec_a.add_report(
        carl, ReportFacts(1, carl.id, 5, False, Stance.AGREE, Thread.ANSWERS, True, Tone.CALM)
    )
    tick()
    rec_a.add_reaction(1, None, "👍")
    rec_a.set_agent_state(jonas, AgentState.LISTENING)
    tick()
    rec_a.reasoning(jonas, "Private thought.")
    b_started_at = tick()
    rec_b.set_salon_state(SalonState.RUNNING)
    tick()
    rec_b.set_hand(jonas, True)
    tick()
    rec_a.limit_changed(Limit.TOKEN_CAP, 500_000, 600_000)
    tick()
    rec_a.set_salon_state(SalonState.PAUSED, PauseReason.CHAIR)
    tick()
    assert parts.agents.save(jonas.id, {"politeness": "4"}, salon_a.id).ok
    tick()
    rec_a.set_salon_state(SalonState.RUNNING)
    streams.add_entry(
        salon_a.id,
        None,
        StreamKind.PHASE,
        {"phase": Phase.OPENING.value, "message_seq": 1},
        tick(),
    )
    b_closed_at = tick()
    rec_b.set_salon_state(SalonState.CLOSED)
    a_closed_at = None
    if close:
        a_closed_at = tick()
        rec_a.set_salon_state(SalonState.CLOSED)
    return History(
        hana,
        carl,
        jonas,
        eva,
        salon_a,
        salon_b,
        a_started_at,
        b_started_at,
        b_closed_at,
        a_closed_at,
    )


def _texts(lines: Sequence[StreamLine]) -> list[str]:
    return [line.text for line in lines]


def _all_lines(parts: Parts, salon_id: int, groups: set[LineGroup]) -> list[StreamLine]:
    """Page backwards through the whole stream."""
    page = parts.salons.stream(salon_id, groups)
    lines = list(page.lines)
    while page.more:
        page = parts.salons.stream(salon_id, groups, before=page.lines[-1].cursor)
        lines.extend(page.lines)
    return lines


EXPECTED_A = [
    "You closed the salon.",
    "The salon moved to Opening.",
    "You resumed the salon.",
    "You changed Jonas Berg's politeness from 5 to 4.",
    "You paused the salon.",
    "You changed the token cap from 500,000 to 600,000.",
    "You reacted to a message from Hana Okafor.",
    "Carl Mendes was moved by a message from Hana Okafor.",
    "Carl Mendes raised a hand.",
    "Hana Okafor sent a message, mentioning Carl Mendes.",
    "You started the salon.",
]


def test_the_whole_stream_once(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=True)

    whole = parts.salons.stream(history.salon_a.id, ALL_GROUPS)

    assert _texts(whole.lines) == EXPECTED_A
    assert whole.more is False
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", 1_000)
    single = _all_lines(parts, history.salon_a.id, ALL_GROUPS)
    assert [line.cursor for line in single] == [line.cursor for line in whole.lines]
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", 3)
    paged = _all_lines(parts, history.salon_a.id, ALL_GROUPS)
    keys = [(line.cursor.at, line.cursor.source, line.cursor.row_id) for line in paged]
    assert keys == sorted(keys, reverse=True)
    assert len(set(keys)) == len(keys)
    assert _texts(paged) == EXPECTED_A


def test_a_full_page_has_no_more(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=True)
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", len(EXPECTED_A))

    assert parts.salons.stream(history.salon_a.id, ALL_GROUPS).more is False
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", len(EXPECTED_A) - 1)
    assert parts.salons.stream(history.salon_a.id, ALL_GROUPS).more is True


def test_a_snoozed_agents_edit_shows() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=False)
    salon_store.set_snoozed(history.salon_a.id, history.jonas.id, True)
    clock.advance(1)
    assert parts.agents.save(history.jonas.id, {"politeness": "3"}, history.salon_a.id).ok

    newest = parts.salons.stream(history.salon_a.id, ALL_GROUPS).lines[0]

    assert newest.text == "You changed Jonas Berg's politeness from 4 to 3."


def test_ties_across_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = StillClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=True)
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", 3)

    backwards = _all_lines(parts, history.salon_a.id, ALL_GROUPS)

    assert len(backwards) == 11
    assert {line.cursor.at for line in backwards} == {T0}
    assert len({line.cursor for line in backwards}) == len(backwards)
    before_all = StreamCursor(T0, LineSource.EVENT, 0)
    page = parts.salons.stream_since(history.salon_a.id, ALL_GROUPS, before_all)
    forward = list(page.lines)
    while page.more:
        page = parts.salons.stream_since(history.salon_a.id, ALL_GROUPS, page.lines[0].cursor)
        forward.extend(page.lines)
    assert len(forward) == len(backwards)
    assert {line.cursor for line in forward} == {line.cursor for line in backwards}
    sources = [line.cursor.source for line in reversed(backwards)]
    assert sources == sorted(sources)
    assert set(sources) == {LineSource.EVENT, LineSource.CHANGE, LineSource.ENTRY}


def test_new_lines_since(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=False)
    newest = parts.salons.stream(history.salon_a.id, ALL_GROUPS).lines[0]
    assert newest.text == "The salon moved to Opening."
    rec_a = Recorder(history.salon_a.id, parts.hub, clock)
    clock.advance(1)
    rec_a.set_hand(history.hana, True)
    clock.advance(1)
    rec_a.post_message(history.carl, "A line.", None, (), 2)

    page = parts.salons.stream_since(history.salon_a.id, ALL_GROUPS, newest.cursor)

    assert _texts(page.lines) == [
        "Carl Mendes sent a message.",
        "Hana Okafor raised a hand.",
    ]
    assert page.more is False
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", 1)
    assert parts.salons.stream_since(history.salon_a.id, ALL_GROUPS, newest.cursor).more is True


def test_a_filter_shows_its_group(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=True)
    full = _all_lines(parts, history.salon_a.id, ALL_GROUPS)
    assert any(line.group is LineGroup.STATES for line in full)
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", 1)

    changes = _all_lines(parts, history.salon_a.id, {LineGroup.CHANGES})
    others = _all_lines(parts, history.salon_a.id, {LineGroup.MESSAGES, LineGroup.STATUS})

    assert all(line.group is LineGroup.CHANGES for line in changes)
    assert _texts(changes) == [
        "You changed Jonas Berg's politeness from 5 to 4.",
        "You changed the token cap from 500,000 to 600,000.",
    ]
    assert len({line.cursor for line in changes}) == len(changes)
    assert all(line.group is not LineGroup.STATES for line in others)
    assert {line.group for line in others} == {LineGroup.MESSAGES, LineGroup.STATUS}


def test_two_salons_apart() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=True)
    a_texts = _texts(_all_lines(parts, history.salon_a.id, ALL_GROUPS))
    b_texts = _texts(_all_lines(parts, history.salon_b.id, ALL_GROUPS))

    assert "Jonas Berg raised a hand." in b_texts
    assert "Jonas Berg raised a hand." not in a_texts
    assert "You changed Jonas Berg's politeness from 5 to 4." in a_texts
    assert "In The triangle of meaning, you changed Jonas Berg's politeness from 5 to 4." in b_texts
    assert "You changed Jonas Berg's politeness from 5 to 4." not in b_texts

    assert history.a_closed_at is not None
    early_at = history.b_started_at - timedelta(milliseconds=500)
    late_at = history.b_closed_at + timedelta(milliseconds=500)
    assert history.a_started_at < early_at < history.b_started_at
    assert history.b_closed_at < late_at < history.a_closed_at
    jonas = get_agent(history.jonas.id)
    early = replace(blueprint_of(jonas), profile=replace(jonas.profile, intensity=6))
    evolution_store.update_agent(
        jonas.id, early, [FieldChange("intensity", 5, 6)], early_at, history.salon_a.id
    )
    jonas = get_agent(history.jonas.id)
    late = replace(blueprint_of(jonas), profile=replace(jonas.profile, curiosity=6))
    evolution_store.update_agent(
        jonas.id, late, [FieldChange("curiosity", 5, 6)], late_at, history.salon_a.id
    )

    a_texts = _texts(_all_lines(parts, history.salon_a.id, ALL_GROUPS))
    b_texts = _texts(_all_lines(parts, history.salon_b.id, ALL_GROUPS))

    assert "You changed Jonas Berg's intensity from 5 to 6." in a_texts
    assert "You changed Jonas Berg's curiosity from 5 to 6." in a_texts
    assert not any("intensity" in text or "curiosity" in text for text in b_texts)


def test_a_closed_salon_has_its_stream() -> None:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(), clock, random.Random(0))
    history = write_history(parts, clock, close=True)

    page = parts.salons.stream(history.salon_a.id, ALL_GROUPS)

    assert _texts(page.lines) == EXPECTED_A
    assert page.lines[0].text == "You closed the salon."
    assert page.more is False


def test_an_unknown_salon_has_no_stream() -> None:
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))
    cursor = StreamCursor(T0, LineSource.EVENT, 1)

    with pytest.raises(SalonNotFound):
        parts.salons.stream(9_999, ALL_GROUPS)
    with pytest.raises(SalonNotFound):
        parts.salons.stream_since(9_999, ALL_GROUPS, cursor)
