"""What the salon page shows: the conversation, the seats and the salon's state."""

from datetime import timedelta
from typing import Any

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import (
    AuthorKind,
    Mode,
    PauseReason,
    SalonChange,
    SalonState,
    UsageKind,
)
from causeurs.facts.records import ChangeView, MessageView, ReactionFacts
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.store import views
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.db import database
from causeurs.store.salon import (
    NewMessage,
    NewUsage,
    add_message,
    add_reaction,
    add_salon_change,
    record_usage,
)

AT = T0 + timedelta(minutes=5)


def service() -> tuple[SalonService, RecordingHub, FakeClock]:
    hub, clock = RecordingHub(), FakeClock()
    return (
        SalonService(hub, clock, FakeModelClient(), ScriptedDirector([])),
        hub,
        clock,
    )


def say(salon_id: int, author: Agent | None, text: str, quote_seq: int | None = None) -> None:
    facts = agent_facts(author) if author is not None else None
    add_message(
        salon_id,
        NewMessage(
            author=facts,
            text=text,
            quote_seq=quote_seq,
            mention_ids=(),
            beat=0,
            now=AT,
        ),
    )


def test_the_conversation_is_in_order_with_quotes_and_reactions(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    salons, _, _ = service()
    say(salon.id, sally, "Rivers own themselves.")
    add_salon_change(salon.id, SalonChange.TOPIC, "Who owns a river?", AT)
    add_reaction(salon.id, 1, agent_facts(tom), "👏", AT)
    add_reaction(salon.id, 1, agent_facts(sally), "🔥", AT)
    add_reaction(salon.id, 1, agent_facts(sally), "👏", AT)
    say(salon.id, tom, "🔥", quote_seq=1)
    say(salon.id, None, "Go on.")

    view = salons.view(salon.id)

    assert view.last_event == 7
    first, change, second, last = view.conversation
    assert isinstance(first, MessageView)
    assert isinstance(second, MessageView)
    assert isinstance(last, MessageView)
    assert isinstance(change, ChangeView)
    assert change == ChangeView(2, SalonChange.TOPIC, "Who owns a river?", AT)
    assert first.message.author_name == "Sally Fisher"
    assert first.at == AT
    assert first.quote is None
    assert first.reactions == (
        ReactionFacts("👏", ("Tom Berg", "Sally Fisher")),
        ReactionFacts("🔥", ("Sally Fisher",)),
    )
    assert second.quote == first.message
    assert (first.emoji_only, second.emoji_only, last.emoji_only) == (False, True, False)
    assert last.message.author_kind is AuthorKind.CHAIR


def test_an_entry_is_what_its_event_shows_now(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    salons, _, _ = service()
    say(salon.id, sally, "Rivers own themselves.")
    add_reaction(salon.id, 1, agent_facts(sally), "👏", AT)
    add_salon_change(salon.id, SalonChange.GOAL, "Find the source.", AT)

    first = salons.entry(salon.id, 1)
    second = salons.entry(salon.id, 2)
    third = salons.entry(salon.id, 3)

    assert isinstance(first, MessageView)
    assert first.reactions == (ReactionFacts("👏", ("Sally Fisher",)),)
    assert second == first
    assert third == ChangeView(3, SalonChange.GOAL, "Find the source.", AT)
    assert salons.entry(salon.id, 4) is None


def test_two_salons_stay_apart(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally, tom)
    second = make_salon(sally, tom)
    salons, _, _ = service()
    say(second.id, sally, "Second salon only.")
    record_usage(second.id, NewUsage(sally.id, UsageKind.SPEAKING, 10, 0, 1, AT))
    say(first.id, sally, "First salon one.")
    add_salon_change(first.id, SalonChange.TOPIC, "First salon topic.", AT)
    say(first.id, tom, "First salon two.")
    say(first.id, sally, "First salon three.")
    add_reaction(first.id, 1, agent_facts(tom), "👏", AT)
    record_usage(first.id, NewUsage(sally.id, UsageKind.SPEAKING, 1000, 0, 1, AT))

    own = views.conversation(second.id)

    assert len(own) == 1
    assert isinstance(own[0], MessageView)
    assert own[0].message.text == "Second salon only."
    assert views.last_event(second.id) == 1
    assert salons.entry(second.id, 1) == own[0]
    assert salons.entry(second.id, 2) is None
    assert dict(salons.seats(second.id)[0].tokens) == {
        UsageKind.SPEAKING: 11,
        UsageKind.LISTENING: 0,
        UsageKind.GUARD: 0,
    }


def test_a_message_view_carries_its_mentions(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    salons, _, _ = service()
    add_message(
        salon.id,
        NewMessage(
            author=agent_facts(sally),
            text="Look here, Tom and Ida.",
            quote_seq=None,
            mention_ids=(tom.id, ida.id),
            beat=0,
            now=AT,
        ),
    )

    (message,) = salons.view(salon.id).conversation

    assert isinstance(message, MessageView)
    assert message.message.mention_ids == (tom.id, ida.id)


def test_the_chair_is_named_in_the_view(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    salons, _, _ = service()
    say(salon.id, None, "Go on.")

    (message,) = salons.view(salon.id).conversation

    assert isinstance(message, MessageView)
    assert message.message.author_name == "The Chair"


def test_the_cast_with_its_tokens_by_kind(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    salons, _, _ = service()
    record_usage(salon.id, NewUsage(sally.id, UsageKind.SPEAKING, 100, 0, 1, AT))
    record_usage(salon.id, NewUsage(sally.id, UsageKind.SPEAKING, 50, 0, 1, AT))
    record_usage(salon.id, NewUsage(sally.id, UsageKind.GUARD, 7, 0, 1, AT))

    seats = salons.seats(salon.id)

    assert [seat.member.agent.name for seat in seats] == ["Sally Fisher", "Tom Berg"]
    assert dict(seats[0].tokens) == {
        UsageKind.SPEAKING: 152,
        UsageKind.LISTENING: 0,
        UsageKind.GUARD: 8,
    }
    assert dict(seats[1].tokens) == {
        UsageKind.SPEAKING: 0,
        UsageKind.LISTENING: 0,
        UsageKind.GUARD: 0,
    }
    assert salons.view(salon.id).seats == seats


def test_a_long_conversation_takes_no_more_queries(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    short = make_salon(sally, tom)
    long = make_salon(sally, tom)
    say(short.id, sally, "One.")
    add_reaction(short.id, 1, agent_facts(tom), "👏", AT)
    say(short.id, tom, "Two.", quote_seq=1)
    for seq in range(1, 30):
        author = sally if seq % 2 else tom
        say(long.id, author, f"Message {seq}.", quote_seq=seq - 1 if seq > 1 else None)
        if seq != 2:
            add_reaction(long.id, seq, agent_facts(tom), "👏", AT)

    queries = 0
    original = database.execute_sql

    def counted(sql: str, params: Any = None, *args: Any, **kwargs: Any) -> Any:
        nonlocal queries
        queries += 1
        return original(sql, params, *args, **kwargs)  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints

    monkeypatch.setattr(database, "execute_sql", counted)
    views.conversation(short.id)
    short_queries = queries
    queries = 0
    views.conversation(long.id)

    assert queries == short_queries


def test_why_a_salon_paused(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    salons, hub, clock = service()
    recorder = Recorder(salon.id, hub, clock)

    recorder.set_salon_state(SalonState.PAUSED, PauseReason.SALON_CAP)
    assert salons.view(salon.id).pause_reason is PauseReason.SALON_CAP

    recorder.set_salon_state(SalonState.RUNNING)
    assert salons.view(salon.id).pause_reason is None

    recorder.set_salon_state(SalonState.PAUSED)
    assert salons.view(salon.id).pause_reason is None


def test_a_new_salon_has_no_pause_reason(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    salons, _, _ = service()

    view = salons.view(salon.id)

    assert (view.pause_reason, view.last_event, view.conversation) == (None, 0, ())


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (Mode.TOWN_HALL, True),
        (Mode.CHAIR_LED, True),
        (Mode.BABYLON, False),
        (Mode.FREE_FLOOR, False),
        (Mode.MONTAIGNE, False),
    ],
)
def test_where_the_chair_gives_the_floor(db: SqliteDatabase, mode: Mode, expected: bool) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, mode=mode.value)
    salons, _, _ = service()

    assert salons.view(salon.id).gives_floor is expected


def test_an_unknown_salon_has_no_view(db: SqliteDatabase) -> None:
    salons, _, _ = service()

    with pytest.raises(SalonNotFound):
        salons.view(99)
