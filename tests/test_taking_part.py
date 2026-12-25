"""The Chair takes part: reactions, mentions in the text, the cast and the limits, as orders."""

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine.orders import (
    GiveFloor,
    Invite,
    Order,
    OrderResult,
    Post,
    React,
    SetGoal,
    SetLimit,
    SetMode,
    SetTopic,
    Snooze,
    Wake,
    apply_order,
)
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    EventKind,
    Limit,
    Mode,
    SalonState,
    UsageKind,
)
from causeurs.facts.records import START_ENGAGEMENT, MessageView, ReactionFacts
from causeurs.hub import SalonUpdate, StatusUpdate
from causeurs.modes import PRESETS
from causeurs.rules.mentions import find_mentions
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.store.agents import agent_facts, built_in
from causeurs.store.salon import (
    Invitation,
    Message,
    NewMessage,
    NewUsage,
    Salon,
    add_message,
    add_reaction,
    cast,
    events_from,
    get_salon,
    message_facts,
    record_usage,
)


def send(salon: Salon, order: Order) -> tuple[OrderResult, RecordingHub]:
    hub = RecordingHub()
    recorder = Recorder(salon.id, hub, FakeClock())
    return apply_order(recorder, order, PRESETS), hub


@pytest.mark.parametrize("state", [SalonState.RUNNING, SalonState.RUNNING_UNATTENDED])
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


@pytest.mark.parametrize("order", [Post("Anyone?"), Post(""), React(1, "👏")])
def test_nothing_is_said_in_a_paused_salon(db: SqliteDatabase, order: Order) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    add_message(salon.id, NewMessage(agent_facts(sally), "Words.", None, (), 0, T0))

    result, hub = send(salon, order)

    assert result == OrderResult(
        False, "The triangle of meaning is not running. Start or resume it first."
    )
    assert hub.published == []
    assert len(events_from(salon.id, 1)) == 1


@pytest.mark.parametrize(
    "order",
    [
        Post(""),
        React(9, "x"),
        SetTopic("The triangle of meaning"),
        SetMode(Mode.FREE_FLOOR),
        SetGoal(""),
        GiveFloor(99),
        SetLimit(Limit.TOKEN_CAP, 500_000),
        SetLimit(Limit.MAX_AGENTS, 6),
        Invite(0),
        Snooze(99),
        Wake(99),
    ],
)
def test_a_closed_salon_refuses_every_move(db: SqliteDatabase, order: Order) -> None:
    inside = make_agent()
    outside = make_agent("Tom Berg")
    salon = make_salon(inside, state=SalonState.CLOSED.value)
    if isinstance(order, Invite):
        order = Invite(outside.id)

    result, hub = send(salon, order)

    assert result == OrderResult(False, "The triangle of meaning is closed.")
    assert hub.published == []
    assert events_from(salon.id, 1) == []


