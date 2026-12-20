"""Every awake member listens: one call per agent at a time, before the next pick."""

import asyncio
import json
import logging
from dataclasses import dataclass

import pytest
from factories import make_agent, make_salon
from fakes import (
    FakeClock,
    FakeModelClient,
    RecordingHub,
    ScriptedDirector,
    agent_name,
    is_listen_request,
)
from peewee import SqliteDatabase

from causeurs.catalog.values import tuning_from
from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import Pause, Post, SetTopic, apply_order
from causeurs.engine.recorder import Recorder
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, SalonState, StreamKind, UsageKind
from causeurs.facts.records import CastMember
from causeurs.hub import StatusUpdate, Toast
from causeurs.llm.client import ModelCallError
from causeurs.modes import PRESETS
from causeurs.rules.engagement import EngagementSettings
from causeurs.rules.floor import FloorView
from causeurs.store.agents import Agent
from causeurs.store.salon import (
    Message,
    Reaction,
    Report,
    Salon,
    TokenUsage,
    cast,
    get_salon,
    set_floor,
)
from causeurs.store.streams import entries

ENGAGEMENT_2B = EngagementSettings(smoothing=0.5, sharp_ears_from=7.0)


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub
    clock: FakeClock

    def toasts(self) -> list[Toast]:
        return [item for item in self.hub.published if isinstance(item, Toast)]


def rig(
    salon: Salon,
    client: FakeModelClient,
    director: ScriptedDirector,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return Rig(
        SalonEngine(salon.id, deps, options or EngineOptions(engagement=ENGAGEMENT_2B)),
        hub,
        clock,
    )


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


def listen_requests_of(client: FakeModelClient, name: str) -> list[ChatRequest]:
    return [request for request in client.listen_requests if agent_name(request) == name]


def report_keys() -> set[tuple[int, int]]:
    return {(report.message_seq, report.agent.id) for report in Report.select()}


async def test_every_awake_member_but_the_author_hears_a_message(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(['{"message": "Hello, salon."}'])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=1)

    assert len(client.listen_requests) == 2
    tom_request = listen_requests_of(client, "Tom Berg")[0]
    assert tom_request.messages[2].content == (
        "You are listening, Tom Berg. New: #1 from Sally Fisher. "
        "Reply with the listening JSON object, one report for each new message."
    )
    assert report_keys() == {(1, tom.id), (1, ida.id)}
    assert TokenUsage.select().where(TokenUsage.kind == UsageKind.LISTENING.value).count() == 2


async def test_a_missing_report_is_noted(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "Hello, salon."}'], listen_scripts={"Tom Berg": ['{"reports": []}']}
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.INFO, logger="causeurs.engine.salon_engine"):
        await r.engine.run(max_beats=1)

    assert [
        (entry.kind, dict(entry.data))
        for entry in entries(salon.id, tom.id)
        if entry.kind == StreamKind.NO_REPORT
    ] == [(StreamKind.NO_REPORT, {"message_seqs": [1], "reported_on": []})]
    assert (
        StatusUpdate(
            salon.id,
            "no_report",
            {
                "agent_id": tom.id,
                "agent_name": "Tom Berg",
                "message_seqs": [1],
                "reported_on": [],
            },
        )
        in r.hub.published
    )
    assert "No report from Tom Berg on #1" in caplog.text


