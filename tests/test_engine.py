"""The beat loop for one salon, with a fake model client, a fake clock and scripted directors."""

import json
import logging
from dataclasses import dataclass

import pytest
from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.facts.enums import AgentState, SalonState
from causeurs.facts.records import CastMember
from causeurs.hub import SalonUpdate, StatusUpdate, Toast
from causeurs.llm.client import ModelCallError
from causeurs.rules.floor import candidates
from causeurs.store.agents import Agent
from causeurs.store.salon import (
    Invitation,
    Message,
    Salon,
    SalonEvent,
    agent_tokens,
    cast,
    floor_facts,
    get_salon,
)
from causeurs.texts.prompt import NOBODY_YET


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub
    clock: FakeClock

    def toasts(self) -> list[Toast]:
        return [item for item in self.hub.published if isinstance(item, Toast)]

    def kinds(self) -> list[str]:
        return [
            item.kind
            for item in self.hub.published
            if isinstance(item, (SalonUpdate, StatusUpdate))
        ]


def rig(
    salon: Salon,
    client: FakeModelClient,
    director: ScriptedDirector,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return Rig(SalonEngine(salon.id, deps, options), hub, clock)


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


async def test_a_beat_stores_the_message_and_counts_tokens(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(['{"message": "Hello, room."}'])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    picked = await r.engine.run_beat()

    assert picked == [sally.id]
    message = Message.get()
    assert (message.author, message.text, message.seq, message.beat) == (
        sally, "Hello, room.", 1, 1,
    )  # fmt: skip
    assert agent_tokens(salon.id, sally.id) == 120
    assert member(salon.id, sally).state == AgentState.LISTENING
    assert member(salon.id, sally).last_picked_beat == 1
    assert r.kinds() == ["agent_state", "tokens", "message", "agent_state"]
    assert r.toasts() == []


async def test_the_request_is_built_from_the_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[tom.id], [sally.id]]))

    await r.engine.run_beat()
    await r.engine.run_beat()

    request = client.requests[1]
    assert request.model == "test-model"
    assert "Name: Sally Fisher" in request.messages[0].content
    assert "In the salon: Tom Berg (semiotician), and you." in request.messages[0].content
    assert "#1 Tom Berg: Line 1" in request.messages[1].content


async def test_nobody_picked_means_no_calls(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[]]))

    assert await r.engine.run_beat() == []
    assert client.requests == []
    assert get_salon(salon.id).beat == 1


async def test_a_failed_call_skips_the_turn_with_an_error_toast(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient([ModelCallError("HTTP 429")])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert r.toasts() == [Toast("error", "Sally Fisher skipped a turn: the model call failed.")]
    assert "Model call failed for Sally Fisher: HTTP 429" in caplog.text
    assert member(salon.id, sally).state == AgentState.LISTENING
    assert agent_tokens(salon.id, sally.id) == 0


async def test_an_invalid_reply_after_repair_skips_the_turn(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(["nope", "still nope"])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert r.toasts() == [Toast("error", "Sally Fisher skipped a turn: the reply was not valid.")]
    assert "Invalid reply from Sally Fisher after one repair attempt: Invalid JSON" in caplog.text
    assert agent_tokens(salon.id, sally.id) == 240


async def test_a_repaired_reply_is_used(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient(["nope", '{"message": "Better."}'])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert Message.get().text == "Better."
    assert r.toasts() == []


async def test_toasts_never_carry_salon_content(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    client = FakeModelClient(['{"message": "A secret thought."}', ModelCallError("timed out")])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]] * 2))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert r.toasts()
    assert all("secret" not in toast.text for toast in r.toasts())