def test_before_the_start_nothing_is_announced(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    for order in (
        SetTopic("Rivers"),
        SetGoal("A map"),
        SetMode(Mode.MONTAIGNE),
        Invite(tom.id),
        Snooze(sally.id),
        Wake(sally.id),
    ):
        result, hub = send(salon, order)
        assert result.ok
        assert hub.published
    assert events_from(salon.id, 1) == []

    add_message(salon.id, NewMessage(agent_facts(sally), "Welcome.", None, (), 0, T0))
    assert send(salon, SetTopic("Lakes"))[0].ok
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


def test_a_mention_in_the_text_raises_the_hand_when_chair_led(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, mode=Mode.CHAIR_LED.value)

    assert send(salon, Post("What do you say, @Tom?"))[0].ok

    raised = [member.agent.id for member in cast(salon.id) if member.hand_raised_at is not None]
    assert raised == [tom.id]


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
        ("@İda", [("@İda", 2)]),
        ("@ipek?", [("@ipek", 1)]),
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
            "İpek Kaya",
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

    result, hub = send(salon, SetLimit(Limit.TOKEN_CAP, 20_001))
    assert result == OrderResult(True, "The triangle of meaning may now use 20,001 tokens.")
    assert [
        (update.kind, update.payload)
        for update in hub.published
        if isinstance(update, StatusUpdate)
    ] == [("settings", {})]
    assert send(salon, SetLimit(Limit.TOKEN_CAP, 20_001))[0] == OrderResult(
        False, "The triangle of meaning already has that token cap."
    )
    assert send(salon, SetLimit(Limit.TOKEN_CAP, 20_000))[0] == OrderResult(
        False, "The triangle of meaning has already used 20,000 tokens. Set a higher cap."
    )
    result, hub = send(salon, SetLimit(Limit.MAX_AGENTS, 2))
    assert result == OrderResult(True, "The triangle of meaning now takes at most 2 agents awake.")
    assert [
        (update.kind, update.payload)
        for update in hub.published
        if isinstance(update, StatusUpdate)
    ] == [("settings", {})]
    assert send(salon, SetLimit(Limit.MAX_AGENTS, 2))[0] == OrderResult(
        False, "The triangle of meaning already has that agent limit."
    )
    assert send(salon, SetLimit(Limit.MAX_AGENTS, 1))[0] == OrderResult(
        False, "The triangle of meaning has 2 agents awake. Snooze some first."
    )
    assert (get_salon(salon.id).token_cap, get_salon(salon.id).max_agents) == (20_001, 2)
    assert (get_salon(other.id).token_cap, get_salon(other.id).max_agents) == (500_000, 6)
    assert events_from(salon.id, 1) == []


def test_the_limits_as_typed(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    salons = SalonService(RecordingHub(), FakeClock(), FakeModelClient(), ScriptedDirector([]))

    assert salons.set_limit(salon.id, Limit.TOKEN_CAP, " 600000 ") == OrderResult(
        True, "The triangle of meaning may now use 600,000 tokens."
    )
    assert salons.set_limit(salon.id, Limit.MAX_AGENTS, "8") == OrderResult(
        True, "The triangle of meaning now takes at most 8 agents awake."
    )
    assert (get_salon(salon.id).token_cap, get_salon(salon.id).max_agents) == (600_000, 8)
    assert salons.set_limit(salon.id, Limit.TOKEN_CAP, "lots") == OrderResult(
        False, "Salon token cap must be a whole number."
    )
    assert salons.set_limit(salon.id, Limit.TOKEN_CAP, "9999") == OrderResult(
        False, "Salon token cap must be from 10,000 to 10,000,000."
    )
    assert salons.set_limit(salon.id, Limit.MAX_AGENTS, "21") == OrderResult(
        False, "Agent limit must be from 2 to 20."
    )
    with pytest.raises(SalonNotFound):
        salons.set_limit(99, Limit.TOKEN_CAP, "lots")
    with pytest.raises(SalonNotFound):
        salons.set_limit(99, Limit.MAX_AGENTS, "lots")


def test_the_chair_invites(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally)
    second = make_salon(sally)
    add_message(
        first.id,
        NewMessage(agent_facts(sally), "Words point at thoughts.", None, (), 0, T0),
    )

    result, hub = send(first, Invite(tom.id))

    assert result == OrderResult(True, "Tom Berg is invited.")
    assert next(member for member in cast(first.id) if member.agent.id == tom.id).heard_seq == 1
    assert [
        (event.data["change"], event.data["value"])
        for event in events_from(first.id, 1)
        if event.kind is EventKind.SALON_CHANGE
    ] == [("invited", "Tom Berg (semiotician)")]
    assert [
        (update.kind, update.payload)
        for update in hub.published
        if isinstance(update, StatusUpdate)
    ] == [("cast", {"agent_id": tom.id, "agent_name": "Tom Berg", "change": "invited"})]
    assert [member.agent.id for member in cast(second.id)] == [sally.id]


def test_invitations_refused(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, max_agents=2)

    assert send(salon, Invite(999))[0] == OrderResult(False, "That agent no longer exists.")
    assert send(salon, Invite(built_in(AgentKind.RAPPORTEUR).id))[0] == OrderResult(
        False, "That agent no longer exists."
    )
    assert send(salon, Invite(tom.id))[0] == OrderResult(
        False, "Tom Berg is already in The triangle of meaning."
    )
    assert send(salon, Invite(ida.id))[0] == OrderResult(
        False,
        "The triangle of meaning takes at most 2 agents awake. "
        "Raise the agent limit, or snooze one.",
    )
    assert [
        event for event in events_from(salon.id, 1) if event.kind is EventKind.SALON_CHANGE
    ] == []

    assert send(salon, Snooze(tom.id))[0].ok
    assert send(salon, Invite(ida.id))[0] == OrderResult(True, "Ida Holm is invited.")
    assert send(salon, Wake(tom.id))[0] == OrderResult(
        False,
        "The triangle of meaning takes at most 2 agents awake. "
        "Raise the agent limit, or snooze one.",
    )
    assert next(member for member in cast(salon.id) if member.agent.id == tom.id).snoozed


def test_the_chair_snoozes_and_wakes(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    first = make_salon(sally, tom, ida)
    second = make_salon(sally, tom, ida)
    for salon in (first, second):
        add_message(
            salon.id,
            NewMessage(agent_facts(sally), "Words point at thoughts.", None, (), 0, T0),
        )
        Invitation.update(hand_raised_at=T0).where(
            (Invitation.salon == salon.id) & (Invitation.agent == tom.id)
        ).execute()
        send(salon, GiveFloor(tom.id))

    result, hub = send(first, Snooze(tom.id))

    assert result == OrderResult(True, "Tom Berg is snoozed.")
    first_cast = {member.agent.id: member for member in cast(first.id)}
    assert first_cast[tom.id].snoozed
    assert first_cast[tom.id].hand_raised_at is None
    assert get_salon(first.id).floor_agent_id is None
    assert [update.kind for update in hub.published if isinstance(update, StatusUpdate)] == [
        "hand",
        "floor",
        "cast",
    ]
    other_cast = {member.agent.id: member for member in cast(second.id)}
    assert not other_cast[tom.id].snoozed
    assert other_cast[tom.id].hand_raised_at is not None
    assert get_salon(second.id).floor_agent_id == tom.id

    assert send(first, Snooze(tom.id))[0] == OrderResult(False, "Tom Berg is already snoozed.")
    assert send(first, Snooze(99))[0] == OrderResult(False, "That agent is not in this salon.")
    assert send(first, Snooze(ida.id))[0] == OrderResult(
        True,
        "Ida Holm is snoozed. The triangle of meaning now has fewer than 2 agents awake.",
        warning=True,
    )
    result, hub = send(first, Wake(tom.id))
    assert result == OrderResult(True, "Tom Berg is awake again.")
    assert [
        (update.kind, update.payload)
        for update in hub.published
        if isinstance(update, StatusUpdate)
    ] == [("cast", {"agent_id": tom.id, "agent_name": "Tom Berg", "change": "woken"})]
    after_wake = {member.agent.id: member for member in cast(first.id)}
    assert after_wake[tom.id].heard_seq == 1
    assert after_wake[ida.id].snoozed
    heard = {member.agent.id: member.heard_seq for member in cast(second.id)}
    assert heard[tom.id] == 0
    assert send(first, Wake(tom.id))[0] == OrderResult(False, "Tom Berg is not snoozed.")
    assert send(first, Wake(99))[0] == OrderResult(False, "That agent is not in this salon.")
    assert [
        (event.data["change"], event.data["value"])
        for event in events_from(first.id, 1)
        if event.kind is EventKind.SALON_CHANGE
    ] == [("snoozed", "Tom Berg"), ("snoozed", "Ida Holm"), ("woken", "Tom Berg")]


def test_a_dozing_agent_wakes_refreshed(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    Invitation.update(
        snoozed=True, state=AgentState.DOZING.value, engagement=0.5, low_streak=3
    ).where((Invitation.salon == salon.id) & (Invitation.agent == sally.id)).execute()

    assert send(salon, Wake(sally.id))[0].ok

    member = cast(salon.id)[0]
    assert member.state is AgentState.LISTENING
    assert (member.engagement, member.low_streak) == (START_ENGAGEMENT, 0)


def test_a_spent_agent_wakes_still_spent(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    record_usage(salon.id, NewUsage(sally.id, UsageKind.SPEAKING, sally.token_cap, 0, 0, T0))
    Invitation.update(snoozed=True, state=AgentState.SPENT.value).where(
        (Invitation.salon == salon.id) & (Invitation.agent == sally.id)
    ).execute()

    assert send(salon, Wake(sally.id))[0].ok

    assert cast(salon.id)[0].state is AgentState.SPENT


def test_snoozing_another_keeps_the_floor(db: SqliteDatabase) -> None:
    tom, ida = make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(tom, ida)
    send(salon, GiveFloor(tom.id))

    assert send(salon, Snooze(ida.id))[0].ok

    assert get_salon(salon.id).floor_agent_id == tom.id


def test_whom_the_chair_may_invite(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally)
    make_salon(tom, ida)
    salons = SalonService(RecordingHub(), FakeClock(), FakeModelClient(), ScriptedDirector([]))

    assert [agent.name for agent in salons.invitable(salon.id)] == ["Ida Holm", "tom Berg"]
    with pytest.raises(SalonNotFound):
        salons.invitable(99)
