"""The Chair takes part: reactions, mentions in the text, the cast and the limits, as orders."""

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine.orders import (
    GiveFloor,
    Order,
    OrderResult,
    Post,
    React,
    SetGoal,
    SetMaxAgents,
    SetMode,
    SetTokenCap,
    SetTopic,
    apply_order,
)
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import EventKind, Mode, SalonState, UsageKind
from causeurs.facts.records import MessageView, ReactionFacts
from causeurs.hub import SalonUpdate, StatusUpdate
from causeurs.modes import PRESETS
from causeurs.rules.mentions import find_mentions
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.store.agents import agent_facts
from causeurs.store.salon import (
    Invitation,
    Message,
    NewMessage,
    NewUsage,
    Salon,
    add_message,
    add_reaction,
    events_from,
    get_salon,
    message_facts,
    record_usage,
)


def send(salon: Salon, order: Order) -> tuple[OrderResult, RecordingHub]:
    hub = RecordingHub()
    recorder = Recorder(salon.id, hub, FakeClock())
    return apply_order(recorder, order, PRESETS), hub


@pytest.mark.parametrize("state", [SalonState.RUNNING, SalonState.PAUSED])
def test_the_chair_reacts(db: SqliteDatabase, state: SalonState) -> None:
    sally = make_agent("Sally Fisher")
    first = make_salon(sally, state=state.value)
    second = make_salon(sally, state=state.value)
    for salon in (first, second):
        add_message(
            salon.id,
            NewMessage(agent_facts(sally), "Words point at thoughts.", None, (), 0, T0),
        )
    add_reaction(first.id, 1, agent_facts(sally), "👏", T0)
    salons = SalonService(RecordingHub(), FakeClock(), FakeModelClient(), ScriptedDirector([]))

    result, hub = send(first, React(1, " 👏 "))

    assert result == OrderResult(True, "Your reaction is added.")
    assert [update.kind for update in hub.published if isinstance(update, SalonUpdate)] == [
        "reaction"
    ]
    first_view = salons.view(first.id).conversation[0]
    second_view = salons.view(second.id).conversation[0]
    assert isinstance(first_view, MessageView)
    assert isinstance(second_view, MessageView)
    assert first_view.reactions == (ReactionFacts("👏", ("Sally Fisher", "The Chair")),)
    assert second_view.reactions == ()

    assert send(first, React(1, "👏"))[0] == OrderResult(False, "You already gave that message 👏.")
    assert send(first, React(1, "🔥"))[0] == OrderResult(True, "Your reaction is added.")
    assert send(first, React(1, "yes"))[0] == OrderResult(False, "Pick an emoji.")
    assert send(first, React(9, "yes"))[0] == OrderResult(
        False, "That message is not in this salon."
    )


@pytest.mark.parametrize(
    "order",
    [
        Post(""),
        React(9, "x"),
        SetTopic("The triangle of meaning"),
        SetMode(Mode.FREE_FLOOR),
        SetGoal(""),
        GiveFloor(99),
        SetTokenCap(500_000),
        SetMaxAgents(6),
    ],
)
def test_a_closed_salon_refuses_every_move(db: SqliteDatabase, order: Order) -> None:
    salon = make_salon(make_agent(), state=SalonState.CLOSED.value)

    result, hub = send(salon, order)

    assert result == OrderResult(False, "The triangle of meaning is closed.")
    assert hub.published == []
    assert events_from(salon.id, 1) == []


