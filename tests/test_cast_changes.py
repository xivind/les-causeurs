"""The cast changes while the salon runs: prompts, calls and the floor."""

from dataclasses import dataclass
from itertools import pairwise

from factories import T0, make_agent, make_salon
from fakes import (
    EveryoneDirector,
    FakeClock,
    FakeModelClient,
    RecordingHub,
    ScriptedDirector,
    agent_name,
    is_listen_request,
)
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import Invite, Snooze, Wake
from causeurs.facts.chat import ChatRequest
from causeurs.facts.records import CastMember
from causeurs.prompts.settings import PromptSettings
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.salon import NewMessage, Salon, add_message, cast, get_salon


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