async def test_a_missing_report_names_what_was_reported_on(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    elsewhere = {
        "message": 7,
        "relevance": 5,
        "challenged": False,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    client = FakeModelClient(
        ['{"message": "Hello, salon."}'],
        listen_scripts={"Tom Berg": [json.dumps({"reports": [elsewhere, elsewhere]})]},
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=1)

    assert [
        (entry.kind, dict(entry.data))
        for entry in entries(salon.id, tom.id)
        if entry.kind == StreamKind.NO_REPORT
    ] == [(StreamKind.NO_REPORT, {"message_seqs": [1], "reported_on": [7]})]


async def test_reported_on_leaves_out_the_heard_messages(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    heard = {
        "message": 1,
        "relevance": 5,
        "challenged": False,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    elsewhere = {
        "message": 7,
        "relevance": 5,
        "challenged": False,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    client = FakeModelClient(
        listen_scripts={"Tom Berg": [json.dumps({"reports": [heard, elsewhere]})]},
    )
    r = rig(salon, client, ScriptedDirector([[]]))

    assert r.engine.apply(Post("Where do we start?")).ok
    assert r.engine.apply(Post("Anywhere.")).ok
    await r.engine.run_beat()

    assert [
        (entry.kind, dict(entry.data))
        for entry in entries(salon.id, tom.id)
        if entry.kind == StreamKind.NO_REPORT
    ] == [(StreamKind.NO_REPORT, {"message_seqs": [2], "reported_on": [7]})]


async def test_a_failed_listen_call_notes_no_missing_report(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "Hello, salon."}'],
        listen_scripts={"Tom Berg": [ModelCallError("HTTP 500")]},
    )
    r = rig(salon, client, ScriptedDirector([[sally.id], []]))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert [
        entry for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.NO_REPORT
    ] == []


async def test_speaking_goes_first_and_messages_pile_up(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(['{"message": "First point."}', '{"message": "Second point."}'])
    r = rig(
        salon,
        client,
        ScriptedDirector([[sally.id, tom.id]]),
        EngineOptions(ceiling=1, engagement=ENGAGEMENT_2B),
    )

    await r.engine.run(max_beats=1)

    assert [agent_name(request) for request in client.all_requests[:2]] == [
        "Sally Fisher",
        "Tom Berg",
    ]
    assert all(is_listen_request(request) for request in client.all_requests[2:])
    ida_request = listen_requests_of(client, "Ida Holm")[0]
    assert ida_request.messages[2].content == (
        "You are listening, Ida Holm. New: #1 from Sally Fisher, #2 from Tom Berg. "
        "Reply with the listening JSON object, one report for each new message."
    )
    assert "New: #2 from Tom Berg." in (
        listen_requests_of(client, "Sally Fisher")[0].messages[2].content
    )
    assert "New: #1 from Sally Fisher." in (
        listen_requests_of(client, "Tom Berg")[0].messages[2].content
    )


class ReportsAtPick(ScriptedDirector):
    """Records the reports stored each time the Director is asked to pick."""

    def __init__(self, picks: list[list[int]]) -> None:
        super().__init__(picks)
        self.reports: list[set[tuple[int, int]]] = []

    def pick(self, view: FloorView) -> list[int]:
        self.reports.append(report_keys())
        return super().pick(view)


async def test_the_next_pick_waits_for_the_listeners(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(['{"message": "Hello, salon."}'])
    director = ReportsAtPick([[sally.id], []])
    r = rig(salon, client, director)

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert director.reports[0] == set()
    assert {(1, tom.id), (1, ida.id)} <= director.reports[1]


async def test_a_chair_message_is_heard_by_everyone(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[]]))

    assert r.engine.apply(Post("Where do we start?")).ok
    await r.engine.run_beat()

    assert report_keys() == {(1, sally.id), (1, tom.id), (1, ida.id)}


async def test_a_failed_listen_call_counts_as_heard(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "Hello, salon."}'],
        listen_scripts={"Tom Berg": [ModelCallError("HTTP 500")]},
    )
    r = rig(salon, client, ScriptedDirector([[sally.id], []]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()
        await r.engine.run_beat()

    assert [toast for toast in r.toasts() if "Tom Berg missed" in toast.text] == [
        Toast("warning", "Tom Berg missed #1: the model call failed.")
    ]
    assert "Listen call failed for Tom Berg: HTTP 500" in caplog.text
    assert member(salon.id, tom).heard_seq == 1
    assert len(listen_requests_of(client, "Tom Berg")) == 1


async def test_a_cut_off_listen_reply_is_not_repaired(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    cut_off = ChatResult("", 100, 400, 0, 380, "length")
    client = FakeModelClient(
        ['{"message": "Hello, salon."}'], listen_scripts={"Tom Berg": [cut_off]}
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=1)

    assert [toast for toast in r.toasts() if "Tom Berg missed" in toast.text] == [
        Toast(
            "warning",
            "Tom Berg missed #1: the reply was cut off at 400 tokens, 380 of them reasoning.",
        )
    ]
    assert len(listen_requests_of(client, "Tom Berg")) == 1


async def test_an_invalid_listen_reply_gets_one_repair(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    report = {
        "message": 1,
        "relevance": 7,
        "challenged": False,
        "stance": "neither",
        "thread": "answers",
        "moved": True,
        "tone": "calm",
    }
    client = FakeModelClient(
        ['{"message": "Hello, salon."}'],
        listen_scripts={"Tom Berg": ["nope", json.dumps({"reports": [report]})]},
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=1)

    assert len(listen_requests_of(client, "Tom Berg")) == 2
    assert (1, tom.id) in report_keys()


async def test_listen_replies_react_and_raise_hands(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    reply = json.dumps(
        {
            "reactions": [{"message": 1, "emoji": "👍"}],
            "hand": "up",
            "message": "This must be ignored.",
        }
    )
    client = FakeModelClient(['{"message": "Hello, salon."}'], listen_scripts={"Tom Berg": [reply]})
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=1)

    assert Reaction.get_or_none((Reaction.message == 1) & (Reaction.author == tom.id)) is not None
    assert member(salon.id, tom).hand_raised_at is not None
    assert Message.select().where(Message.author == tom).count() == 0


@pytest.mark.parametrize(("rest", "expected"), [(0, [1, 2]), (1, [1])])
async def test_the_set_rest_holds_listening_and_speaking(
    db: SqliteDatabase, rest: int, expected: list[int]
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    first, second = {"message": 1, "emoji": "👍"}, {"message": 2, "emoji": "👍"}
    speaks = json.dumps({"message": "Yes.", "reactions": [first, second]})
    client = FakeModelClient(
        ['{"message": "One."}', '{"message": "Two."}', speaks],
        listen_scripts={
            "Ida Holm": [json.dumps({"reactions": [first]}), json.dumps({"reactions": [second]})]
        },
    )
    director = ScriptedDirector([[sally.id], [sally.id], [tom.id]])
    options = EngineOptions.from_tuning(tuning_from({"run.reaction_rest": rest}))

    await rig(salon, client, director, options).engine.run(max_beats=3)

    reacted = [(row.author, row.message.seq) for row in Reaction.select().order_by(Reaction.id)]
    assert [seq for author, seq in reacted if author == ida] == expected
    assert [seq for author, seq in reacted if author == tom] == expected


class PausingSpeakingClient(FakeModelClient):
    """Pauses the salon through the engine before one named agent's speaking reply returns."""

    engine: SalonEngine | None = None
    pause_on: str = ""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not is_listen_request(request) and agent_name(request) == self.pause_on:
            assert self.engine is not None
            self.engine.apply(Pause())
        return await super().chat(request)


async def test_a_pause_stops_listening(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = PausingSpeakingClient(['{"message": "Hello, salon."}', '{"message": "Second point."}'])
    client.pause_on = "Tom Berg"
    r = rig(
        salon,
        client,
        ScriptedDirector([[sally.id, tom.id]]),
        EngineOptions(ceiling=1, engagement=ENGAGEMENT_2B),
    )
    client.engine = r.engine

    await r.engine.run(max_beats=3)

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert Message.select().count() == 2
    assert client.listen_requests == []
    assert r.engine._listeners == {}


class SlowListeningClient(FakeModelClient):
    """Yields twenty times before answering Ida's listen requests."""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_listen_request(request) and agent_name(request) == "Ida Holm":
            for _ in range(20):
                await asyncio.sleep(0)
        return await super().chat(request)


async def test_a_failing_listener_leaves_no_listener_behind(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = SlowListeningClient(
        ['{"message": "Hello, salon."}'], listen_scripts={"Tom Berg": [RuntimeError("boom")]}
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    with pytest.raises(RuntimeError, match="boom"):
        await r.engine.run(max_beats=2)

    assert r.engine._listeners == {}
    assert (1, ida.id) in report_keys()


class IfPresentDirector(ScriptedDirector):
    """Picks the scripted ids that are still candidates."""

    def pick(self, view: FloorView) -> list[int]:
        wanted = super().pick(view)
        present = {candidate.agent_id for candidate in view.candidates}
        return [agent_id for agent_id in wanted if agent_id in present]


async def test_a_listener_reaching_its_cap_is_spent(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    tom.token_cap = 50
    tom.save()
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(['{"message": "Hello, salon."}'])
    r = rig(salon, client, IfPresentDirector([[sally.id], [tom.id]]))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert member(salon.id, tom).state == AgentState.SPENT
    assert Toast("warning", "Tom Berg is spent: its token cap is reached.") in r.toasts()
    assert Message.select().where(Message.author == tom).count() == 0


async def test_listening_needs_a_running_salon(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida, state=SalonState.PAUSED.value)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[]]))
    Recorder(salon.id, r.hub, r.clock).post_message(None, "Where do we start?", None, (), 0)

    assert r.engine.apply(SetTopic("Rivers")).ok
    await asyncio.sleep(0)

    assert client.listen_requests == []
    assert r.engine._listeners == {}


class CandidatesAtPick(ScriptedDirector):
    """Keeps the ids the Director saw as candidates at each pick."""

    def __init__(self, picks: list[list[int]]) -> None:
        super().__init__(picks)
        self.candidate_ids: list[set[int]] = []

    def pick(self, view: FloorView) -> list[int]:
        self.candidate_ids.append({candidate.agent_id for candidate in view.candidates})
        return super().pick(view)


def make_dozer(agent: Agent) -> Agent:
    agent.curiosity = 0
    agent.save()
    return agent


async def test_low_relevance_puts_an_agent_to_doze(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally, tom, ida, nils = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_dozer(make_agent("Ida Holm")),
        make_agent("Nils Ek"),
    )
    salon = make_salon(sally, tom, ida, nils)
    client = FakeModelClient(relevances={"Ida Holm": 0})
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 4))

    with caplog.at_level(logging.INFO, logger="causeurs.engine.salon_engine"):
        await r.engine.run(max_beats=4)

    assert member(salon.id, ida).state == AgentState.DOZING
    assert [entry.kind for entry in entries(salon.id, ida.id)].count(StreamKind.DOZED) == 1
    assert f"Agent dozing: Ida Holm in {salon.topic}" in caplog.text


async def test_the_agent_with_the_floor_does_not_doze(db: SqliteDatabase) -> None:
    sally, tom, ida, nils = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_dozer(make_agent("Ida Holm")),
        make_agent("Nils Ek"),
    )
    salon = make_salon(sally, tom, ida, nils)
    set_floor(salon.id, ida.id)
    client = FakeModelClient(relevances={"Ida Holm": 0})
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 4))

    await r.engine.run(max_beats=4)

    assert member(salon.id, ida).state != AgentState.DOZING


async def test_a_dozing_agent_neither_listens_nor_speaks(db: SqliteDatabase) -> None:
    sally, tom, ida, nils = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_dozer(make_agent("Ida Holm")),
        make_agent("Nils Ek"),
    )
    salon = make_salon(sally, tom, ida, nils)
    client = FakeModelClient(relevances={"Ida Holm": 0})
    director = CandidatesAtPick([[sally.id]] * 6)
    r = rig(salon, client, director)

    await r.engine.run(max_beats=6)

    assert member(salon.id, ida).state == AgentState.DOZING
    assert len(listen_requests_of(client, "Ida Holm")) == 4
    assert ida.id not in director.candidate_ids[4]
    assert ida.id not in director.candidate_ids[5]


async def test_an_at_mention_wakes_a_dozing_agent(db: SqliteDatabase) -> None:
    sally, tom, ida, nils = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_dozer(make_agent("Ida Holm")),
        make_agent("Nils Ek"),
    )
    salon = make_salon(sally, tom, ida, nils)
    client = FakeModelClient(relevances={"Ida Holm": 0})
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 4))

    await r.engine.run(max_beats=4)
    assert r.engine.apply(Post("@Ida what do you think?")).ok
    await r.engine.run_beat()

    assert member(salon.id, ida).state == AgentState.LISTENING
    assert listen_requests_of(client, "Ida Holm")[-1].messages[2].content == (
        "You are listening, Ida Holm. New: #5 from The Chair (names you). "
        "Reply with the listening JSON object, one report for each new message."
    )
    assert [entry.data for entry in entries(salon.id, ida.id) if entry.kind == StreamKind.WOKE] == [
        {"message_seq": 5}
    ]


