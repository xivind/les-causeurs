"""The services: creating salons, running the one engine, and sending the Chair's orders."""

import asyncio
import logging
from datetime import timedelta

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.catalog.records import SalonSettings
from causeurs.engine import EngineOptions
from causeurs.engine.orders import Close, OrderResult, Pause, SetTopic
from causeurs.engine.recorder import Recorder
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    ChangeAuthor,
    ChangeKind,
    EventKind,
    Mode,
    Phase,
    Problem,
    SalonChange,
    SalonState,
    StreamKind,
    UsageKind,
)
from causeurs.facts.records import Cause, FieldChange, SalonStateFacts, Stamp
from causeurs.hub import Toast
from causeurs.rules.floor import Director
from causeurs.services.salons import SalonNotFound, SalonRefused, SalonResult, SalonService
from causeurs.services.settings import SettingsService
from causeurs.store import evolution as evolution_store
from causeurs.store.agents import agent_facts, built_in
from causeurs.store.salon import (
    Invitation,
    Message,
    NewMessage,
    NewUsage,
    Salon,
    add_message,
    add_salon_change,
    add_state,
    all_salons,
    cast,
    events_from,
    find_salon,
    get_salon,
    invitation_counts,
    record_usage,
    set_agent_state,
    set_state,
)
from causeurs.store.streams import add_entry, entries_of_kind


def service(
    client: FakeModelClient | None = None,
    director: Director | None = None,
    options: EngineOptions | None = None,
) -> tuple[SalonService, RecordingHub, FakeClock]:
    hub, clock = RecordingHub(), FakeClock()
    return (
        SalonService(
            hub,
            clock,
            client if client is not None else FakeModelClient(),
            director if director is not None else ScriptedDirector([[]]),
            options,
        ),
        hub,
        clock,
    )


async def nothing_runs(salons: SalonService) -> bool:
    """Whether another salon may start: it may only when no engine runs."""
    other = make_salon(make_agent("Una Rowe"), state=SalonState.PAUSED.value)
    result = await salons.start(other.id, max_beats=0)
    await salons.wait()
    return result.ok


def salon_changes(salon_id: int) -> list[tuple[EventKind, str]]:
    """The salon_change entries the agents see, in order: the kind and the change value."""
    return [
        (event.kind, str(event.data["change"]))
        for event in events_from(salon_id, 1)
        if event.kind is EventKind.SALON_CHANGE
    ]


FIELDS = {
    "topic": "  Who owns a river?  ",
    "goal": "",
    "mode": "town_hall",
    "max_agents": "6",
    "token_cap": "200000",
    "conversation_max_tokens": "3000",
    "summary_max_tokens": "600",
}


class PausingClient(FakeModelClient):
    """Pauses its salon through the service after the first call, as the Chair would."""

    def __init__(self) -> None:
        super().__init__()
        self.salons: SalonService | None = None
        self.salon_id = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if len(self.requests) == 1 and self.salons is not None:
            self.salons.send(self.salon_id, Pause())
        return result


class WaitingClient(FakeModelClient):
    """Holds its first call until the test releases it, so a call is in flight."""

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.started.set()
        await self.release.wait()
        return await super().chat(request)


async def test_start_refuses_a_second_running_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally, state=SalonState.PAUSED.value, topic="The first topic")
    second = make_salon(tom, state=SalonState.PAUSED.value, topic="A second topic")
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    await salons.start(first.id)
    result = await salons.start(second.id)
    salons.send(first.id, Pause())
    await salons.wait()

    assert result == OrderResult(False, "The first topic is running. Pause or close it first.")
    assert get_salon(second.id).state is SalonState.PAUSED


async def test_start_refuses_a_closed_salon(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.CLOSED.value)
    salons, _, _ = service()

    result = await salons.start(salon.id)

    assert result == OrderResult(False, "The triangle of meaning is closed.")
    assert await nothing_runs(salons)
    assert get_salon(salon.id).state is SalonState.CLOSED


