"""The beat loop for one salon, with a fake model client, a fake clock and scripted directors."""

import asyncio
import json
import logging
from dataclasses import replace

import pytest
from factories import T0, make_agent, make_salon, member
from fakes import FakeModelClient, ScriptedDirector, agent_name
from peewee import SqliteDatabase
from rigs import rig

from causeurs.catalog.records import Tuning
from causeurs.catalog.values import tuning_from
from causeurs.engine import EngineOptions
from causeurs.engine.orders import GiveFloor
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, SalonState, StreamKind, UsageKind
from causeurs.hub import SalonUpdate, StatusUpdate, Toast
from causeurs.llm.client import ModelCallError
from causeurs.prompts.settings import GuardSettings
from causeurs.rules.arc import ArcSettings
from causeurs.rules.floor import candidates
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import (
    Invitation,
    Message,
    NewMessage,
    NewUsage,
    Reaction,
    SalonEvent,
    TokenUsage,
    add_message,
    agent_tokens,
    cast,
    floor_facts,
    get_salon,
    messages,
    record_usage,
    salon_tokens,
    set_state,
)
from causeurs.store.streams import entries, entries_of_kind
from causeurs.texts.prompt import NOBODY_YET

NO_GUARD = GuardSettings(
    hate=False, sexual=False, threats=False, private_persons=False, dangerous=False
)


def failed_entries(salon_id: int, agent: Agent) -> list[dict[str, object]]:
    return [
        dict(entry.data) for entry in entries(salon_id, agent.id) if entry.kind == StreamKind.FAILED
    ]


class PausingClient(FakeModelClient):
    """Pauses the salon through the store whenever it is called."""

    def __init__(self, salon_id: int) -> None:
        super().__init__()
        self.salon_id = salon_id

    async def chat(self, request: ChatRequest) -> ChatResult:
        set_state(self.salon_id, SalonState.PAUSED)
        return await super().chat(request)


async def test_a_beat_stores_the_message_and_counts_tokens(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(['{"message": "Hello, salon."}'])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    picked = await r.engine.run_beat()

    assert picked == [sally.id]
    message = Message.get()
    assert (message.author, message.text, message.seq, message.beat) == (
        sally, "Hello, salon.", 1, 1,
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
    r = rig(salon.id, client, ScriptedDirector([[tom.id], [sally.id]]))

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
    r = rig(salon.id, client, ScriptedDirector([[]]))

    assert await r.engine.run_beat() == []
    assert client.requests == []
    assert get_salon(salon.id).beat == 1


async def test_a_failed_call_skips_the_turn_with_an_error_toast(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient([ModelCallError("HTTP 429")])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert r.toasts() == [Toast("error", "Sally Fisher skipped a turn: the model call failed.")]
    assert failed_entries(salon.id, sally) == [
        {"failure": "call", "outburst": False, "tokens": 0, "reasoning": 0}
    ]
    assert "Model call failed for Sally Fisher: HTTP 429" in caplog.text
    assert member(salon.id, sally).state == AgentState.LISTENING
    assert agent_tokens(salon.id, sally.id) == 0


class ErrorThenSlowClient(FakeModelClient):
    """Raises at once for Sally Fisher; answers Tom Berg only after many yields."""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if agent_name(request) == "Sally Fisher":
            raise RuntimeError("boom")
        for _ in range(50):
            await asyncio.sleep(0)
        return await super().chat(request)


async def test_a_failed_speaker_raises_after_the_slow_speaker_lands(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = ErrorThenSlowClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]]))

    with pytest.raises(RuntimeError, match="boom"):
        await r.engine.run_beat()

    assert [message.author_id for message in messages(salon.id)] == [tom.id]


