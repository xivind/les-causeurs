"""The store: the tables and the functions that read and write them."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from factories import T0, make_agent, make_member, make_salon
from peewee import IntegrityError, SqliteDatabase

from causeurs.catalog.records import SalonSettings
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    AuthorKind,
    EventKind,
    Limit,
    Mode,
    Phase,
    Problem,
    ReasoningEffort,
    SalonChange,
    SalonState,
    Stance,
    StreamKind,
    Thread,
    Tone,
    UsageKind,
)
from causeurs.facts.records import (
    START_ENGAGEMENT,
    EpisodeFacts,
    MentionFacts,
    MessageFacts,
    ReportFacts,
    SalonStateFacts,
    Stretch,
)
from causeurs.store import open_database
from causeurs.store.agents import (
    Agent,
    agent_facts,
    agents_by_id,
    built_in,
    get_agent,
    set_model,
)
from causeurs.store.db import database
from causeurs.store.evolution import AgentChange, changes_after
from causeurs.store.salon import (
    Invitation,
    Mention,
    Message,
    NewMessage,
    NewUsage,
    Salon,
    TokenUsage,
    add_message,
    add_reaction,
    add_report,
    add_salon_change,
    add_state,
    agent_tokens,
    agent_tokens_by_kind,
    all_salons,
    cast,
    create_salon,
    delete_salon,
    events_from,
    find_message,
    find_salon,
    floor_facts,
    get_salon,
    invite,
    last_activity,
    last_seq,
    last_state,
    measured_authors,
    messages,
    messages_after,
    record_usage,
    remark_seqs,
    reports,
    salon_ids_in_states,
    salon_tokens,
    set_agent_state,
    set_engagement,
    set_floor,
    set_goal,
    set_hand,
    set_heard,
    set_last_picked,
    set_limit,
    set_mode,
    set_state,
    set_stretch,
    set_summary,
    set_topic,
    set_turn,
    start_beat,
    states,
)
from causeurs.store.settings import delete_override, delete_overrides, overrides, set_override
from causeurs.store.streams import add_entry, entries, entries_of_kind


def test_open_database_creates_the_file_in_wal_mode(tmp_path: Path) -> None:
    open_database(tmp_path / "data", T0)
    try:
        assert (tmp_path / "data" / "causeurs.db").exists()
        assert database.pragma("journal_mode") == "wal"
        assert database.pragma("foreign_keys") == 1
    finally:
        database.close()


def test_datetimes_round_trip_as_aware_utc(db: SqliteDatabase) -> None:
    oslo = timezone(timedelta(hours=1))
    agent = make_agent(created_at=datetime(2026, 12, 5, 1, 37, 19, tzinfo=oslo))

    stored = Agent.get_by_id(agent.id)

    assert stored.created_at == datetime(2026, 12, 5, 0, 37, 19, tzinfo=UTC)
    assert stored.created_at.tzinfo is not None


def test_naive_datetimes_are_refused(db: SqliteDatabase) -> None:
    with pytest.raises(ValueError, match="naive datetime"):
        make_agent(created_at=datetime(2026, 12, 5))  # noqa: DTZ001  # the point of the test


def test_new_records_get_the_planned_defaults(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(agent)
    invitation = Invitation.get(Invitation.salon == salon, Invitation.agent == agent)

    assert (agent.politeness, agent.intensity, agent.verbosity) == (5, 5, 5)
    assert (agent.curiosity, agent.contrarianism) == (5, 5)
    assert agent.temperature == 0.8
    assert agent.max_tokens == 300
    assert agent.reasoning_effort == "model_default"
    assert agent.token_cap == 100_000
    fresh = Salon.create(created_at=T0)
    assert fresh.mode == Mode.FREE_FLOOR
    assert fresh.state == SalonState.PAUSED
    assert fresh.token_cap == 500_000
    assert fresh.max_agents == 6
    assert fresh.beat == 0
    assert invitation.state == AgentState.LISTENING
    assert invitation.snoozed is False
    assert invitation.hand_raised_at is None
    assert invitation.last_picked_beat == 0


def test_overrides_round_trip(db: SqliteDatabase) -> None:
    set_override("salon.max_agents", 4, T0)
    set_override("agent.temperature", 1.2, T0)
    set_override("agent.reasoning_effort", "low", T0)

    assert overrides() == {
        "salon.max_agents": 4,
        "agent.temperature": 1.2,
        "agent.reasoning_effort": "low",
    }

    set_override("salon.max_agents", 5, T0)
    assert overrides()["salon.max_agents"] == 5
    assert delete_override("salon.max_agents") is True
    assert delete_override("salon.max_agents") is False
    assert overrides() == {"agent.temperature": 1.2, "agent.reasoning_effort": "low"}


def test_delete_overrides(db: SqliteDatabase) -> None:
    set_override("salon.max_agents", 4, T0)
    set_override("agent.temperature", 1.2, T0)

    assert delete_overrides(["salon.max_agents", "salon.token_cap"]) == 1
    assert overrides() == {"agent.temperature": 1.2}
    assert delete_overrides(["salon.max_agents", "salon.token_cap"]) == 0


def test_last_seq(db: SqliteDatabase) -> None:
    sally = agent_facts(make_agent())
    salon = make_salon()

    assert last_seq(salon.id) == 0
    add_message(salon.id, NewMessage(sally, "One", None, (), 1, T0))
    add_message(salon.id, NewMessage(sally, "Two", None, (), 2, T0))

    assert last_seq(salon.id) == 2


def test_message_seq_is_unique_per_salon(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(agent)
    Message.create(salon=salon, seq=1, author=agent, text="a", beat=1, created_at=T0)

    with pytest.raises(IntegrityError):
        Message.create(salon=salon, seq=1, author=agent, text="b", beat=1, created_at=T0)


def a_salon(mode: Mode = Mode.FREE_FLOOR, state: SalonState = SalonState.RUNNING) -> int:
    salon = create_salon("The triangle of meaning", mode, state, SalonSettings(), T0)
    return salon.id


def test_an_agent_is_read_with_its_defaults(db: SqliteDatabase) -> None:
    facts = make_member("Sally Fisher", model="test-model", role="semiotician")

    assert facts.name == "Sally Fisher"
    assert facts.kind is AgentKind.MEMBER
    assert facts.reasoning_effort is ReasoningEffort.MODEL_DEFAULT
    assert facts.profile.role == "semiotician"
    assert facts.token_cap == 100_000
    assert get_agent(facts.id) == facts


def test_agents_by_id_leaves_out_the_unknown(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    make_member("Tom Berg", model="m")
    rapporteur = built_in(AgentKind.RAPPORTEUR)

    assert agents_by_id([sally.id, 999]) == {sally.id: sally}
    assert agents_by_id([rapporteur.id]) == {rapporteur.id: rapporteur}
    assert agents_by_id([]) == {}


def test_the_built_in_agents(db: SqliteDatabase) -> None:
    rapporteur = built_in(AgentKind.RAPPORTEUR)
    assert rapporteur.name == "The Rapporteur"
    assert built_in(AgentKind.CHAIR).name == "The auto Chair"
    with pytest.raises(ValueError, match="a member is not a built-in agent"):
        built_in(AgentKind.MEMBER)

    updated = set_model(rapporteur.id, "gpt-oss-120b")

    assert updated.model == "gpt-oss-120b"
    assert built_in(AgentKind.RAPPORTEUR).model == "gpt-oss-120b"


def test_add_message_stores_the_mentions_and_one_event(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    invite(salon_id, tom.id)

    message, event = add_message(
        salon_id,
        NewMessage(
            author=sally, text="Hello.", quote_seq=None, mention_ids=(tom.id,), beat=1, now=T0
        ),
    )

    assert message == MessageFacts(
        seq=1,
        author_kind=AuthorKind.AGENT,
        author_id=sally.id,
        author_name="Sally Fisher",
        text="Hello.",
        quote_seq=None,
        beat=1,
        mention_ids=(tom.id,),
    )
    assert event == events_from(salon_id, 1)[-1]
    assert dict(event.data) == {
        "seq": 1,
        "author_kind": "agent",
        "author_id": sally.id,
        "author_name": "Sally Fisher",
        "text": "Hello.",
        "quote_seq": None,
        "quote_author": None,
        "quote_text": None,
        "mention_ids": [tom.id],
        "beat": 1,
    }
    assert Mention.select().count() == 1

    chair, chair_event = add_message(
        salon_id,
        NewMessage(
            author=None, text="The Chair speaks.", quote_seq=None, mention_ids=(), beat=1, now=T0
        ),
    )

    assert (chair.author_kind, chair.author_id, chair.author_name) == (
        AuthorKind.CHAIR,
        None,
        "The Chair",
    )
    assert dict(chair_event.data)["author_id"] is None
    assert dict(chair_event.data)["author_name"] == "The Chair"


def test_a_quote_carries_the_quoted_author_and_text(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    first, _ = add_message(salon_id, NewMessage(sally, "Words are labels.", None, (), 1, T0))

    _, event = add_message(salon_id, NewMessage(sally, "Not quite.", first.seq, (), 2, T0))

    assert (dict(event.data)["quote_author"], dict(event.data)["quote_text"]) == (
        "Sally Fisher",
        "Words are labels.",
    )


def test_message_and_event_seqs_count_separately(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    invite(salon_id, tom.id)

    first, first_event = add_message(salon_id, NewMessage(sally, "One", None, (), 1, T0))
    reaction = add_reaction(salon_id, first.seq, tom, "👍", T0)
    second, second_event = add_message(salon_id, NewMessage(sally, "Two", None, (), 2, T0))

    assert reaction is not None
    assert (first.seq, second.seq) == (1, 2)
    assert (first_event.seq, reaction.seq, second_event.seq) == (1, 2, 3)


def test_a_reaction_is_stored_once(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    invite(salon_id, tom.id)
    first, _ = add_message(salon_id, NewMessage(sally, "A claim.", None, (), 1, T0))

    event = add_reaction(salon_id, first.seq, tom, "👍", T0)

    assert event is not None
    assert dict(event.data) == {
        "message_seq": 1,
        "message_author": "Sally Fisher",
        "message_text": "A claim.",
        "author_id": tom.id,
        "author_name": "Tom Berg",
        "emoji": "👍",
    }
    assert add_reaction(salon_id, first.seq, tom, "👍", T0) is None


def test_events_from_returns_the_stretch_in_order(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    first, _ = add_message(salon_id, NewMessage(sally, "One", None, (), 1, T0))
    add_reaction(salon_id, first.seq, sally, "👍", T0)
    add_salon_change(salon_id, SalonChange.MODE, Mode.TOWN_HALL.value, T0)

    assert [event.seq for event in events_from(salon_id, 1)] == [1, 2, 3]
    assert [event.seq for event in events_from(salon_id, 2)] == [2, 3]
    assert [event.kind for event in events_from(salon_id, 1)] == [
        EventKind.MESSAGE,
        EventKind.REACTION,
        EventKind.SALON_CHANGE,
    ]


def test_usage_adds_up_per_agent_and_per_salon(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()

    record_usage(
        salon_id,
        NewUsage(sally.id, UsageKind.SPEAKING, 100, 40, 20, T0),
    )
    record_usage(
        salon_id,
        NewUsage(tom.id, UsageKind.SPEAKING, 50, 0, 5, T0),
    )

    assert agent_tokens(salon_id, sally.id) == 120
    assert agent_tokens(salon_id, tom.id) == 55
    assert salon_tokens(salon_id) == 175
    assert TokenUsage.get(TokenUsage.agent == sally.id).cached_tokens == 40


def test_stream_entries_filter_by_agent(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()

    add_entry(salon_id, sally.id, StreamKind.STATE, {"state": "composing"}, T0)
    add_entry(salon_id, tom.id, StreamKind.HAND, {"raised": True}, T0)

    assert [entry.kind for entry in entries(salon_id)] == [StreamKind.STATE, StreamKind.HAND]
    assert [entry.kind for entry in entries(salon_id, sally.id)] == [StreamKind.STATE]
    assert entries(salon_id)[0].data == {"state": "composing"}


def test_entries_of_kind(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()

    add_entry(salon_id, sally.id, StreamKind.INTERJECTED, {"beat": 1}, T0)
    add_entry(salon_id, tom.id, StreamKind.BURST_OUT, {"message_seq": 3, "beat": 1}, T0)
    add_entry(salon_id, sally.id, StreamKind.INTERJECTED, {"beat": 2}, T0)

    found = entries_of_kind(salon_id, StreamKind.INTERJECTED)

    assert [(entry.agent_id, dict(entry.data)) for entry in found] == [
        (sally.id, {"beat": 1}),
        (sally.id, {"beat": 2}),
    ]


def test_set_hand_and_agent_state_report_a_change(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)

    assert set_hand(salon_id, sally.id, T0) is True
    assert set_hand(salon_id, sally.id, T0 + timedelta(seconds=1)) is False
    assert cast(salon_id)[0].hand_raised_at == T0
    assert set_hand(salon_id, sally.id, None) is True
    assert set_hand(salon_id, sally.id, None) is False
    assert set_agent_state(salon_id, sally.id, AgentState.COMPOSING) is True
    assert set_agent_state(salon_id, sally.id, AgentState.COMPOSING) is False
    assert cast(salon_id)[0].state is AgentState.COMPOSING


def test_create_salon_takes_the_stretch_snapshot(db: SqliteDatabase) -> None:
    salon = create_salon("The triangle", Mode.TOWN_HALL, SalonState.RUNNING, SalonSettings(), T0)

    assert salon.stretch == Stretch(
        start_seq=1, topic="The triangle", mode=Mode.TOWN_HALL, chair_present=True
    )
    unattended = create_salon(
        "Other", Mode.FREE_FLOOR, SalonState.RUNNING_UNATTENDED, SalonSettings(token_cap=1000), T0
    )
    assert unattended.stretch.chair_present is False
    assert unattended.token_cap == 1000


def test_salon_reads_and_writes_round_trip(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()

    set_state(salon_id, SalonState.PAUSED)
    set_topic(salon_id, "A new topic")
    set_mode(salon_id, Mode.CHAIR_LED)
    set_floor(salon_id, sally.id)
    set_stretch(salon_id, Stretch(3, "A new topic", Mode.CHAIR_LED, False))

    salon = get_salon(salon_id)
    assert (salon.state, salon.topic, salon.mode, salon.floor_agent_id) == (
        SalonState.PAUSED,
        "A new topic",
        Mode.CHAIR_LED,
        sally.id,
    )
    assert salon.stretch == Stretch(3, "A new topic", Mode.CHAIR_LED, False)
    assert salon_ids_in_states([SalonState.PAUSED]) == [salon_id]
    assert salon_ids_in_states([SalonState.RUNNING]) == []


def test_a_stretch_keeps_its_summary(db: SqliteDatabase) -> None:
    salon_id = a_salon()

    fresh = get_salon(salon_id)
    assert (fresh.stretch.summary, fresh.stretch.summary_seq) == ("", 0)

    set_stretch(
        salon_id, Stretch(3, "A new topic", Mode.CHAIR_LED, False, summary="So far", summary_seq=12)
    )

    stored = get_salon(salon_id).stretch
    assert (stored.summary, stored.summary_seq) == ("So far", 12)


def test_a_summary_is_stored_alone(db: SqliteDatabase) -> None:
    salon_id = a_salon()
    set_stretch(
        salon_id, Stretch(3, "A new topic", Mode.CHAIR_LED, False, "A goal", (1, 2), "Old", 4)
    )

    set_summary(salon_id, "New text", 12)

    assert get_salon(salon_id).stretch == Stretch(
        3, "A new topic", Mode.CHAIR_LED, False, "A goal", (1, 2), "New text", 12
    )


def test_the_lengths_are_stored_per_salon(db: SqliteDatabase) -> None:
    first = a_salon()
    second = a_salon()

    set_limit(first, Limit.CONVERSATION_LENGTH, 4000)
    assert (get_salon(first).conversation_max_tokens, get_salon(first).summary_max_tokens) == (
        4000,
        600,
    )
    assert (get_salon(second).conversation_max_tokens, get_salon(second).summary_max_tokens) == (
        3000,
        600,
    )

    set_limit(second, Limit.SUMMARY_LENGTH, 900)
    assert (get_salon(first).conversation_max_tokens, get_salon(first).summary_max_tokens) == (
        4000,
        600,
    )
    assert (get_salon(second).conversation_max_tokens, get_salon(second).summary_max_tokens) == (
        3000,
        900,
    )


def test_start_beat_and_last_picked(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)

    assert start_beat(salon_id) == 1
    set_last_picked(salon_id, sally.id, 1)

    assert start_beat(salon_id) == 2
    assert get_salon(salon_id).beat == 2
    assert cast(salon_id)[0].last_picked_beat == 1


def test_cast_includes_snoozed_agents_by_agent_id(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, tom.id)
    invite(salon_id, sally.id)
    Invitation.update(snoozed=True).where(Invitation.agent == tom.id).execute()

    members = cast(salon_id)

    assert [member.agent.id for member in members] == [sally.id, tom.id]
    assert [member.snoozed for member in members] == [False, True]


def test_find_and_list_messages(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    add_message(salon_id, NewMessage(sally, "One", None, (), 1, T0))
    add_message(salon_id, NewMessage(sally, "Two", None, (), 1, T0))

    assert find_message(salon_id, 2) == messages(salon_id)[1]
    assert [message.text for message in messages(salon_id)] == ["One", "Two"]
    assert find_message(salon_id, 9) is None


def test_add_salon_change_stores_its_event(db: SqliteDatabase) -> None:
    salon_id = a_salon()

    event = add_salon_change(salon_id, SalonChange.TOPIC, "A new topic", T0)

    assert event.kind is EventKind.SALON_CHANGE
    assert dict(event.data) == {"change": "topic", "value": "A new topic"}
    assert events_from(salon_id, 1) == [event]


def test_motivation_and_assumptions_are_stored(db: SqliteDatabase) -> None:
    facts = make_member(
        "Sally Fisher",
        model="m",
        motivation="To be understood",
        assumptions="Words are labels",
    )

    assert (facts.profile.motivation, facts.profile.assumptions) == (
        "To be understood",
        "Words are labels",
    )
    assert get_agent(facts.id) == facts


def test_the_goal_and_the_stretch_goal_are_stored(db: SqliteDatabase) -> None:
    salon = create_salon("The triangle", Mode.FREE_FLOOR, SalonState.RUNNING, SalonSettings(), T0)
    assert salon.goal == ""

    set_goal(salon.id, "Agree on what a sign means")
    set_stretch(salon.id, Stretch(1, "The triangle", Mode.FREE_FLOOR, True, "Settle the sign"))

    fresh = get_salon(salon.id)
    assert fresh.goal == "Agree on what a sign means"
    assert fresh.stretch.goal == "Settle the sign"


def test_engagement_and_heard_are_stored_per_invitation(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)

    fresh = cast(salon_id)[0]
    assert (fresh.engagement, fresh.low_streak, fresh.heard_seq) == (START_ENGAGEMENT, 0, 0)

    set_engagement(salon_id, sally.id, 3.5, 2)
    set_heard(salon_id, sally.id, 4)

    member = cast(salon_id)[0]
    assert (member.engagement, member.low_streak, member.heard_seq) == (3.5, 2, 4)


def test_an_agent_invited_later_has_heard_the_past(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    add_message(salon_id, NewMessage(sally, "One", None, (), 1, T0))
    add_message(salon_id, NewMessage(sally, "Two", None, (), 2, T0))

    invite(salon_id, tom.id)

    heard = {
        row.agent.id: row.heard_seq
        for row in Invitation.select().where(Invitation.salon == salon_id)
    }
    assert heard == {sally.id: 0, tom.id: 2}


def test_messages_after_carry_their_mentions(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    ana = make_member("Ana Ruiz", model="m")
    salon_id = a_salon()
    add_message(salon_id, NewMessage(sally, "One", None, (tom.id, ana.id), 1, T0))
    add_message(salon_id, NewMessage(sally, "Two", None, (ana.id,), 2, T0))

    assert [message.mention_ids for message in messages_after(salon_id, 0)] == [
        (tom.id, ana.id),
        (ana.id,),
    ]
    assert [message.seq for message in messages_after(salon_id, 1)] == [2]


def test_a_report_is_stored_once(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    report = ReportFacts(
        message_seq=1,
        agent_id=sally.id,
        relevance=7,
        challenged=True,
        stance=Stance.DISAGREE,
        thread=Thread.FORKS,
        moved=True,
        tone=Tone.SHARP,
    )

    assert add_report(salon_id, report, T0) is True
    assert add_report(salon_id, report, T0) is False
    assert reports(salon_id, [1]) == [report]


def test_reports_come_by_message_then_agent(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()

    def report(message_seq: int, agent_id: int) -> ReportFacts:
        return ReportFacts(
            message_seq=message_seq,
            agent_id=agent_id,
            relevance=5,
            challenged=False,
            stance=Stance.NEITHER,
            thread=Thread.ANSWERS,
            moved=False,
            tone=Tone.CALM,
        )

    for made in (report(2, tom.id), report(1, tom.id), report(2, sally.id)):
        assert add_report(salon_id, made, T0) is True

    assert [(row.message_seq, row.agent_id) for row in reports(salon_id, [1, 2])] == [
        (1, tom.id),
        (2, sally.id),
        (2, tom.id),
    ]


def test_floor_facts_hold_the_unread_mentions_and_the_last_beats_reports(
    db: SqliteDatabase,
) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    invite(salon_id, tom.id)
    other_id = a_salon()
    invite(other_id, tom.id)
    add_message(other_id, NewMessage(None, "Elsewhere", None, (tom.id,), 1, T0))
    add_message(salon_id, NewMessage(sally, "One", None, (tom.id,), 1, T0))
    add_message(salon_id, NewMessage(tom, "Two", None, (sally.id, tom.id), 2, T0))

    def report(message_seq: int, agent_id: int) -> ReportFacts:
        return ReportFacts(
            message_seq=message_seq,
            agent_id=agent_id,
            relevance=5,
            challenged=False,
            stance=Stance.NEITHER,
            thread=Thread.ANSWERS,
            moved=False,
            tone=Tone.CALM,
        )

    add_report(salon_id, report(1, tom.id), T0)
    add_report(salon_id, report(2, sally.id), T0)

    facts = floor_facts(salon_id, beat=2)

    assert facts.total_messages == 2
    assert facts.last_seq == {sally.id: 1, tom.id: 2}
    second = (MentionFacts(sally.id, 2, tom.id, 2), MentionFacts(tom.id, 2, tom.id, 2))
    assert facts.mentions == (MentionFacts(tom.id, 1, sally.id, 1), *second)
    assert facts.reports == (report(2, sally.id),)
    set_turn(salon_id, tom.id, 2)
    assert len(floor_facts(salon_id, beat=3).mentions) == 3
    set_turn(salon_id, sally.id, 1)
    assert floor_facts(salon_id, beat=3).mentions == second


def test_reasoning_tokens_are_stored_not_added(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()

    record_usage(salon_id, NewUsage(sally.id, UsageKind.SPEAKING, 100, 0, 20, T0, 15))

    assert agent_tokens(salon_id, sally.id) == 120
    assert TokenUsage.get(TokenUsage.agent == sally.id).reasoning_tokens == 15


def test_tokens_by_kind(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()

    record_usage(salon_id, NewUsage(sally.id, UsageKind.SPEAKING, 100, 0, 20, T0))

    assert agent_tokens_by_kind(salon_id, sally.id) == {
        UsageKind.SPEAKING: 120,
        UsageKind.LISTENING: 0,
        UsageKind.GUARD: 0,
    }


def test_a_state_is_stored_and_read_back(db: SqliteDatabase) -> None:
    salon_id = a_salon()
    assert last_state(salon_id) is None
    state = SalonStateFacts(
        message_seq=3,
        phase=Phase.DEBATE,
        taking_sides=0.75,
        disagreement=0.5,
        heat=0.4,
        stage=2,
        moved_since_debate=True,
        answers=0.5,
        forks=0.25,
        repeats=0.25,
        ignores=0.0,
        servile=1,
        episodes=(
            EpisodeFacts(Problem.CIRCLING, 2, 2),
            EpisodeFacts(Problem.SCATTERING, 3, 1),
        ),
    )
    later = SalonStateFacts(4, Phase.CONVERGING, 1.0, 0.0, 0.5, 1, False, 1.0, 0.0, 0.0, 0.0, 0, ())

    add_state(salon_id, state, T0)
    add_state(salon_id, later, T0)

    assert states(salon_id) == [state, later]
    assert last_state(salon_id) == later


def test_the_rapporteurs_message(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    rapporteur = built_in(AgentKind.RAPPORTEUR)

    add_message(salon_id, NewMessage(None, "The salon opens.", None, (), 1, T0))
    remark, _ = add_message(salon_id, NewMessage(rapporteur, "A remark.", None, (), 1, T0))
    add_message(salon_id, NewMessage(sally, "Words are labels.", None, (), 1, T0))

    assert remark.author_kind is AuthorKind.RAPPORTEUR
    assert remark.author_id == rapporteur.id
    assert measured_authors(salon_id) == [(1, None), (3, sally.id)]
    assert remark_seqs(salon_id) == {2}


def test_the_floor_facts_leave_reports_on_remarks_out(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    tom = make_member("Tom Berg", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    invite(salon_id, tom.id)
    rapporteur = built_in(AgentKind.RAPPORTEUR)

    def report(message_seq: int, agent_id: int) -> ReportFacts:
        return ReportFacts(
            message_seq, agent_id, 5, False, Stance.NEITHER, Thread.ANSWERS, False, Tone.CALM
        )

    add_message(salon_id, NewMessage(sally, "One", None, (), 1, T0))
    add_message(salon_id, NewMessage(tom, "Two", None, (), 1, T0))
    add_message(salon_id, NewMessage(rapporteur, "A remark.", None, (), 1, T0))
    add_report(salon_id, report(1, tom.id), T0)
    add_report(salon_id, report(2, sally.id), T0)
    add_report(salon_id, report(3, sally.id), T0)

    facts = floor_facts(salon_id, beat=1)

    assert facts.total_messages == 3
    assert facts.reports == (report(1, tom.id), report(2, sally.id))


def test_find_salon(db: SqliteDatabase) -> None:
    salon = make_salon()

    assert find_salon(salon.id) == get_salon(salon.id)
    assert find_salon(999) is None


def test_all_salons_by_id(db: SqliteDatabase) -> None:
    make_salon(topic="B")
    make_salon(topic="A")
    make_salon(topic="C")

    assert [salon.topic for salon in all_salons()] == ["B", "A", "C"]


def test_last_activity_is_the_newest_event_or_the_creation(db: SqliteDatabase) -> None:
    sally = agent_facts(make_agent())
    salon = make_salon(created_at=T0)
    other = make_salon(topic="Another", created_at=T0)
    assert last_activity(salon.id) == T0

    add_message(salon.id, NewMessage(sally, "One", None, (), 1, T0 + timedelta(minutes=5)))
    assert last_activity(salon.id) == T0 + timedelta(minutes=5)

    add_salon_change(salon.id, SalonChange.TOPIC, "x", T0 + timedelta(minutes=9))
    assert last_activity(salon.id) == T0 + timedelta(minutes=9)

    add_message(other.id, NewMessage(sally, "Later", None, (), 1, T0 + timedelta(minutes=20)))
    assert last_activity(salon.id) == T0 + timedelta(minutes=9)


def test_an_archived_salon_keeps_its_state(db: SqliteDatabase) -> None:
    salon = make_salon()

    set_state(salon.id, SalonState.ARCHIVED)

    assert get_salon(salon.id).state is SalonState.ARCHIVED


_SALON_ROWS_SQL: dict[str, str] = {
    "invitation": "SELECT COUNT(*) FROM invitation WHERE salon_id = ?",
    "message": "SELECT COUNT(*) FROM message WHERE salon_id = ?",
    "mention": (
        "SELECT COUNT(*) FROM mention JOIN message ON mention.message_id = message.id "
        "WHERE message.salon_id = ?"
    ),
    "reaction": (
        "SELECT COUNT(*) FROM reaction JOIN message ON reaction.message_id = message.id "
        "WHERE message.salon_id = ?"
    ),
    "salonevent": "SELECT COUNT(*) FROM salonevent WHERE salon_id = ?",
    "tokenusage": "SELECT COUNT(*) FROM tokenusage WHERE salon_id = ?",
    "report": "SELECT COUNT(*) FROM report WHERE salon_id = ?",
    "arcstate": "SELECT COUNT(*) FROM arcstate WHERE salon_id = ?",
    "streamentry": "SELECT COUNT(*) FROM streamentry WHERE salon_id = ?",
}


def rows_of(db: SqliteDatabase, salon_id: int) -> dict[str, int]:
    """How many rows of each salon-linked table belong to the salon."""
    counts: dict[str, int] = {}
    for table, sql in _SALON_ROWS_SQL.items():
        cursor = db.execute_sql(  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
            sql, (salon_id,)
        )
        row = cursor.fetchone()
        assert row is not None
        counts[table] = int(row[0])
    return counts


def fill_salon(salon_id: int, sally: Agent, tom: Agent) -> None:
    """Give the salon one row in every table its deletion must reach."""
    sally_facts = agent_facts(sally)
    add_message(salon_id, NewMessage(sally_facts, "One", None, (tom.id,), 1, T0))
    add_reaction(salon_id, 1, agent_facts(tom), "👍", T0)
    record_usage(salon_id, NewUsage(sally.id, UsageKind.SPEAKING, 10, 0, 5, T0))
    add_report(
        salon_id,
        ReportFacts(1, sally.id, 5, False, Stance.NEITHER, Thread.ANSWERS, False, Tone.CALM),
        T0,
    )
    add_state(
        salon_id,
        SalonStateFacts(1, Phase.OPENING, 0.0, 0.0, 0.0, 1, False, 1.0, 0.0, 0.0, 0.0, 0, ()),
        T0,
    )
    add_entry(salon_id, None, StreamKind.STATE, {"state": "composing"}, T0)
    add_entry(salon_id, sally.id, StreamKind.HAND, {"raised": True}, T0)


def test_deleting_a_salon_removes_everything_of_it(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon_a = make_salon(sally, tom, topic="A")
    salon_b = make_salon(sally, tom, topic="B")
    fill_salon(salon_a.id, sally, tom)
    fill_salon(salon_b.id, sally, tom)
    AgentChange.create(
        agent=sally,
        kind="created",
        field="",
        snapshot="{}",
        author="you",
        salon=salon_a.id,
        reason="",
        created_at=T0,
    )
    counts_a = rows_of(db, salon_a.id)
    counts_b = rows_of(db, salon_b.id)
    assert all(count > 0 for count in counts_a.values())
    assert all(count > 0 for count in counts_b.values())

    delete_salon(salon_a.id)

    assert find_salon(salon_a.id) is None
    assert rows_of(db, salon_a.id) == dict.fromkeys(counts_a, 0)
    assert rows_of(db, salon_b.id) == counts_b
    assert get_agent(sally.id).name == "Sally Fisher"
    assert get_agent(tom.id).name == "Tom Berg"
    assert [record.salon_id for record in changes_after(sally.id, 0)] == [None, None]


def test_the_floor_facts_carry_remarks_and_early_agreement(db: SqliteDatabase) -> None:
    sally = make_member("Sally Fisher", model="m")
    salon_id = a_salon()
    invite(salon_id, sally.id)
    rapporteur = built_in(AgentKind.RAPPORTEUR)
    add_message(salon_id, NewMessage(sally, "One", None, (), 1, T0))
    remark, _ = add_message(salon_id, NewMessage(rapporteur, "A remark.", None, (), 1, T0))

    assert floor_facts(salon_id, beat=1).early_agreement is False

    add_state(
        salon_id,
        SalonStateFacts(
            message_seq=1,
            phase=Phase.CONVERGING,
            taking_sides=1.0,
            disagreement=0.0,
            heat=0.0,
            stage=1,
            moved_since_debate=False,
            answers=1.0,
            forks=0.0,
            repeats=0.0,
            ignores=0.0,
            servile=0,
            episodes=(EpisodeFacts(Problem.EARLY_AGREEMENT, 1, 3),),
        ),
        T0,
    )

    facts = floor_facts(salon_id, beat=1)

    assert facts.remark_seqs == frozenset({remark.seq})
    assert facts.early_agreement is True