async def test_a_salon_runs_until_paused(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = PausingClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    client.salons, client.salon_id = salons, salon.id

    result = await salons.start(salon.id)
    await salons.wait()

    assert result == OrderResult(
        True,
        "The triangle of meaning is running. The Rapporteur has no model, "
        "so a long conversation gets no summary.",
        warning=True,
    )
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert await nothing_runs(salons)
    assert [message.text for message in Message.select()] == ["Line 1"]


async def test_the_totals_split_speaking_and_listening(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom, state=SalonState.PAUSED.value)
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    await salons.start(salon.id, attended=True, max_beats=1)
    await salons.wait()

    assert salons.agent_tokens_by_kind(salon.id, sally.id) == {
        UsageKind.SPEAKING: 120,
        UsageKind.LISTENING: 0,
        UsageKind.GUARD: 0,
    }
    assert salons.agent_tokens_by_kind(salon.id, tom.id) == {
        UsageKind.SPEAKING: 0,
        UsageKind.LISTENING: 120,
        UsageKind.GUARD: 0,
    }
    assert sum(salons.agent_tokens_by_kind(salon.id, tom.id).values()) == salons.agent_tokens(
        salon.id, tom.id
    )


async def test_resuming_in_person_after_leaving_tells_the_agents(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value, beat=1, stretch_chair_present=True)
    add_salon_change(salon.id, SalonChange.CHAIR_LEFT, "", T0)
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    await salons.start(salon.id, attended=True)
    salons.send(salon.id, Pause())
    await salons.wait()

    assert salon_changes(salon.id) == [
        (EventKind.SALON_CHANGE, "chair_left"),
        (EventKind.SALON_CHANGE, "chair_returned"),
    ]
    assert get_salon(salon.id).stretch.chair_present is True


async def test_resuming_unattended_tells_the_agents(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value, beat=1, stretch_chair_present=True)
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    await salons.start(salon.id, attended=False)
    salons.send(salon.id, Pause())
    await salons.wait()

    assert salon_changes(salon.id) == [(EventKind.SALON_CHANGE, "chair_left")]
    assert get_salon(salon.id).stretch.chair_present is False


async def test_resuming_as_before_writes_no_entry(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value, beat=1, stretch_chair_present=True)
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    await salons.start(salon.id, attended=True)
    salons.send(salon.id, Pause())
    await salons.wait()

    assert salon_changes(salon.id) == []
    assert get_salon(salon.id).stretch.chair_present is True


async def test_a_first_start_writes_no_entry(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))
    salon = salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, [sally.id])

    await salons.start(salon.id, attended=True)
    salons.send(salon.id, Pause())
    await salons.wait()

    assert get_salon(salon.id).beat == 0
    assert salon_changes(salon.id) == []
    assert get_salon(salon.id).stretch.chair_present is True


def test_create_salon_with_a_goal(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salons, _, _ = service()

    salon = salons.create_salon(
        "The triangle of meaning", Mode.FREE_FLOOR, [sally.id], goal="Agree on one example"
    )

    stored = get_salon(salon.id)
    assert salon.goal == "Agree on one example"
    assert stored.goal == "Agree on one example"
    assert stored.stretch.goal == "Agree on one example"


def test_a_new_salon_takes_the_stored_defaults(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salons, _, clock = service()
    settings = SettingsService(clock, salons)
    settings.save("salon.token_cap", "200000")
    settings.save("salon.max_agents", "3")

    salon = salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, [sally.id])

    stored = get_salon(salon.id)
    assert (stored.token_cap, stored.max_agents) == (200_000, 3)


def test_a_cast_too_large_is_refused(db: SqliteDatabase) -> None:
    agents = [make_agent(f"Agent {index}") for index in range(3)]
    salons, _, clock = service()
    SettingsService(clock, salons).save("salon.max_agents", "2")

    with pytest.raises(SalonRefused) as info:
        salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, [a.id for a in agents])

    assert str(info.value) == "A salon takes at most 2 agents; this cast has 3."
    assert Salon.select().count() == 0