async def test_an_invalid_reply_after_repair_skips_the_turn(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(["nope", "still nope"])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert r.toasts() == [Toast("error", "Sally Fisher skipped a turn: the reply was not valid.")]
    assert [entry["failure"] for entry in failed_entries(salon.id, sally)] == ["invalid"]
    assert "Invalid reply from Sally Fisher: Invalid JSON" in caplog.text
    assert agent_tokens(salon.id, sally.id) == 240


async def test_a_repaired_reply_is_used(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient(["nope", '{"message": "Better."}'])
    r = rig(make_salon(sally).id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert Message.get().text == "Better."
    assert r.toasts() == []


async def test_toasts_never_carry_salon_content(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    client = FakeModelClient(['{"message": "A secret thought."}', ModelCallError("timed out")])
    r = rig(make_salon(sally).id, client, ScriptedDirector([[sally.id]] * 2))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert r.toasts()
    assert all("secret" not in toast.text for toast in r.toasts())


async def test_being_picked_lowers_the_hand_and_uses_up_the_floor(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally, floor_agent=sally)
    Invitation.update(hand_raised_at=salon.created_at).execute()
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert member(salon.id, sally).hand_raised_at is None
    assert get_salon(salon.id).floor_agent_id is None


async def test_a_reply_can_raise_the_hand_again(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    client = FakeModelClient(['{"message": "One more thing later.", "hand": "up"}'])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert member(salon.id, sally).hand_raised_at is not None


async def test_give_floor_sets_the_floor_agent(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([]))

    r.engine.apply(GiveFloor(tom.id))

    assert get_salon(salon.id).floor_agent_id == tom.id
    assert r.kinds() == ["floor"]


async def test_reaching_the_agent_cap_makes_it_spent(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher", token_cap=200)
    salon = make_salon(sally)
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([[sally.id]] * 2))

    await r.engine.run_beat()
    assert member(salon.id, sally).state == AgentState.LISTENING
    with caplog.at_level(logging.INFO):
        await r.engine.run_beat()

    assert member(salon.id, sally).state == AgentState.SPENT
    assert r.toasts() == [Toast("warning", "Sally Fisher has reached its token cap.")]
    assert "Agent spent: Sally Fisher in The triangle of meaning" in caplog.text
    assert candidates(cast(salon.id), floor_facts(salon.id, 0), beat=0) == ()


async def test_raising_the_cap_brings_a_spent_agent_back(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", token_cap=100)
    salon = make_salon(sally)
    director = ScriptedDirector([[sally.id], []])
    r = rig(salon.id, FakeModelClient(), director)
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
    salon = make_salon(sally, token_cap=6_000)
    client = FakeModelClient(prompt_tokens=1_500, completion_tokens=300)
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 5), EngineOptions(guard=NO_GUARD))

    with caplog.at_level(logging.INFO):
        await r.engine.run()

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert len(client.requests) == 2
    assert salon_tokens(salon.id) == 3_600
    assert r.toasts() == [
        Toast("warning", "The triangle of meaning paused: the salon's token cap is reached.")
    ]
    assert "Salon paused: The triangle of meaning (salon token cap reached)" in caplog.text
    assert r.kinds()[-2:] == ["salon_state", "agent_state"]


async def test_run_rests_between_beats_and_stops_after_max_beats(db: SqliteDatabase) -> None:
    sally = make_agent()
    r = rig(
        make_salon(sally).id,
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
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=3)

    assert client.requests == []


async def test_burst_members_compose_from_the_same_moment(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    client = FakeModelClient()
    director = ScriptedDirector([[sally.id, tom.id], [sally.id]])
    r = rig(make_salon(sally, tom).id, client, director)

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
    r = rig(make_salon(sally).id, FakeModelClient(), ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    stored = [(e.seq, e.kind, json.loads(e.payload)) for e in SalonEvent.select()]
    published = [(u.seq, u.kind, u.payload) for u in r.hub.published if isinstance(u, SalonUpdate)]
    assert stored == published


async def test_an_overlong_message_is_a_failed_turn(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", max_tokens=10)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    add_message(
        salon.id,
        NewMessage(get_agent(tom.id), "An existing line.", None, (), 1, T0),
    )
    client = FakeModelClient(
        [json.dumps({"message": "x" * 200, "reactions": [{"message": 1, "emoji": "👍"}]})]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert [message.text for message in Message.select()] == ["An existing line."]
    assert Reaction.select().count() == 0
    assert [
        (entry.kind, dict(entry.data))
        for entry in entries(salon.id, sally.id)
        if entry.kind == StreamKind.TOO_LONG
    ] == [(StreamKind.TOO_LONG, {"text": "x" * 200, "tokens": 50, "limit": 15, "outburst": False})]
    assert r.toasts() == [
        Toast(
            "warning",
            "Sally Fisher skipped a turn: the message was 50 tokens, over the max length of 15.",
        )
    ]
    assert agent_tokens(salon.id, sally.id) == 240


async def test_a_message_within_the_slack_is_shown(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", max_tokens=10)
    salon = make_salon(sally)
    client = FakeModelClient([json.dumps({"message": "x" * 60})])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert [message.text for message in Message.select()] == ["x" * 60]
    assert not [entry for entry in entries(salon.id, sally.id) if entry.kind == StreamKind.TOO_LONG]
    assert r.toasts() == []


async def test_the_call_had_room_for_reasoning(db: SqliteDatabase) -> None:
    sally = make_agent(max_tokens=10)
    client = FakeModelClient()
    r = rig(make_salon(sally).id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert client.requests[0].max_tokens == 10 + 2000


async def test_reasoning_text_goes_to_the_agents_stream_only(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    result = ChatResult(
        json.dumps({"message": "A line."}), 100, 20, reasoning_text="I should disagree."
    )
    client = FakeModelClient([result])
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [sally.id]]))

    await r.engine.run_beat()
    await r.engine.run_beat()

    reasoning = [
        entry for entry in entries(salon.id, sally.id) if entry.kind == StreamKind.REASONING
    ]
    assert [(entry.kind, dict(entry.data)) for entry in reasoning] == [
        (StreamKind.REASONING, {"text": "I should disagree."})
    ]
    assert all("I should disagree." not in event.payload for event in SalonEvent.select())
    assert all(
        "I should disagree." not in message.content
        for request in client.requests
        for message in request.messages
    )


async def test_cached_tokens_are_recorded_and_published(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient(cached_tokens=70)
    r = rig(make_salon(sally).id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert TokenUsage.get().cached_tokens == 70
    tokens = [
        item for item in r.hub.published if isinstance(item, StatusUpdate) and item.kind == "tokens"
    ]
    assert tokens[0].payload["cached_tokens"] == 70


async def test_each_call_reports_its_seconds(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(
        call_seconds=2.5, guard_script=[ChatResult('{"verdict": "pass"}', 30, 2)]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    client.clock = r.clock

    await r.engine.run_beat()

    tokens = [
        item for item in r.hub.published if isinstance(item, StatusUpdate) and item.kind == "tokens"
    ]
    assert [(item.payload["kind"], item.payload["seconds"]) for item in tokens] == [
        ("speaking", 2.5),
        ("guard", 2.5),
    ]


async def test_no_call_starts_once_the_salon_is_paused(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = PausingClient(salon.id)
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id, tom.id, ida.id]]),
        EngineOptions(ceiling=1),
    )

    await r.engine.run_beat()

    assert len(client.requests) == 1
    assert get_salon(salon.id).state == SalonState.PAUSED
    assert all(member(salon.id, agent).state == AgentState.LISTENING for agent in (sally, tom, ida))


async def test_the_cap_is_checked_before_every_call(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, token_cap=4_000)
    client = FakeModelClient(prompt_tokens=1_500, completion_tokens=300)
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id, tom.id]]),
        EngineOptions(ceiling=1, guard=NO_GUARD),
    )

    await r.engine.run_beat()

    assert len(client.requests) == 1
    assert get_salon(salon.id).state == SalonState.PAUSED
    assert r.toasts() == [
        Toast("warning", "The triangle of meaning paused: the salon's token cap is reached.")
    ]


async def test_reservations_are_released(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, token_cap=12_000)
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([[sally.id]] * 5))

    await r.engine.run(max_beats=5)

    assert Message.select().where(Message.author == sally).count() == 5
    assert r.toasts() == []


async def test_a_repair_that_would_pass_the_cap_is_not_made(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, token_cap=10_000)
    client = FakeModelClient(["x" * 40_000, '{"message": "Fixed."}'])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), EngineOptions(guard=NO_GUARD))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert len(client.requests) == 1
    assert Message.select().count() == 0
    assert get_salon(salon.id).state == SalonState.PAUSED
    assert r.toasts() == [
        Toast("warning", "The triangle of meaning paused: the salon's token cap is reached."),
        Toast("error", "Sally Fisher skipped a turn: the reply was not valid."),
    ]
    assert agent_tokens(salon.id, sally.id) == 120
    assert "Invalid reply from Sally Fisher: Invalid JSON" in caplog.text


async def test_repair_reservations_are_released(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, token_cap=12_000)
    client = FakeModelClient(["nope", '{"message": "Fine."}'] * 5)
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 5), EngineOptions(guard=NO_GUARD))

    await r.engine.run(max_beats=5)

    assert Message.select().where(Message.author == sally).count() == 5
    assert r.toasts() == []


