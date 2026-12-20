"""The cast changes while the salon runs: prompts, calls and the floor."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import pytest
from factories import T0, make_agent, make_salon
from fakes import (
    EveryoneDirector,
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
from causeurs.engine.orders import Invite, Post, SetGoal, SetMode, SetTopic, Snooze, Wake
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, Mode, StreamKind
from causeurs.facts.records import AgentFacts, CastMember
from causeurs.prompts.settings import PromptSettings
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.salon import (
    NewMessage,
    Salon,
    add_message,
    cast,
    get_salon,
    messages,
    set_agent_state,
)
from causeurs.store.streams import entries, entries_of_kind


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub
    clock: FakeClock


def rig(
    salon: Salon,
    client: FakeModelClient,
    director: ScriptedDirector | EveryoneDirector,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return Rig(SalonEngine(salon.id, deps, options), hub, clock)


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


def calls_of(client: FakeModelClient, agent: Agent) -> list[ChatRequest]:
    return [request for request in client.all_requests if agent_name(request) == agent.name]


async def test_a_cast_change_leaves_every_prompt_growing_at_the_end(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon, client, EveryoneDirector())

    await r.engine.run_beat()
    assert r.engine.apply(Invite(ida.id)).ok
    await r.engine.run_beat()
    assert r.engine.apply(Snooze(tom.id)).ok
    await r.engine.run_beat()
    assert r.engine.apply(Wake(tom.id)).ok
    await r.engine.run_beat()

    for agent in (sally, tom, ida):
        requests = calls_of(client, agent)
        assert any(is_listen_request(request) for request in requests)
        assert all(request.messages[0] == requests[0].messages[0] for request in requests)
        for before, after in pairwise(requests):
            assert after.messages[1].content.startswith(before.messages[1].content)
    last = calls_of(client, sally)[-1]
    assert "In the salon: Tom Berg (semiotician), and you." in last.messages[0].content
    assert "(The Chair invited Ida Holm (semiotician).)" in last.messages[1].content
    assert "(Tom Berg is sitting out for now.)" in last.messages[1].content
    assert "(Tom Berg is back.)" in last.messages[1].content


async def test_a_new_stretch_names_the_cast_as_it_is(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon, client, EveryoneDirector())
    assert r.engine.apply(Invite(ida.id)).ok
    assert r.engine.apply(Snooze(tom.id)).ok

    r.engine.refresh_stretch()
    await r.engine.run_beat()

    first = calls_of(client, sally)[0]
    assert "In the salon: Ida Holm (semiotician), and you." in first.messages[0].content


async def test_a_new_stretch_takes_the_topic_the_goal_and_the_mode(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())
    r = rig(salon, FakeModelClient(), ScriptedDirector([]))
    for order in (SetTopic("Rivers"), SetGoal("A map"), SetMode(Mode.MONTAIGNE)):
        assert r.engine.apply(order).ok

    r.engine.refresh_stretch()

    stretch = get_salon(salon.id).stretch
    assert (stretch.topic, stretch.goal, stretch.mode) == ("Rivers", "A map", Mode.MONTAIGNE)


async def test_a_jump_names_the_cast_as_it_is(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    options = EngineOptions(
        prompt=PromptSettings(conversation_max_tokens=60, conversation_keep_tokens=30)
    )
    r = rig(salon, client, ScriptedDirector([[sally.id, tom.id]] * 12), options)

    await r.engine.run_beat()
    assert r.engine.apply(Invite(ida.id)).ok
    for _ in range(12):
        await r.engine.run_beat()
        if get_salon(salon.id).stretch.start_seq > 1:
            break

    stretch = get_salon(salon.id).stretch
    assert stretch.start_seq > 1
    assert stretch.cast_ids == (sally.id, tom.id, ida.id)


async def test_an_invited_agent_reads_everything_and_catches_up_on_nothing(
    db: SqliteDatabase,
) -> None:
    sally, ida = make_agent("Sally Fisher"), make_agent("Ida Holm")
    salon = make_salon(sally)
    for text in ("One.", "Two.", "Three."):
        add_message(salon.id, NewMessage(agent_facts(sally), text, None, (), 0, T0))
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[ida.id]]))
    assert r.engine.apply(Invite(ida.id)).ok

    await r.engine.run_beat()

    first = calls_of(client, ida)[0]
    assert not is_listen_request(first)
    assert "#1 Sally Fisher: One." in first.messages[1].content
    assert "#2 Sally Fisher: Two." in first.messages[1].content
    assert "#3 Sally Fisher: Three." in first.messages[1].content


async def test_a_woken_agent_catches_up_on_nothing(db: SqliteDatabase) -> None:
    sally, ida = make_agent("Sally Fisher"), make_agent("Ida Holm")
    salon = make_salon(sally, ida)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[], [ida.id]]))
    assert r.engine.apply(Snooze(ida.id)).ok
    for text in ("One.", "Two.", "Three."):
        add_message(salon.id, NewMessage(agent_facts(sally), text, None, (), 0, T0))
    await r.engine.run_beat()
    assert calls_of(client, ida) == []

    assert r.engine.apply(Wake(ida.id)).ok
    await r.engine.run_beat()

    first = calls_of(client, ida)[0]
    assert not is_listen_request(first)
    assert "#1 Sally Fisher: One." in first.messages[1].content
    assert "#2 Sally Fisher: Two." in first.messages[1].content
    assert "#3 Sally Fisher: Three." in first.messages[1].content


class ActingClient(FakeModelClient):
    """Does something once, during the first call that fits, before it answers."""

    def __init__(
        self,
        *args: Any,
        when: Callable[[ChatRequest], bool],
        act: Callable[[], object],
        **more: Any,
    ) -> None:
        super().__init__(*args, **more)
        self._when, self._act, self._done = when, act, False

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not self._done and self._when(request):
            self._done = True
            self._act()
        return await super().chat(request)


def disagreeing(seq: int, relevance: int = 9) -> str:
    """A listen reply whose report says the message challenged the agent and it disagreed."""
    return json.dumps(
        {
            "reports": [
                {
                    "message": seq,
                    "relevance": relevance,
                    "challenged": True,
                    "stance": "disagree",
                    "thread": "answers",
                    "moved": False,
                    "tone": "calm",
                }
            ]
        }
    )


async def test_a_mention_from_before_the_snooze_does_not_wait(db: SqliteDatabase) -> None:
    sally, ida = make_agent("Sally Fisher"), make_agent("Ida Holm")
    salon = make_salon(sally, ida)
    r = rig(salon, FakeModelClient(), ScriptedDirector([]))
    assert r.engine.apply(Post("@Ida?")).ok
    assert r.engine.apply(Snooze(ida.id)).ok

    assert r.engine.apply(Wake(ida.id)).ok

    assert next(m for m in cast(salon.id) if m.agent.id == ida.id).turn_seq == 1


async def test_an_agent_snoozed_before_its_call_starts_makes_none(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    engine: SalonEngine

    def act() -> None:
        assert engine.apply(Snooze(tom.id)).ok

    client = ActingClient(
        when=lambda request: (
            agent_name(request) == "Sally Fisher" and not is_listen_request(request)
        ),
        act=act,
    )
    r = rig(salon, client, ScriptedDirector([[sally.id, tom.id]]), EngineOptions(ceiling=1))
    engine = r.engine

    await r.engine.run_beat()

    assert calls_of(client, tom) == []
    assert member(salon.id, tom).state == AgentState.LISTENING


async def test_an_agent_snoozed_while_writing_finishes_and_rests(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    engine: SalonEngine

    def act() -> None:
        assert engine.apply(Snooze(sally.id)).ok

    client = ActingClient(
        ['{"message": "My last word.", "hand": "up"}'],
        when=lambda request: (
            agent_name(request) == "Sally Fisher" and not is_listen_request(request)
        ),
        act=act,
    )
    r = rig(salon, client, ScriptedDirector([[sally.id], [tom.id]]))
    engine = r.engine

    await r.engine.run_beat()
    await r.engine.run_beat()

    lines = messages(salon.id)
    assert lines[0].text == "My last word."
    sally_now = member(salon.id, sally)
    assert sally_now.snoozed
    assert sally_now.hand_raised_at is None
    assert sally_now.state == AgentState.LISTENING
    assert len(calls_of(client, sally)) == 1


async def test_an_agent_snoozed_before_it_cuts_in_stays_silent(
    db: SqliteDatabase,
) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8, intensity=1)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    engine: SalonEngine

    def act() -> None:
        assert engine.apply(Snooze(tom.id)).ok

    client = ActingClient(
        ['{"message": "First point."}', '{"message": "Second point."}'],
        listen_scripts={"Tom Berg": [disagreeing(1)]},
        when=lambda request: agent_name(request) == "Ida Holm" and not is_listen_request(request),
        act=act,
    )
    r = rig(salon, client, ScriptedDirector([[sally.id], [ida.id]]))
    engine = r.engine

    first = await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert first == [sally.id]
    assert second == [ida.id]
    assert [request for request in calls_of(client, tom) if not is_listen_request(request)] == []
    assert [
        entry for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == []
    assert tom.id not in r.engine._busy


async def test_an_agent_snoozed_while_listening_does_not_burst_out(
    db: SqliteDatabase,
) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", intensity=9)
    salon = make_salon(sally, tom)
    engine: SalonEngine

    def act() -> None:
        assert engine.apply(Snooze(tom.id)).ok

    client = ActingClient(
        ['{"message": "First point."}'],
        listen_scripts={"Tom Berg": [disagreeing(1)]},
        when=lambda request: is_listen_request(request) and agent_name(request) == "Tom Berg",
        act=act,
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))
    engine = r.engine

    await r.engine.run(max_beats=1)

    assert entries_of_kind(salon.id, StreamKind.BURST_OUT) == []
    assert not [request for request in client.all_requests if is_outburst_request(request)]


async def test_an_outburst_after_a_cast_change_keeps_the_cached_prompt(db: SqliteDatabase) -> None:
    sally, ida = make_agent("Sally Fisher"), make_agent("Ida Holm")
    tom = make_agent("Tom Berg", intensity=9)
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [disagreeing(1)]}
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))
    assert r.engine.apply(Invite(ida.id)).ok

    await r.engine.run(max_beats=1)

    outbursts = [request for request in client.all_requests if is_outburst_request(request)]
    assert [agent_name(request) for request in outbursts] == ["Tom Berg"]
    assert outbursts[0].messages[0] == calls_of(client, tom)[0].messages[0]
    assert "Ida Holm" not in outbursts[0].messages[0].content


async def test_an_outburst_waiting_for_a_slot_is_dropped_when_snoozed(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", intensity=9)
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [disagreeing(1)]}
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))
    original = r.engine.recorder.burst_out

    def burst_out_and_snooze(agent: AgentFacts, message_seq: int, beat: int) -> None:
        original(agent, message_seq, beat)
        assert r.engine.apply(Snooze(tom.id)).ok

    monkeypatch.setattr(r.engine.recorder, "burst_out", burst_out_and_snooze)

    await r.engine.run(max_beats=1)

    assert len(entries_of_kind(salon.id, StreamKind.BURST_OUT)) == 1
    assert not [request for request in client.all_requests if is_outburst_request(request)]
    assert member(salon.id, tom).state != AgentState.COMPOSING


async def test_a_snoozed_dozing_agent_is_not_woken_by_words(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    ida = make_agent("Ida Holm", role="primary school teacher")
    salon = make_salon(sally, ida)
    set_agent_state(salon.id, ida.id, AgentState.DOZING)
    r = rig(salon, FakeModelClient(), ScriptedDirector([[]]))
    assert r.engine.apply(Snooze(ida.id)).ok
    assert r.engine.apply(Post("The primary school down the road.")).ok

    await r.engine.run_beat()

    assert member(salon.id, ida).state == AgentState.DOZING
    assert entries_of_kind(salon.id, StreamKind.WOKE) == []


async def test_a_mention_of_an_agent_snoozed_meanwhile_raises_no_hand(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, mode=Mode.CHAIR_LED.value)
    engine: SalonEngine

    def act() -> None:
        assert engine.apply(Snooze(tom.id)).ok

    client = ActingClient(
        ['{"message": "What do you think, @Tom?", "mentions": ["Tom"]}'],
        when=lambda request: (
            agent_name(request) == "Sally Fisher" and not is_listen_request(request)
        ),
        act=act,
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))
    engine = r.engine

    await r.engine.run_beat()

    assert member(salon.id, tom).hand_raised_at is None


async def test_an_agent_cannot_mention_a_snoozed_one(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(['{"message": "And you, @Tom?", "mentions": ["Tom"]}'])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))
    assert r.engine.apply(Snooze(tom.id)).ok

    await r.engine.run_beat()

    assert messages(salon.id)[0].mention_ids == ()


async def test_everyone_snoozed_makes_no_calls_and_ends(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon, client, EveryoneDirector())
    assert r.engine.apply(Snooze(sally.id)).ok
    assert r.engine.apply(Snooze(tom.id)).ok

    await asyncio.wait_for(r.engine.run(max_beats=3), timeout=5)

    assert client.all_requests == []


async def test_hearing_is_never_taken_back(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    engine: SalonEngine

    def act() -> None:
        assert engine.apply(Snooze(tom.id)).ok
        assert engine.apply(Post("A second point.")).ok
        assert engine.apply(Post("A third point.")).ok
        assert engine.apply(Wake(tom.id)).ok

    client = ActingClient(
        ['{"message": "First point."}'],
        when=lambda request: is_listen_request(request) and agent_name(request) == "Tom Berg",
        act=act,
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]))
    engine = r.engine

    await r.engine.run(max_beats=1)

    assert len([request for request in calls_of(client, tom) if is_listen_request(request)]) == 1
    assert member(salon.id, tom).heard_seq == 3
