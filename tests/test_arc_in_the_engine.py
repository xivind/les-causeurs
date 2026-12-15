"""The arc in the engine: the salon is measured after each message, and its changes noted."""

from dataclasses import replace
from typing import Any

from factories import T0, make_agent, make_salon
from fakes import (
    FakeClock,
    FakeModelClient,
    RecordingHub,
    ScriptedDirector,
    agent_name,
    is_listen_request,
    is_outburst_request,
)
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import Pause
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AuthorKind, Mode, Phase, Problem, SalonState, StreamKind
from causeurs.facts.records import START_ENGAGEMENT, MessageFacts
from causeurs.hub import StatusUpdate
from causeurs.modes import PRESETS
from causeurs.rules.arc import ArcSettings, Heard, measure
from causeurs.store.agents import Agent
from causeurs.store.salon import cast, floor_facts, get_salon, messages, reports, set_state, states
from causeurs.store.streams import add_entry, entries_of_kind
from causeurs.texts.arc import MIDPOINT_REMARK, REMARKS
from causeurs.texts.prompt import CEILING_LINES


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


def a_salon(mode: Mode = Mode.FREE_FLOOR, **fields: Any) -> tuple[int, Agent, Agent, Agent]:
    """A salon of Sally, Tom and Ida in that mode, with the factory's traits."""
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Rhodes")
    salon = make_salon(sally, tom, ida, mode=mode.value, **fields)
    return salon.id, sally, tom, ida


def a_rig(
    salon_id: int, client: FakeModelClient, director: ScriptedDirector
) -> tuple[SalonEngine, RecordingHub]:
    hub = RecordingHub()
    deps = EngineDeps(hub=hub, clock=FakeClock(), client=client, director=director)
    return SalonEngine(salon_id, deps, EngineOptions()), hub


def rapporteur_messages(salon_id: int) -> list[MessageFacts]:
    """The Rapporteur's messages in the salon."""
    return [
        message for message in messages(salon_id) if message.author_kind is AuthorKind.RAPPORTEUR
    ]


def a_director(sally: Agent, tom: Agent, ida: Agent) -> ScriptedDirector:
    """One speaker a beat: Sally, Tom, Ida, then again."""
    return ScriptedDirector([[sally.id], [tom.id], [ida.id], [sally.id], [tom.id], [ida.id]])


class PausingSpeakingClient(FakeModelClient):
    """Pauses the salon through the engine before one named agent's speaking reply returns."""

    engine: SalonEngine | None = None
    pause_on: str = ""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not is_listen_request(request) and agent_name(request) == self.pause_on:
            assert self.engine is not None
            self.engine.apply(Pause())
        return await super().chat(request)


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


async def test_messages_unheard_at_a_pause_are_measured_after_resume(
    db: SqliteDatabase,
) -> None:
    salon_id, sally, tom, ida = a_salon()
    client = PausingSpeakingClient(report_for=report)
    client.pause_on = "Tom Berg"
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))
    client.engine = engine

    await engine.run(max_beats=3)

    assert get_salon(salon_id).state == SalonState.PAUSED
    assert [state.message_seq for state in states(salon_id)] == [1]

    set_state(salon_id, SalonState.RUNNING)
    await engine.run(max_beats=1)

    measured = states(salon_id)
    assert [state.message_seq for state in measured] == [1, 2, 3]
    assert next(state for state in measured if state.message_seq == 2).stage == 1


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


async def test_a_problem_leads_to_its_remark(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)
    client = FakeModelClient(
        report_for=lambda seq: report(seq, thread="repeats" if seq >= 3 else "answers")
    )
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=7)

    posted = rapporteur_messages(salon_id)
    assert [(message.seq, message.text) for message in posted] == [
        (7, REMARKS[Problem.CIRCLING][0])
    ]
    assert [dict(entry.data) for entry in entries_of_kind(salon_id, StreamKind.REMARK)] == [
        {"problem": "circling", "episode_start": 4, "message_seq": 7}
    ]


async def test_the_variants_take_turns(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)
    client = FakeModelClient(
        report_for=lambda seq: report(seq, thread="repeats" if seq >= 3 else "answers")
    )
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))
    add_entry(
        salon_id,
        None,
        StreamKind.REMARK,
        {"problem": "circling", "episode_start": 1, "message_seq": 1},
        T0,
    )

    await engine.run(max_beats=7)

    posted = rapporteur_messages(salon_id)
    assert [(message.seq, message.text) for message in posted] == [
        (7, REMARKS[Problem.CIRCLING][1])
    ]