async def test_a_cut_off_reply_is_a_warning_and_costs_its_tokens(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(
        [ChatResult('{"message": "Half', 100, 400, reasoning_tokens=380, finish_reason="length")]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert len(client.requests) == 1
    assert Message.select().count() == 0
    assert agent_tokens(salon.id, sally.id) == 500
    assert TokenUsage.get().reasoning_tokens == 380
    assert r.toasts() == [
        Toast(
            "warning",
            "Sally Fisher skipped a turn: the reply was cut off at 400 tokens, "
            "380 of them reasoning.",
        )
    ]
    assert failed_entries(salon.id, sally) == [
        {"failure": "cut_off", "outburst": False, "tokens": 400, "reasoning": 380}
    ]
    assert "Reply cut off for Sally Fisher: 400 tokens, 380 of them reasoning" in caplog.text


class RefusingClient(FakeModelClient):
    """A model that takes no call at one reasoning effort."""

    refuses = "low"

    async def chat(self, request: ChatRequest) -> ChatResult:
        refused = request.reasoning_effort if request.reasoning_effort == self.refuses else None
        return replace(await super().chat(request), refused_effort=refused)


@pytest.mark.parametrize(
    ("setting", "refuses", "effort", "said"),
    [
        (
            "high",
            "high",
            "high",
            "Sally Fisher's model, test-model, refuses the reasoning effort High, "
            "so it reasons as it likes. Pick another effort or another model.",
        ),
        (
            "off",
            "none",
            "off",
            "Sally Fisher's model, test-model, refuses the reasoning effort Off, "
            "so it reasons as it likes. Pick another effort or another model.",
        ),
        (
            "model_default",
            "low",
            "low",
            "Sally Fisher's model, test-model, refuses the reasoning effort Low, which "
            "Sally Fisher listens with, so it reasons as it likes while it listens. "
            "Pick another model, or turn reasoning off.",
        ),
    ],
)
async def test_the_effort_refused_is_the_one_told_and_once(
    db: SqliteDatabase, setting: str, refuses: str, effort: str, said: str
) -> None:
    """Listening lowers the agent's effort, so what is refused may not be what the agent has."""
    sally = make_agent("Sally Fisher", reasoning_effort=setting)
    tom = make_agent("Tom Berg", model="other-model")
    salon = make_salon(sally, tom)
    client = RefusingClient()
    client.refuses = refuses
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]] * 3))

    for _ in range(3):
        await r.engine.run_beat()
        await r.engine.listening.wait()

    ours = [toast for toast in r.toasts() if toast.text.startswith("Sally")]
    assert ours == [Toast("warning", said)]
    refused = [
        dict(entry.data)
        for entry in entries(salon.id, sally.id)
        if entry.kind == StreamKind.REASONING_REFUSED
    ]
    assert refused == [{"model": "test-model", "effort": effort}]


