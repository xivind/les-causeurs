"""Each owner's rows beyond a cursor, for the Salon stream."""

from datetime import timedelta

from factories import T0, make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.facts.enums import EventKind, Hue, ReasoningEffort, StreamKind
from causeurs.facts.records import AgentProfile, Blueprint, FieldChange, RowBound
from causeurs.store.agents import agent_facts
from causeurs.store.evolution import changes_beyond, update_agent
from causeurs.store.salon import (
    NewMessage,
    SalonEvent,
    add_message,
    add_reaction,
    events_beyond,
    message_authors,
)
from causeurs.store.streams import (
    StreamEntry,
    add_entry,
    entries_beyond,
    timed_entries_of_kind,
)

ENTRY_KINDS = (StreamKind.STATE, StreamKind.HAND, StreamKind.REPORT)


def _blueprint(name: str, politeness: int) -> Blueprint:
    return Blueprint(
        name=name,
        hue=Hue.ROSE,
        profile=AgentProfile(politeness=politeness),
        model="test-model",
        temperature=0.8,
        max_tokens=300,
        reasoning_effort=ReasoningEffort.MODEL_DEFAULT,
        token_cap=100_000,
    )


def _ids(model: type[StreamEntry] | type[SalonEvent], salon_id: int) -> list[int]:
    rows = model.select(model.id).where(model.salon == salon_id).order_by(model.id.desc())
    return [row.id for row in rows]