async def test_shared_words_wake_a_dozing_agent(db: SqliteDatabase) -> None:
    sally, tom, ida, nils = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_dozer(make_agent("Ida Holm", role="primary school teacher")),
        make_agent("Nils Ek"),
    )
    salon = make_salon(sally, tom, ida, nils)
    client = FakeModelClient(relevances={"Ida Holm": 0})
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 4))

    await r.engine.run(max_beats=4)
    assert member(salon.id, ida).state == AgentState.DOZING
    assert r.engine.apply(Post("The primary school down the road.")).ok
    await r.engine.run_beat()

    assert member(salon.id, ida).state == AgentState.LISTENING
    assert (5, ida.id) in report_keys()


async def test_the_last_two_awake_never_doze(db: SqliteDatabase) -> None:
    sally, tom, ida = (
        make_agent("Sally Fisher"),
        make_dozer(make_agent("Tom Berg")),
        make_dozer(make_agent("Ida Holm")),
    )
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(relevances={"Tom Berg": 0, "Ida Holm": 0})
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 6))

    await r.engine.run(max_beats=6)

    dozing = [member for member in cast(salon.id) if member.state == AgentState.DOZING]
    assert len(dozing) == 1


async def test_high_relevance_sharpens_ears(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(relevances={"Ida Holm": 10})
    r = rig(salon, client, ScriptedDirector([[sally.id], [ida.id]]))

    await r.engine.run(max_beats=2)

    assert member(salon.id, ida).state == AgentState.SHARPENING_EARS


async def test_a_chair_mention_unheard_at_a_pause_wakes_on_resume(db: SqliteDatabase) -> None:
    sally, tom, ida, nils = (
        make_agent("Sally Fisher"),
        make_agent("Tom Berg"),
        make_dozer(make_agent("Ida Holm")),
        make_agent("Nils Ek"),
    )
    salon = make_salon(sally, tom, ida, nils)
    r = rig(salon, FakeModelClient(relevances={"Ida Holm": 0}), ScriptedDirector([[sally.id]] * 4))
    await r.engine.run(max_beats=4)
    assert member(salon.id, ida).state == AgentState.DOZING
    recorder = Recorder(salon.id, r.hub, r.clock)
    for order in (Post("@Ida what do you think?"), Pause()):
        assert apply_order(recorder, order, PRESETS).ok
    recorder.set_salon_state(SalonState.RUNNING)
    client = FakeModelClient()
    engine = rig(salon, client, ScriptedDirector([[sally.id]]))
    engine.engine.refresh_stretch()

    await engine.engine.run(max_beats=1)

    assert member(salon.id, ida).state != AgentState.DOZING
    assert (5, ida.id) in report_keys()
    assert [entry.data for entry in entries(salon.id, ida.id) if entry.kind == StreamKind.WOKE] == [
        {"message_seq": 5}
    ]