def test_before_the_start_nothing_is_announced(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    for order in (SetTopic("Rivers"), SetGoal("A map"), SetMode(Mode.MONTAIGNE)):
        result, hub = send(salon, order)
        assert result.ok
        assert hub.published
    assert events_from(salon.id, 1) == []

    send(salon, Post("Welcome."))
    send(salon, SetTopic("Lakes"))
    assert [
        dict(event.data)
        for event in events_from(salon.id, 1)
        if event.kind is EventKind.SALON_CHANGE
    ] == [{"change": "topic", "value": "Lakes"}]

    later = make_salon(make_agent(), state=SalonState.PAUSED.value, beat=1)
    send(later, SetTopic("Seas"))
    assert [dict(event.data) for event in events_from(later.id, 1)] == [
        {"change": "topic", "value": "Seas"}
    ]


def test_the_topic_is_cleared(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = send(salon, SetTopic("  "))

    assert result == OrderResult(True, "The topic is cleared.")
    assert [dict(event.data) for event in events_from(salon.id, 1)] == [
        {"change": "topic", "value": ""}
    ]


def test_mentions_are_read_from_the_text(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    Invitation.update(snoozed=True).where(Invitation.agent == ida.id).execute()

    result, _ = send(salon, Post("@tom berg, and @Ida: what does @Sally, think?"))

    assert result == OrderResult(True, "Your message is posted.")
    message = Message.get(Message.salon == salon.id)
    assert message_facts(message).mention_ids == (sally.id, tom.id)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@Eva, you?", [("@Eva", 2)]),
        ("ask @EVA LINDQVIST now", [("@EVA LINDQVIST", 1)]),
        ("@Evangeline", []),
        ("mail me@Tom.example", []),
        ("@Tom's and @tom.", [("@Tom", 1), ("@tom", 1)]),
        ("@Åse!", [("@Åse", 1)]),
        ("@JAN GROß?", [("@JAN GROß", 1)]),
        ("@Ida", [("@Ida", 2)]),
        ("@Nobody", []),
        ("Eva", []),
    ],
)
def test_find_mentions(db: SqliteDatabase, text: str, expected: list[tuple[str, int]]) -> None:
    agents = [
        agent_facts(make_agent(name))
        for name in (
            "Eva Lindqvist",
            "Eva Holm",
            "Tom Berg",
            "Åse Dahl",
            "Jan Groß",
            "Ida",
            "Ida Holm",
        )
    ]

    spans = find_mentions(text, agents)

    assert [(text[span.start : span.end], len(span.agent_ids)) for span in spans] == expected
    assert find_mentions("@Eva", []) == []


def test_the_limits_change(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    Invitation.update(snoozed=True).where(Invitation.agent == ida.id).execute()
    record_usage(salon.id, NewUsage(sally.id, UsageKind.SPEAKING, 20_000, 0, 0, T0))
    other = make_salon(sally)
    record_usage(other.id, NewUsage(sally.id, UsageKind.SPEAKING, 90_000, 0, 0, T0))

    result, hub = send(salon, SetTokenCap(20_001))
    assert result == OrderResult(True, "The triangle of meaning may now use 20,001 tokens.")
    assert [
        (update.kind, update.payload)
        for update in hub.published
        if isinstance(update, StatusUpdate)
    ] == [("settings", {})]
    assert send(salon, SetTokenCap(20_001))[0] == OrderResult(
        False, "The triangle of meaning already has that token cap."
    )
    assert send(salon, SetTokenCap(20_000))[0] == OrderResult(
        False, "The triangle of meaning has already used 20,000 tokens. Set a higher cap."
    )
    assert send(salon, SetMaxAgents(2))[0] == OrderResult(
        True, "The triangle of meaning now takes at most 2 agents awake."
    )
    assert send(salon, SetMaxAgents(2))[0] == OrderResult(
        False, "The triangle of meaning already has that agent limit."
    )
    assert send(salon, SetMaxAgents(1))[0] == OrderResult(
        False, "The triangle of meaning has 2 agents awake. Snooze some first."
    )
    assert (get_salon(salon.id).token_cap, get_salon(salon.id).max_agents) == (20_001, 2)
    assert (get_salon(other.id).token_cap, get_salon(other.id).max_agents) == (500_000, 6)
    assert events_from(salon.id, 1) == []


def test_the_limits_as_typed(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    salons = SalonService(RecordingHub(), FakeClock(), FakeModelClient(), ScriptedDirector([]))

    assert salons.set_token_cap(salon.id, " 600000 ") == OrderResult(
        True, "The triangle of meaning may now use 600,000 tokens."
    )
    assert salons.set_max_agents(salon.id, "8") == OrderResult(
        True, "The triangle of meaning now takes at most 8 agents awake."
    )
    assert (get_salon(salon.id).token_cap, get_salon(salon.id).max_agents) == (600_000, 8)
    assert salons.set_token_cap(salon.id, "lots") == OrderResult(
        False, "Salon token cap must be a whole number."
    )
    assert salons.set_token_cap(salon.id, "9999") == OrderResult(
        False, "Salon token cap must be from 10,000 to 10,000,000."
    )
    assert salons.set_max_agents(salon.id, "21") == OrderResult(
        False, "Agent limit must be from 2 to 20."
    )
    with pytest.raises(SalonNotFound):
        salons.set_token_cap(99, "lots")
    with pytest.raises(SalonNotFound):
        salons.set_max_agents(99, "lots")