async def test_being_picked_lowers_the_hand_and_uses_up_the_floor(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally, floor_agent=sally)
    Invitation.update(hand_raised_at=salon.created_at).execute()
    r = rig(salon, FakeModelClient(), ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert member(salon.id, sally).hand_raised_at is None
    assert get_salon(salon.id).floor_agent_id is None


async def test_a_reply_can_raise_the_hand_again(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    client = FakeModelClient(['{"message": "One more thing later.", "hand": "up"}'])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert member(salon.id, sally).hand_raised_at is not None


async def test_give_floor_sets_the_floor_agent(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    r = rig(salon, FakeModelClient(), ScriptedDirector([]))

    r.engine.give_floor(tom.id)

    assert get_salon(salon.id).floor_agent_id == tom.id
    assert r.kinds() == ["floor"]


async def test_reaching_the_agent_cap_makes_it_spent(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher", token_cap=200)
    salon = make_salon(sally)
    r = rig(salon, FakeModelClient(), ScriptedDirector([[sally.id]] * 2))

    await r.engine.run_beat()
    assert member(salon.id, sally).state == AgentState.LISTENING
    with caplog.at_level(logging.INFO):
        await r.engine.run_beat()

    assert member(salon.id, sally).state == AgentState.SPENT
    assert r.toasts() == [Toast("warning", "Sally Fisher is spent: its token cap is reached.")]
    assert "Agent spent: Sally Fisher in The triangle of meaning" in caplog.text
    assert candidates(cast(salon.id), floor_facts(salon.id), beat=0) == ()


async def test_raising_the_cap_brings_a_spent_agent_back(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", token_cap=100)
    salon = make_salon(sally)
    director = ScriptedDirector([[sally.id], []])
    r = rig(salon, FakeModelClient(), director)
    await r.engine.run_beat()
    assert member(salon.id, sally).state == AgentState.SPENT

    Agent.update(token_cap=1000).execute()
    await r.engine.run_beat()

    assert member(salon.id, sally).state == AgentState.LISTENING
    assert [c.agent_id for c in director.views[1].candidates] == [sally.id]


async def test_reaching_the_salon_cap_pauses_the_salon(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, token_cap=200)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 5))

    with caplog.at_level(logging.INFO):
        await r.engine.run()

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert len(client.requests) == 2
    assert r.toasts() == [
        Toast("warning", "The triangle of meaning paused: the salon's token cap is reached.")
    ]
    assert "Salon paused: The triangle of meaning (salon token cap reached)" in caplog.text
    assert r.kinds()[-1] == "salon_state"


async def test_run_rests_between_beats_and_stops_after_max_beats(db: SqliteDatabase) -> None:
    sally = make_agent()
    r = rig(
        make_salon(sally),
        FakeModelClient(),
        ScriptedDirector([[sally.id]] * 9),
        EngineOptions(rest_seconds=2.0),
    )

    await r.engine.run(max_beats=3)

    assert Message.select().count() == 3
    assert r.clock.sleeps == [2.0, 2.0, 2.0]


async def test_run_does_nothing_in_a_paused_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient()
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=3)

    assert client.requests == []


async def test_burst_members_compose_from_the_same_moment(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    client = FakeModelClient()
    director = ScriptedDirector([[sally.id, tom.id], [sally.id]])
    r = rig(make_salon(sally, tom), client, director)

    await r.engine.run_beat()
    await r.engine.run_beat()

    first, second = (r.messages[2].content for r in client.requests[:2])
    third = client.requests[2].messages[1].content
    assert NOBODY_YET in first
    assert NOBODY_YET in second
    assert "#1 Sally Fisher: Line 1" in third
    assert "#2 Tom Berg: Line 2" in third
    assert [m.beat for m in Message.select().order_by(Message.seq)] == [1, 1, 2]


async def test_salon_events_in_the_database_match_what_was_published(db: SqliteDatabase) -> None:
    sally = make_agent()
    r = rig(make_salon(sally), FakeModelClient(), ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    stored = [(e.seq, e.kind, json.loads(e.payload)) for e in SalonEvent.select()]
    published = [(u.seq, u.kind, u.payload) for u in r.hub.published if isinstance(u, SalonUpdate)]
    assert stored == published