async def test_two_crossings_in_a_row_get_one_remark(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)
    client = FakeModelClient(
        report_for=lambda seq: report(seq, tone="personal" if seq in (4, 6) else "calm")
    )
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=6)

    posted = rapporteur_messages(salon_id)
    assert [(message.seq, message.text) for message in posted] == [
        (5, REMARKS[Problem.OVER_CEILING][0])
    ]
    assert [dict(entry.data) for entry in entries_of_kind(salon_id, StreamKind.REMARK)] == [
        {"problem": "over_ceiling", "episode_start": 4, "message_seq": 5}
    ]


async def test_a_remark_counts_in_no_measure(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)
    client = FakeModelClient(
        report_for=lambda seq: report(seq, tone="personal" if seq in (4, 6) else "calm")
    )
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=6)

    measured = states(salon_id)
    seqs = [state.message_seq for state in measured]
    assert 5 not in seqs
    assert seqs[:5] == [1, 2, 3, 4, 6]
    window = reports(salon_id, [1, 2, 3, 4, 6])
    own = tuple(report for report in window if report.message_seq == 6)
    expected = measure(
        measured[3], Heard(6, own, tuple(window), True), ArcSettings(), PRESETS[Mode.MONTAIGNE].arc
    )
    assert measured[4] == expected

    facts = floor_facts(salon_id, beat=4)
    assert 5 not in {report.message_seq for report in facts.reports}
    assert facts.remark_seqs == frozenset({5})


async def test_the_pick_waits_for_the_remark_to_be_heard(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)
    client = FakeModelClient(
        report_for=lambda seq: report(seq, tone="personal" if seq in (4, 6) else "calm")
    )
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=6)

    speaking_for_six = client.requests[4]
    remark_listens = [
        request for request in client.listen_requests if "#5" in request.messages[2].content
    ]
    assert remark_listens
    assert max(client.all_requests.index(request) for request in remark_listens) < (
        client.all_requests.index(speaking_for_six)
    )


async def test_the_midpoint_remark(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.TOWN_HALL, token_cap=20_000)
    engine, _ = a_rig(salon_id, FakeModelClient(prompt_tokens=1000), a_director(sally, tom, ida))

    await engine.run(max_beats=12)

    posted = rapporteur_messages(salon_id)
    assert [(message.seq, message.text) for message in posted] == [(5, MIDPOINT_REMARK)]
    assert [dict(entry.data) for entry in entries_of_kind(salon_id, StreamKind.REMARK)] == [
        {"problem": None, "episode_start": None, "message_seq": 5}
    ]

    free_id, free_sally, free_tom, free_ida = a_salon(Mode.FREE_FLOOR, token_cap=20_000)
    free_engine, _ = a_rig(
        free_id,
        FakeModelClient(prompt_tokens=1000),
        a_director(free_sally, free_tom, free_ida),
    )

    await free_engine.run(max_beats=12)

    assert rapporteur_messages(free_id) == []


async def test_the_midpoint_remark_is_made_once(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.TOWN_HALL, token_cap=20_000)
    engine, _ = a_rig(salon_id, FakeModelClient(prompt_tokens=1000), a_director(sally, tom, ida))
    add_entry(
        salon_id,
        None,
        StreamKind.REMARK,
        {"problem": None, "episode_start": None, "message_seq": 0},
        T0,
    )

    await engine.run(max_beats=12)

    assert rapporteur_messages(salon_id) == []


async def test_babylon_remarks_only_on_the_ceiling(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.BABYLON)
    client = FakeModelClient(report_for=lambda seq: report(seq, stance="agree"))
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=8)

    assert any(
        episode.problem is Problem.EARLY_AGREEMENT
        for state in states(salon_id)
        for episode in state.episodes
    )
    assert rapporteur_messages(salon_id) == []


async def test_reports_on_a_remark_move_no_one(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)

    def a_report(seq: int) -> dict[str, Any]:
        if seq == 5:
            return report(seq, relevance=10, challenged=True)
        return report(seq, tone="personal" if seq in (4, 6) else "calm")

    client = FakeModelClient(report_for=a_report)
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run(max_beats=6)

    assert not [request for request in client.all_requests if is_outburst_request(request)]
    assert {member.agent.id: member.engagement for member in cast(salon_id)} == {
        sally.id: START_ENGAGEMENT,
        tom.id: START_ENGAGEMENT,
        ida.id: START_ENGAGEMENT,
    }


async def test_speakers_are_told_the_ceiling_in_force(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = a_salon(Mode.MONTAIGNE)
    client = FakeModelClient()
    engine, _ = a_rig(salon_id, client, a_director(sally, tom, ida))

    await engine.run_beat()
    assert CEILING_LINES[2] in client.requests[0].messages[2].content

    montaigne = PRESETS[Mode.MONTAIGNE]
    raised = replace(montaigne, arc=replace(montaigne.arc, glasl_ceiling=4))
    engine.use_options(EngineOptions(presets={**PRESETS, Mode.MONTAIGNE: raised}))

    await engine.run_beat()
    assert CEILING_LINES[4] in client.requests[1].messages[2].content
