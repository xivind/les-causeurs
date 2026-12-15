"""The arc in the engine: the salon is measured after each message, and its changes noted."""

from typing import Any

from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.facts.enums import Phase, StreamKind
from causeurs.hub import StatusUpdate
from causeurs.store.agents import Agent
from causeurs.store.salon import states
from causeurs.store.streams import entries_of_kind


def report(seq: int, **changes: Any) -> dict[str, Any]:
    """A plain report on that message, with the given fields changed."""
    values: dict[str, Any] = {
        "message": seq,
        "relevance": 5,
        "challenged": False,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    values.update(changes)
    return values


def a_salon() -> tuple[int, Agent, Agent, Agent]:
    """A Free floor salon of Sally, Tom and Ida, with the factory's traits."""
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Rhodes")
    salon = make_salon(sally, tom, ida)
    return salon.id, sally, tom, ida


def a_rig(
    salon_id: int, client: FakeModelClient, director: ScriptedDirector
) -> tuple[SalonEngine, RecordingHub]:
    hub = RecordingHub()
    deps = EngineDeps(hub=hub, clock=FakeClock(), client=client, director=director)
    return SalonEngine(salon_id, deps, EngineOptions()), hub


def a_director(sally: Agent, tom: Agent, ida: Agent) -> ScriptedDirector:
    """One speaker a beat: Sally, Tom, Ida, then again."""
    return ScriptedDirector([[sally.id], [tom.id], [ida.id], [sally.id], [tom.id], [ida.id]])


async def test_each_message_gets_its_state(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon()
    client = FakeModelClient(report_for=lambda seq: report(seq, stance="disagree"))
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=4)

    measured = states(salon_id)
    assert [state.message_seq for state in measured] == [1, 2, 3, 4]
    assert [state.phase for state in measured] == [
        Phase.OPENING,
        Phase.OPENING,
        Phase.DEBATE,
        Phase.DEBATE,
    ]


async def test_a_phase_change_is_noted(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon()
    client = FakeModelClient(report_for=lambda seq: report(seq, stance="disagree"))
    engine, hub = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=3)

    assert [dict(entry.data) for entry in entries_of_kind(salon_id, StreamKind.PHASE)] == [
        {"phase": "debate", "message_seq": 3}
    ]
    assert StatusUpdate(salon_id, "phase", {"phase": "debate", "message_seq": 3}) in hub.published


async def test_the_last_messages_are_measured_when_the_salon_stops(
    db: SqliteDatabase,
) -> None:
    salon_id, sally, _, _ = a_salon()
    engine, _ = a_rig(salon_id, FakeModelClient(), ScriptedDirector([[sally.id]]))

    await engine.run(max_beats=1)

    assert [state.message_seq for state in states(salon_id)] == [1]


async def test_a_problem_beginning_and_ending_is_noted(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon()
    client = FakeModelClient(
        report_for=lambda seq: report(seq, thread="forks" if seq in (3, 4) else "answers")
    )
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=5)

    assert [dict(entry.data) for entry in entries_of_kind(salon_id, StreamKind.PROBLEM)] == [
        {"problem": "scattering", "began": True, "message_seq": 4},
        {"problem": "scattering", "began": False, "message_seq": 5},
    ]