def test_given_salon_settings_win(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salons, _, _ = service()

    salon = salons.create_salon(
        "The triangle of meaning",
        Mode.FREE_FLOOR,
        [sally.id],
        settings=SalonSettings(30_000, 3),
    )

    stored = get_salon(salon.id)
    assert (stored.token_cap, stored.max_agents) == (30_000, 3)


def test_send_without_an_engine_uses_the_store(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    salons, hub, _ = service()

    result = salons.send(salon.id, SetTopic("A new topic"))

    assert result == OrderResult(True, "The topic is set.")
    assert get_salon(salon.id).topic == "A new topic"
    assert hub.published


def test_pause_running_salons(db: SqliteDatabase, caplog: pytest.LogCaptureFixture) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally)
    second = make_salon(tom, topic="A second topic", state=SalonState.RUNNING_UNATTENDED.value)
    salons, _, _ = service()

    with caplog.at_level(logging.INFO, logger="causeurs.services.salons"):
        paused = salons.pause_running_salons()

    assert paused == [first.id, second.id]
    assert get_salon(first.id).state is SalonState.PAUSED
    assert get_salon(second.id).state is SalonState.PAUSED
    assert [record.getMessage() for record in caplog.records] == [
        "Salon paused at start-up: The triangle of meaning",
        "Salon paused at start-up: A second topic",
    ]


async def test_an_engine_error_pauses_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = FakeModelClient([RuntimeError("boom")])
    salons, hub, _ = service(client=client, director=ScriptedDirector([[sally.id]]))

    result = await salons.start(salon.id)
    await salons.wait()

    assert result == OrderResult(
        True,
        "The triangle of meaning is running. The Rapporteur has no model, "
        "so a long conversation gets no summary.",
        warning=True,
    )
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert await nothing_runs(salons)
    assert Toast("error", "The triangle of meaning paused: something went wrong.") in hub.published


async def test_a_salon_whose_beats_are_done_is_paused(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    salons, _, _ = service(director=ScriptedDirector([[sally.id], [sally.id]]))

    with caplog.at_level(logging.INFO, logger="causeurs.services.salons"):
        await salons.start(salon.id, max_beats=2)
        await salons.wait()

    assert get_salon(salon.id).state is SalonState.PAUSED
    assert [record.getMessage() for record in caplog.records] == [
        "Salon paused after its last beat: The triangle of meaning"
    ]
    assert await nothing_runs(salons)


async def test_start_while_the_last_calls_land_says_so(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally, state=SalonState.PAUSED.value, topic="First")
    second = make_salon(tom, state=SalonState.PAUSED.value, topic="Second")
    client = WaitingClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    await salons.start(first.id)
    await client.started.wait()
    salons.send(first.id, Pause())

    result = await salons.start(second.id)

    assert result == OrderResult(
        False, "First is still finishing its last calls. Try again in a moment."
    )
    client.release.set()
    await salons.wait()
    assert (await salons.start(second.id)).ok
    salons.send(second.id, Pause())
    await salons.wait()


def test_states_and_remarks(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent("Sally Fisher"))
    salons, _, _ = service()
    state = SalonStateFacts(
        message_seq=1,
        phase=Phase.OPENING,
        taking_sides=0.0,
        disagreement=0.0,
        heat=0.0,
        stage=1,
        moved_since_debate=False,
        answers=1.0,
        forks=0.0,
        repeats=0.0,
        ignores=0.0,
        servile=0,
        episodes=(),
    )
    add_state(salon.id, state, T0)
    add_entry(
        salon.id,
        None,
        StreamKind.REMARK,
        {"problem": "circling", "episode_start": 1, "message_seq": 2},
        T0,
    )
    add_entry(
        salon.id,
        None,
        StreamKind.REMARK,
        {"problem": None, "episode_start": None, "message_seq": 3},
        T0,
    )

    assert salons.states(salon.id) == [state]
    assert salons.remarks(salon.id) == [Problem.CIRCLING, None]


def test_the_overview_leaves_out_archived_salons(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    paused = make_salon(sally, state=SalonState.PAUSED.value, topic="P", created_at=T0)
    closed = make_salon(
        sally, state=SalonState.CLOSED.value, topic="C", created_at=T0 + timedelta(hours=1)
    )
    archived = make_salon(
        sally, state=SalonState.ARCHIVED.value, topic="A", created_at=T0 + timedelta(hours=2)
    )
    add_message(
        paused.id,
        NewMessage(agent_facts(sally), "One", None, (), 1, T0 + timedelta(hours=3)),
    )
    salons, _, _ = service()

    assert [summary.salon.id for summary in salons.overview()] == [paused.id, closed.id]
    assert [summary.salon.id for summary in salons.archived()] == [archived.id]


def test_equal_times_put_the_newer_salon_first(db: SqliteDatabase) -> None:
    first = make_salon(make_agent(), state=SalonState.PAUSED.value, topic="First", created_at=T0)
    second = make_salon(
        make_agent("Tom Berg"), state=SalonState.PAUSED.value, topic="Second", created_at=T0
    )
    salons, _, _ = service()

    assert [summary.salon.id for summary in salons.overview()] == [second.id, first.id]


def test_a_summary(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, state=SalonState.PAUSED.value)
    Invitation.update(snoozed=True).where(
        (Invitation.salon == salon.id) & (Invitation.agent == tom)
    ).execute()
    record_usage(salon.id, NewUsage(sally.id, UsageKind.SPEAKING, 120, 0, 30, T0))
    record_usage(salon.id, NewUsage(tom.id, UsageKind.SPEAKING, 50, 0, 0, T0))
    salons, _, _ = service()

    summary = salons.summary(salon.id)

    assert tuple(member.name for member in summary.cast) == ("Sally Fisher", "Tom Berg")
    assert summary.tokens == 200
    assert summary.last_activity == T0
    assert summary.closed_at is None


def test_closed_at_is_when_it_was_closed(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    never = make_salon(
        make_agent("Tom Berg"), state=SalonState.PAUSED.value, topic="Never", created_at=T0
    )
    twice = make_salon(make_agent("Ann Bell"), state=SalonState.PAUSED.value, created_at=T0)
    salons, _, clock = service()
    t1 = clock.now()

    salons.send(salon.id, Close())
    clock.advance(3600)
    set_state(salon.id, SalonState.ARCHIVED)
    add_entry(twice.id, None, StreamKind.SALON_STATE, {"state": SalonState.CLOSED.value}, T0)
    add_entry(
        twice.id,
        None,
        StreamKind.SALON_STATE,
        {"state": SalonState.CLOSED.value},
        T0 + timedelta(hours=1),
    )
    add_entry(
        twice.id,
        None,
        StreamKind.SALON_STATE,
        {"state": SalonState.PAUSED.value},
        T0 + timedelta(hours=2),
    )

    assert salons.summary(salon.id).closed_at == t1
    assert salons.summary(never.id).closed_at is None
    assert salons.summary(twice.id).closed_at == T0 + timedelta(hours=1)


def test_the_mark_goes_with_the_next_message(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    other = make_salon(sally, tom, topic="Another topic")
    salons, hub, clock = service()
    recorder = Recorder(salon.id, hub, clock)
    facts = agent_facts(sally)

    recorder.note(facts, "memory_notes", "A note.", 1000)

    seats = salons.seats(salon.id)
    assert seats[0].mark is not None
    assert seats[0].mark.kind is ChangeKind.NOTED
    assert seats[1].mark is None

    clock.advance(1)
    recorder.post_message(facts, "A message.", None, (), 1)
    assert salons.seats(salon.id)[0].mark is None

    clock.advance(1)
    recorder.post_message(facts, "It moved me.", None, (), 2)
    recorder.changed_itself(facts, FieldChange("politeness", 5, 6), Cause("I grew."))
    mark = salons.seats(salon.id)[0].mark
    assert mark is not None
    assert (mark.kind, mark.field) == (ChangeKind.CHANGED, "politeness")

    clock.advance(1)
    recorder.post_message(facts, "Another message.", None, (), 3)
    assert salons.seats(salon.id)[0].mark is None

    clock.advance(1)
    Recorder(other.id, hub, clock).note(facts, "memory_notes", "Elsewhere.", 1000)
    assert salons.seats(salon.id)[0].mark is None
    assert salons.seats(other.id)[0].mark is not None


def test_the_mark_is_never_a_users_record_from_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    salons, _, clock = service()
    evolution_store.change_agent(
        sally.id,
        [FieldChange("politeness", 5, 6)],
        Stamp(ChangeAuthor.YOU, clock.now(), salon.id),
    )

    assert salons.seats(salon.id)[0].mark is None

    evolution_store.change_agent(
        sally.id,
        [FieldChange("politeness", 6, 7)],
        Stamp(ChangeAuthor.AGENT, clock.now(), salon.id),
        Cause("I grew."),
    )

    mark = salons.seats(salon.id)[0].mark
    assert mark is not None
    assert mark.author is ChangeAuthor.AGENT


def test_an_unknown_salon_is_not_found(db: SqliteDatabase) -> None:
    salons, _, _ = service()

    with pytest.raises(SalonNotFound):
        salons.summary(999)


def test_add_creates_a_paused_salon(db: SqliteDatabase, caplog: pytest.LogCaptureFixture) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _, _ = service()

    with caplog.at_level(logging.INFO, logger="causeurs.services.salons"):
        result = salons.add(FIELDS, [str(sally.id), str(tom.id)])

    assert result.ok
    assert result.message == "Who owns a river? is created."
    assert result.errors == {}
    assert result.salon is not None
    stored = get_salon(result.salon.id)
    assert result.salon == stored
    assert stored.topic == "Who owns a river?"
    assert stored.goal == ""
    assert stored.mode is Mode.TOWN_HALL
    assert stored.state is SalonState.PAUSED
    assert stored.max_agents == 6
    assert stored.token_cap == 200_000
    assert [member.agent.name for member in cast(stored.id)] == ["Sally Fisher", "Tom Berg"]
    assert [record.getMessage() for record in caplog.records] == [
        "Salon created: Who owns a river?"
    ]


def test_an_untitled_salon_is_named_by_its_id(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _, _ = service()

    result = salons.add({**FIELDS, "topic": ""}, [str(sally.id), str(tom.id)])

    assert result.salon is not None
    assert result.message == f"Salon {result.salon.id} is created."


def test_a_goal_is_stored(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _, _ = service()

    result = salons.add({**FIELDS, "goal": " A map "}, [str(sally.id), str(tom.id)])

    assert result.salon is not None
    stored = get_salon(result.salon.id)
    assert stored.goal == "A map"
    assert stored.stretch.goal == "A map"


def test_one_agent_is_too_few(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salons, _, _ = service()
    expected = SalonResult(
        False,
        "Not created: check the marked fields.",
        None,
        {"cast": "A salon needs at least 2 agents."},
    )

    assert salons.add(FIELDS, [str(sally.id)]) == expected
    assert salons.add(FIELDS, []) == expected


def test_a_cast_above_the_forms_most_agents_is_refused(db: SqliteDatabase) -> None:
    sally, tom, ana = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ana")
    salons, _, _ = service()

    result = salons.add({**FIELDS, "max_agents": "2"}, [str(sally.id), str(tom.id), str(ana.id)])

    assert result == SalonResult(
        False,
        "Not created: check the marked fields.",
        None,
        {"cast": "A salon takes at most 2 agents; this cast has 3."},
    )
    assert salons.add({**FIELDS, "max_agents": "2"}, [str(sally.id), str(tom.id)]).ok


def test_an_agent_named_twice_counts_once(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _, _ = service()

    result = salons.add(FIELDS, [str(sally.id), str(sally.id), str(tom.id)])

    assert result.salon is not None
    assert [member.agent.name for member in cast(result.salon.id)] == ["Sally Fisher", "Tom Berg"]


def test_unknown_agents_are_refused(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    rapporteur = built_in(AgentKind.RAPPORTEUR)
    salons, _, _ = service()
    expected = SalonResult(
        False,
        "Not created: check the marked fields.",
        None,
        {"cast": "An agent in this cast no longer exists."},
    )

    for unknown in ("999", "x", str(rapporteur.id)):
        assert salons.add(FIELDS, [str(sally.id), str(tom.id), unknown]) == expected
    assert all_salons() == []


def test_refused_fields_store_nothing(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _, _ = service()

    result = salons.add(
        {**FIELDS, "mode": "chaos", "max_agents": "1", "token_cap": "lots"},
        [str(sally.id), str(tom.id)],
    )

    assert result == SalonResult(
        False,
        "Not created: check the marked fields.",
        None,
        {
            "mode": "Pick a mode.",
            "max_agents": "Agent limit must be from 2 to 20.",
            "token_cap": "Salon token cap must be a whole number.",
        },
    )
    assert all_salons() == []
    assert not salons.add(FIELDS, [str(sally.id)]).ok
    assert all_salons() == []


def test_the_form_limits_are_the_settings_limits(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _, _ = service()

    result = salons.add({**FIELDS, "token_cap": "9999"}, [str(sally.id), str(tom.id)])

    assert result.errors == {"token_cap": "Salon token cap must be from 10,000 to 10,000,000."}


def test_close_a_paused_salon(db: SqliteDatabase, caplog: pytest.LogCaptureFixture) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    salons, _, _ = service()

    with caplog.at_level(logging.INFO, logger="causeurs.services.salons"):
        first = salons.close(salon.id)
        again = salons.close(salon.id)

    assert first == OrderResult(True, "The triangle of meaning closed.")
    assert get_salon(salon.id).state is SalonState.CLOSED
    assert again == OrderResult(False, "The triangle of meaning is already closed.")
    assert [record.getMessage() for record in caplog.records] == [
        "Salon closed: The triangle of meaning"
    ]


def test_archive_and_restore(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.CLOSED.value)
    salons, hub, _ = service()
    states_before = entries_of_kind(salon.id, StreamKind.SALON_STATE)

    assert salons.archive(salon.id) == OrderResult(True, "The triangle of meaning is archived.")
    assert get_salon(salon.id).state is SalonState.ARCHIVED
    assert salons.archive(salon.id) == OrderResult(
        False, "The triangle of meaning is already archived."
    )
    assert salons.restore(salon.id) == OrderResult(
        True, "The triangle of meaning is restored: it is closed again."
    )
    assert get_salon(salon.id).state is SalonState.CLOSED
    assert salons.restore(salon.id) == OrderResult(
        False, "The triangle of meaning is not archived."
    )
    assert entries_of_kind(salon.id, StreamKind.SALON_STATE) == states_before
    assert hub.published == []


def test_only_a_closed_salon_is_archived(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    salons, _, _ = service()

    result = salons.archive(salon.id)

    assert result == OrderResult(
        False, "Only a closed salon can be archived. Close The triangle of meaning first."
    )
    assert get_salon(salon.id).state is SalonState.PAUSED


async def test_a_salon_still_finishing_is_not_archived(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = WaitingClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    await salons.start(salon.id)
    await client.started.wait()
    assert salons.close(salon.id).ok

    result = salons.archive(salon.id)

    assert result == OrderResult(
        False, "The triangle of meaning is still finishing its last calls. Try again in a moment."
    )
    assert get_salon(salon.id).state is SalonState.CLOSED
    client.release.set()
    await salons.wait()
    assert salons.archive(salon.id) == OrderResult(True, "The triangle of meaning is archived.")


def test_an_archived_salon_takes_no_order(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.ARCHIVED.value)
    salons, _, _ = service()
    refusal = OrderResult(False, "The triangle of meaning is archived. Restore it first.")

    assert salons.send(salon.id, SetTopic("x")) == refusal
    assert salons.send(salon.id, Close()) == refusal
    assert salons.close(salon.id) == refusal
    assert get_salon(salon.id).topic == "The triangle of meaning"
    assert get_salon(salon.id).state is SalonState.ARCHIVED
    assert events_from(salon.id, 1) == []


async def test_an_archived_salon_does_not_start(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.ARCHIVED.value)
    salons, _, _ = service()

    result = await salons.start(salon.id)

    assert result == OrderResult(False, "The triangle of meaning is archived. Restore it first.")
    assert await nothing_runs(salons)
    assert get_salon(salon.id).state is SalonState.ARCHIVED


def test_delete_a_paused_salon(db: SqliteDatabase, caplog: pytest.LogCaptureFixture) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, state=SalonState.PAUSED.value)
    salons, _, _ = service()

    with caplog.at_level(logging.INFO, logger="causeurs.services.salons"):
        result = salons.delete(salon.id)

    assert result == OrderResult(True, "The triangle of meaning is deleted.")
    assert find_salon(salon.id) is None
    assert [record.getMessage() for record in caplog.records] == [
        "Salon deleted: The triangle of meaning"
    ]
    assert invitation_counts() == {}


def test_a_deleted_salons_number_is_not_given_again(db: SqliteDatabase) -> None:
    cast = [make_agent("Sally Fisher").id, make_agent("Tom Berg").id]
    hub, clock = RecordingHub(), FakeClock()
    salons = SalonService(hub, clock, FakeModelClient(), ScriptedDirector([[]]))
    first, second = [salons.create_salon("Rivers", Mode.TOWN_HALL, cast).id for _ in range(2)]

    assert salons.delete(second).ok
    third = salons.create_salon("Rivers", Mode.TOWN_HALL, cast).id
    assert salons.delete(first).ok
    assert salons.delete(third).ok

    assert (first, second, third) == (1, 2, 3)
    assert salons.create_salon("Rivers", Mode.TOWN_HALL, cast).id == 4


def test_closed_and_archived_salons_are_deleted(db: SqliteDatabase) -> None:
    closed = make_salon(make_agent(), state=SalonState.CLOSED.value)
    archived = make_salon(make_agent("Tom Berg"), state=SalonState.ARCHIVED.value, topic="Another")
    salons, _, _ = service()

    assert salons.delete(closed.id).ok
    assert salons.delete(archived.id).ok
    assert find_salon(closed.id) is None
    assert find_salon(archived.id) is None


async def test_a_running_salon_is_not_deleted(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = WaitingClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    await salons.start(salon.id)
    await client.started.wait()

    result = salons.delete(salon.id)

    assert result == OrderResult(
        False, "The triangle of meaning is running. Pause or close it first."
    )
    assert find_salon(salon.id) is not None
    salons.send(salon.id, Pause())
    client.release.set()
    await salons.wait()


async def test_a_salon_still_finishing_is_not_deleted(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = WaitingClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    await salons.start(salon.id)
    await client.started.wait()
    salons.send(salon.id, Pause())

    result = salons.delete(salon.id)

    assert result == OrderResult(
        False, "The triangle of meaning is still finishing its last calls. Try again in a moment."
    )
    assert find_salon(salon.id) is not None
    client.release.set()
    await salons.wait()
    assert salons.delete(salon.id) == OrderResult(True, "The triangle of meaning is deleted.")


def test_an_unknown_salon_is_not_found_by_any_move(db: SqliteDatabase) -> None:
    salons, _, _ = service()

    for move in (salons.close, salons.archive, salons.restore, salons.delete):
        with pytest.raises(SalonNotFound):
            move(999)


class SlowErrorClient(FakeModelClient):
    """Raises on its first call at once; its other calls yield many times first."""

    def __init__(self) -> None:
        super().__init__()
        self._first = True

    async def chat(self, request: ChatRequest) -> ChatResult:
        if self._first:
            self._first = False
            raise RuntimeError("boom")
        for _ in range(50):
            await asyncio.sleep(0)
        return await super().chat(request)


class ClosingErrorClient(FakeModelClient):
    """Closes its salon through the service, then raises."""

    def __init__(self) -> None:
        super().__init__()
        self.salons: SalonService | None = None
        self.salon_id = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        if self.salons is not None:
            self.salons.send(self.salon_id, Close())
        raise RuntimeError("boom")


async def test_each_pause_notes_its_reason(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")

    chair_salon = make_salon(sally, state=SalonState.PAUSED.value)
    chair_client = PausingClient()
    chair_service, _, _ = service(client=chair_client, director=ScriptedDirector([[sally.id]]))
    chair_client.salons, chair_client.salon_id = chair_service, chair_salon.id
    await chair_service.start(chair_salon.id)
    await chair_service.wait()

    error_salon = make_salon(sally, state=SalonState.PAUSED.value)
    error_service, _, _ = service(
        client=FakeModelClient([RuntimeError("boom")]),
        director=ScriptedDirector([[sally.id]]),
    )
    await error_service.start(error_salon.id)
    await error_service.wait()

    beats_salon = make_salon(sally, state=SalonState.PAUSED.value)
    beats_service, _, _ = service(director=ScriptedDirector([[sally.id]]))
    await beats_service.start(beats_salon.id, max_beats=1)
    await beats_service.wait()

    restart_salon = make_salon(sally, state=SalonState.PAUSED.value)
    set_state(restart_salon.id, SalonState.RUNNING)
    restart_service, _, _ = service()
    restart_service.pause_running_salons()

    assert [
        dict(entries_of_kind(salon.id, StreamKind.SALON_STATE)[-1].data)
        for salon in (chair_salon, error_salon, beats_salon, restart_salon)
    ] == [
        {"state": "paused", "reason": "chair"},
        {"state": "paused", "reason": "error"},
        {"state": "paused", "reason": "beats_done"},
        {"state": "paused", "reason": "restart"},
    ]


async def test_no_agent_is_left_composing(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    running = make_salon(sally)
    paused = make_salon(tom, state=SalonState.PAUSED.value)
    set_agent_state(running.id, sally.id, AgentState.COMPOSING)
    set_agent_state(paused.id, tom.id, AgentState.COMPOSING)
    salons, _, _ = service()

    salons.pause_running_salons()

    third = make_salon(ida, state=SalonState.PAUSED.value)
    error_service, _, _ = service(
        client=FakeModelClient([RuntimeError("boom")]),
        director=ScriptedDirector([[ida.id]]),
    )
    await error_service.start(third.id)
    await error_service.wait()

    states = [
        next(member for member in cast(salon.id) if member.agent.id == agent.id).state
        for salon, agent in ((running, sally), (paused, tom), (third, ida))
    ]
    assert states == [AgentState.LISTENING, AgentState.LISTENING, AgentState.LISTENING]


async def test_an_error_while_settling_frees_the_running_salon(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    def fail(self: Recorder) -> None:
        raise RuntimeError("full disk")

    monkeypatch.setattr(Recorder, "settle", fail)
    await salons.start(salon.id, max_beats=1)

    with pytest.raises(RuntimeError, match="full disk"):
        await salons.wait()

    monkeypatch.undo()
    assert await nothing_runs(salons)


async def test_no_call_outlives_an_engine_stopped_by_an_error(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, state=SalonState.PAUSED.value)
    client = SlowErrorClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id, tom.id]]))

    await salons.start(salon.id)
    await salons.wait()

    assert get_salon(salon.id).state is SalonState.PAUSED
    assert [message.author for message in Message.select()] == [tom]


async def test_an_error_after_a_close_leaves_the_salon_closed(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = ClosingErrorClient()
    salons, hub, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    client.salons, client.salon_id = salons, salon.id

    await salons.start(salon.id)
    await salons.wait()

    assert get_salon(salon.id).state is SalonState.CLOSED
    assert not [item for item in hub.published if isinstance(item, Toast)]


async def test_an_unknown_salon_is_not_started_or_sent_orders(db: SqliteDatabase) -> None:
    salons, _, _ = service()

    with pytest.raises(SalonNotFound):
        await salons.start(99)
    with pytest.raises(SalonNotFound):
        salons.send(99, Pause())


async def test_an_unknown_salon_is_not_found_while_another_runs(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))
    await salons.start(salon.id)

    try:
        with pytest.raises(SalonNotFound):
            await salons.start(99)
    finally:
        salons.send(salon.id, Pause())
        await salons.wait()