def test_entries_beyond_page_through_ties(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    a = make_salon(sally)
    b = make_salon(sally)
    clock = FakeClock()
    now = clock.now()
    for index in range(7):
        add_entry(a.id, sally.id, ENTRY_KINDS[index % len(ENTRY_KINDS)], {"n": index}, now)
    for index in range(2):
        add_entry(b.id, sally.id, StreamKind.HAND, {"n": index}, now)
    ids_a = _ids(StreamEntry, a.id)
    ids_b = _ids(StreamEntry, b.id)

    newest = entries_beyond(a.id, set(ENTRY_KINDS), None, 3)
    assert [item.row_id for item in newest] == ids_a[:3]
    assert all(item.entry.created_at == now for item in newest)

    older = newest
    paged: list[int] = []
    while older and len(paged) <= 14:
        paged.extend(item.row_id for item in older)
        last = older[-1].row_id
        older = entries_beyond(a.id, set(ENTRY_KINDS), RowBound(now, last, older=True), 3)
    assert paged == ids_a

    forward = entries_beyond(a.id, set(ENTRY_KINDS), RowBound(now, 0, older=False), 3)
    forwards: list[int] = []
    while forward and len(forwards) <= 14:
        forwards.extend(item.row_id for item in forward)
        last = forward[-1].row_id
        forward = entries_beyond(a.id, set(ENTRY_KINDS), RowBound(now, last, older=False), 3)
    assert forwards == list(reversed(ids_a))

    hands = entries_beyond(a.id, {StreamKind.HAND}, None, 10)
    expected_hands = [
        row.id
        for row in StreamEntry.select()
        .where((StreamEntry.salon == a.id) & (StreamEntry.kind == StreamKind.HAND.value))
        .order_by(StreamEntry.id.desc())
    ]
    assert [item.row_id for item in hands] == expected_hands
    assert set(paged).isdisjoint(ids_b)


def test_events_beyond_page_through_ties(db: SqliteDatabase) -> None:
    sally_model = make_agent("Sally Fisher")
    sally = agent_facts(sally_model)
    a = make_salon(sally_model)
    b = make_salon(sally_model)
    clock = FakeClock()
    now = clock.now()
    for number in range(1, 5):
        add_message(a.id, NewMessage(sally, f"Message {number}.", None, (), number, now))
    add_reaction(a.id, 1, sally, "👍", now)
    add_message(b.id, NewMessage(sally, "Elsewhere.", None, (), 1, now))
    ids_a = _ids(SalonEvent, a.id)
    ids_b = _ids(SalonEvent, b.id)

    newest = events_beyond(a.id, None, 3)
    assert [item.row_id for item in newest] == ids_a[:3]
    assert [(item.created_at, item.event.seq, item.event.kind) for item in newest] == [
        (now, 5, EventKind.REACTION),
        (now, 4, EventKind.MESSAGE),
        (now, 3, EventKind.MESSAGE),
    ]

    older = newest
    paged: list[int] = []
    while older and len(paged) <= 10:
        paged.extend(item.row_id for item in older)
        last = older[-1].row_id
        older = events_beyond(a.id, RowBound(now, last, older=True), 3)
    assert paged == ids_a

    forward = events_beyond(a.id, RowBound(now, 0, older=False), 2)
    forwards: list[int] = []
    while forward and len(forwards) <= 10:
        forwards.extend(item.row_id for item in forward)
        last = forward[-1].row_id
        forward = events_beyond(a.id, RowBound(now, last, older=False), 2)
    assert forwards == list(reversed(ids_a))
    assert set(paged).isdisjoint(ids_b)


def test_changes_beyond_keep_to_the_cast_and_the_time(db: SqliteDatabase) -> None:
    sally, tom, ida = (
        make_agent("Sally Fisher"),
        make_agent("Tom Baker"),
        make_agent("Ida Lund"),
    )
    at10 = T0 + timedelta(hours=10)
    at11 = T0 + timedelta(hours=11)
    at13 = T0 + timedelta(hours=13)
    for at, before, after in ((at10, 5, 4), (at11, 4, 3), (at13, 3, 2)):
        for agent in (sally, tom, ida):
            update_agent(
                agent.id,
                _blueprint(agent.name, after),
                [FieldChange("politeness", before, after)],
                at,
            )
    cast = {sally.id, tom.id}
    since = at10 + timedelta(minutes=30)

    window = changes_beyond(cast, since, T0 + timedelta(hours=12), None, 10)

    assert [(change.agent_id, change.created_at, change.after) for change in window] == [
        (tom.id, at11, 3),
        (sally.id, at11, 3),
    ]

    open_ended = changes_beyond(cast, since, None, None, 10)
    assert [(change.agent_id, change.created_at) for change in open_ended] == [
        (tom.id, at13),
        (sally.id, at13),
        (tom.id, at11),
        (sally.id, at11),
    ]

    paged: list[int] = []
    page = changes_beyond(cast, since, None, None, 1)
    while page and len(paged) <= 8:
        paged.extend(change.id for change in page)
        last = page[-1]
        bound = RowBound(last.created_at, last.id, older=True)
        page = changes_beyond(cast, since, None, bound, 1)
    assert paged == [change.id for change in open_ended]


def test_message_authors(db: SqliteDatabase) -> None:
    sally_model = make_agent("Sally Fisher")
    tom_model = make_agent("Tom Baker")
    salon = make_salon(sally_model, tom_model)
    sally = agent_facts(sally_model)
    tom = agent_facts(tom_model)
    now = T0
    add_message(salon.id, NewMessage(None, "Welcome.", None, (), 1, now))
    add_message(salon.id, NewMessage(sally, "Words are labels.", None, (), 1, now))
    add_message(salon.id, NewMessage(tom, "And labels are words.", None, (), 1, now))

    assert message_authors(salon.id, {1, 2, 3}) == {1: None, 2: sally.id, 3: tom.id}
    assert message_authors(salon.id, {9}) == {}


def test_message_authors_keep_to_their_salon(db: SqliteDatabase) -> None:
    sally_model = make_agent("Sally Fisher")
    tom_model = make_agent("Tom Baker")
    first = make_salon(sally_model, tom_model)
    second = make_salon(sally_model, tom_model)
    sally = agent_facts(sally_model)
    tom = agent_facts(tom_model)
    add_message(first.id, NewMessage(sally, "Words are labels.", None, (), 1, T0))
    add_message(second.id, NewMessage(tom, "Rivers run.", None, (), 1, T0))

    assert message_authors(first.id, {1}) == {1: sally.id}
    assert message_authors(second.id, {1}) == {1: tom.id}


def test_timed_entries_of_kind(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    clock = FakeClock()
    first = clock.now()
    clock.advance(5)
    second = clock.now()
    add_entry(salon.id, sally.id, StreamKind.SALON_STATE, {"state": "paused"}, second)
    add_entry(salon.id, sally.id, StreamKind.HAND, {"state": "raised"}, second)
    add_entry(salon.id, sally.id, StreamKind.SALON_STATE, {"state": "running"}, first)

    found = timed_entries_of_kind(salon.id, StreamKind.SALON_STATE)

    assert [(item.entry.data["state"], item.entry.created_at) for item in found] == [
        ("running", first),
        ("paused", second),
    ]