async def test_a_raised_cap_brings_an_agent_back_at_once(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([]))
    r.engine.context.recorder.set_agent_state(get_agent(tom.id), AgentState.SPENT)
    r.engine.context.recorder.post_message(get_agent(sally.id), "Hello", None, (), 0)

    r.engine.caps_changed()
    await r.engine.listening.wait()

    assert [agent_name(request) for request in client.listen_requests] == ["Tom Berg"]
    assert member(salon.id, tom).state is not AgentState.SPENT


async def test_a_lowered_cap_waits_for_the_next_beat(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg", token_cap=1000)
    salon = make_salon(sally, tom)
    record_usage(salon.id, NewUsage(tom.id, UsageKind.SPEAKING, 1000, 0, 0, T0))
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([[]]))

    r.engine.caps_changed()
    before = member(salon.id, tom).state
    await r.engine.run_beat()

    assert before is not AgentState.SPENT
    assert member(salon.id, tom).state is AgentState.SPENT


async def test_reasoning_tokens_are_published(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient([ChatResult('{"message": "Hi"}', 100, 20, reasoning_tokens=15)])
    r = rig(make_salon(sally).id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    tokens = [
        item for item in r.hub.published if isinstance(item, StatusUpdate) and item.kind == "tokens"
    ]
    assert tokens[0].payload["reasoning_tokens"] == 15


def test_the_options_carry_the_guard() -> None:
    assert EngineOptions.from_tuning(tuning_from({"guard.model": "m"})).guard.model == "m"


def test_the_options_carry_the_arc() -> None:
    assert EngineOptions.from_tuning(replace(Tuning(), arc=ArcSettings(window=8))).arc.window == 8


def test_new_options_keep_the_ceiling(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())
    engine = rig(
        salon.id, FakeModelClient(), ScriptedDirector([[]]), EngineOptions(ceiling=3)
    ).engine

    engine.use_options(EngineOptions(ceiling=1, rest_seconds=5.0))

    assert engine.context.options.ceiling == 3
    assert engine.context.options.rest_seconds == 5.0


async def test_a_turn_without_a_guard_call_releases_its_guard_part(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, token_cap=12_000)
    client = FakeModelClient(["{}", "{}", ModelCallError("HTTP 500"), "{}"])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 5))

    await r.engine.run(max_beats=5)

    assert Message.select().where(Message.author == sally).count() == 1
    assert get_salon(salon.id).state == SalonState.RUNNING
    cap = Toast("warning", "The triangle of meaning paused: the salon's token cap is reached.")
    assert cap not in r.toasts()


async def test_a_pause_by_the_engine_notes_its_reason(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    cap_salon = make_salon(sally, token_cap=6_000)
    cap_client = FakeModelClient(prompt_tokens=1_500, completion_tokens=300)
    cap_rig = rig(
        cap_salon.id,
        cap_client,
        ScriptedDirector([[sally.id]] * 5),
        EngineOptions(guard=NO_GUARD),
    )
    await cap_rig.engine.run()

    tom = make_agent("Tom Berg")
    budget_salon = make_salon(tom)
    budget_client = FakeModelClient([ModelCallError("HTTP 402 (budget)", budget=True)])
    budget_rig = rig(budget_salon.id, budget_client, ScriptedDirector([[tom.id]]))
    await budget_rig.engine.run_beat()

    assert dict(entries_of_kind(cap_salon.id, StreamKind.SALON_STATE)[-1].data) == {
        "state": "paused",
        "reason": "salon_cap",
    }
    assert dict(entries_of_kind(budget_salon.id, StreamKind.SALON_STATE)[-1].data) == {
        "state": "paused",
        "reason": "budget",
    }
