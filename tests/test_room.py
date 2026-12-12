"""The room: writes are stored before they are published; reads feed the Director and prompt."""

import json

from factories import make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.facts.enums import AgentState, Mode, SalonState, UsageKind
from causeurs.hub import Hub, HubItem, RoomUpdate
from causeurs.room import Room, salon_label
from causeurs.store.salon import (
    Invitation,
    Message,
    Salon,
    SalonEvent,
)


class CheckingHub(Hub):
    """Records what is published, and asserts that each room event is already stored."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[RoomUpdate] = []

    def publish(self, item: HubItem) -> None:
        assert isinstance(item, RoomUpdate)
        stored = SalonEvent.get(SalonEvent.salon == item.salon_id, SalonEvent.seq == item.seq)
        assert stored.kind == item.kind
        assert json.loads(stored.payload) == item.payload
        self.published.append(item)
        super().publish(item)


def room_for(salon: Salon) -> tuple[Room, list[RoomUpdate]]:
    hub = CheckingHub()
    return Room(salon.id, hub, FakeClock()), hub.published


def test_post_message_stores_then_publishes(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    room, published = room_for(salon)

    first = room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)
    second = room.post_message(tom, "@Sally Fisher yes.", quote_seq=1, mentions=[sally], beat=1)

    assert (first.seq, second.seq) == (1, 2)
    assert second.quote_seq == 1
    assert [(u.seq, u.kind) for u in published] == [(1, "message"), (2, "message")]
    assert published[1].payload == {
        "seq": 2,
        "author_id": tom.id,
        "author_name": "Tom Berg",
        "text": "@Sally Fisher yes.",
        "quote_seq": 1,
        "mention_ids": [sally.id],
        "beat": 1,
    }


def test_sequences_are_per_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    room_a, _ = room_for(make_salon(sally))
    room_b, _ = room_for(make_salon(sally))

    room_a.post_message(sally, "A", quote_seq=None, mentions=[], beat=1)

    assert room_b.post_message(sally, "B", quote_seq=None, mentions=[], beat=1).seq == 1
    assert SalonEvent.select().where(SalonEvent.salon == room_b.salon_id).count() == 1


def test_a_reaction_is_stored_once(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room, published = room_for(make_salon(sally, tom))
    message = room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)

    assert room.add_reaction(message, tom, "👍") is True
    assert room.add_reaction(message, tom, "👍") is False

    assert [u.kind for u in published] == ["message", "reaction"]
    assert published[1].payload == {
        "message_seq": 1, "author_id": tom.id, "author_name": "Tom Berg", "emoji": "👍",
    }  # fmt: skip


def test_hands_go_up_and_down_once(db: SqliteDatabase) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))

    room.set_hand(sally, raised=True)
    room.set_hand(sally, raised=True)
    raised_at = room.invitation(sally).hand_raised_at
    room.set_hand(sally, raised=False)

    assert raised_at == room.clock.now()
    assert room.invitation(sally).hand_raised_at is None
    assert [u.payload for u in published] == [
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "raised": True},
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "raised": False},
    ]


def test_agent_state_changes_are_published_once(db: SqliteDatabase) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))

    room.set_agent_state(sally, AgentState.COMPOSING)
    room.set_agent_state(sally, AgentState.COMPOSING)

    assert room.invitation(sally).state == AgentState.COMPOSING
    assert [u.payload for u in published] == [{"agent_id": sally.id, "state": "composing"}]


def test_usage_adds_up_per_agent_and_per_room(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room, published = room_for(make_salon(sally, tom))

    room.record_usage(sally, UsageKind.SPEAKING, 100, 20)
    room.record_usage(tom, UsageKind.SPEAKING, 50, 5)
    room.record_usage(sally, UsageKind.SPEAKING, 10, 2)

    assert room.agent_tokens(sally) == 132
    assert room.agent_tokens(tom) == 55
    assert room.room_tokens() == 187
    assert published[-1].payload == {
        "agent_id": sally.id, "kind": "speaking", "agent_tokens": 132, "room_tokens": 187,
    }  # fmt: skip


def test_tokens_are_counted_per_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    room_a, _ = room_for(make_salon(sally))
    room_b, _ = room_for(make_salon(sally))

    room_a.record_usage(sally, UsageKind.SPEAKING, 100, 20)

    assert room_b.agent_tokens(sally) == 0
    assert room_b.room_tokens() == 0


def test_salon_state_floor_and_beat(db: SqliteDatabase) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))

    room.set_salon_state(SalonState.PAUSED)
    room.set_floor(sally)
    beat = room.start_beat()

    assert room.salon.state == SalonState.PAUSED
    assert room.salon.floor_agent == sally
    assert beat == 1
    assert room.salon.beat == 1
    assert [(u.kind, u.payload) for u in published] == [
        ("salon_state", {"state": "paused"}),
        ("floor", {"agent_id": sally.id}),
    ]


def test_mark_picked_notes_the_beat_lowers_the_hand_and_uses_up_the_floor(
    db: SqliteDatabase,
) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))
    room.set_hand(sally, raised=True)
    room.set_floor(sally)

    room.mark_picked(sally, beat=4)

    invitation = room.invitation(sally)
    assert invitation.last_picked_beat == 4
    assert invitation.hand_raised_at is None
    assert room.salon.floor_agent is None
    assert [u.kind for u in published][-2:] == ["hand", "floor"]


def test_cast_leaves_out_snoozed_agents(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    Invitation.update(snoozed=True).where(Invitation.agent == tom).execute()

    assert Room(salon.id, Hub(), FakeClock()).cast() == [sally, ida]


def test_transcript_keeps_the_last_messages_with_reactions(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room = Room(make_salon(sally, tom).id, Hub(), FakeClock())
    for n in range(1, 5):
        room.post_message(sally if n % 2 else tom, f"Line {n}", quote_seq=None, mentions=[], beat=n)
    third = room.find_message(3)
    assert third is not None
    room.add_reaction(third, tom, "🤔")

    transcript = room.transcript(limit=2)

    assert transcript.earlier_omitted is True
    assert [(line.seq, line.author, line.text) for line in transcript.lines] == [
        (3, "Sally Fisher", "Line 3"),
        (4, "Tom Berg", "Line 4"),
    ]
    assert transcript.lines[0].reactions == (("🤔", "Tom Berg"),)
    assert room.transcript(limit=4).earlier_omitted is False


def test_find_message_by_seq(db: SqliteDatabase) -> None:
    sally = make_agent()
    room = Room(make_salon(sally).id, Hub(), FakeClock())
    room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)

    found = room.find_message(1)

    assert found is not None
    assert found.text == "Hello."
    assert room.find_message(2) is None


def test_view_before_anyone_spoke(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher", intensity=8), make_agent("Tom Berg")
    room = Room(make_salon(sally, tom, mode=Mode.TOWN_HALL.value).id, Hub(), FakeClock())

    view = room.view()

    assert view.mode == Mode.TOWN_HALL
    assert view.floor_agent_id is None
    assert [(c.agent_id, c.intensity, c.waited) for c in view.candidates] == [
        (sally.id, 8, 1),
        (tom.id, 5, 1),
    ]
    assert not any(c.mentioned or c.just_spoke or c.hand_raised_at for c in view.candidates)


def test_view_counts_waiting_mentions_and_who_just_spoke(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    room = Room(make_salon(sally, tom, ida).id, Hub(), FakeClock())
    beat = room.start_beat()
    room.mark_picked(sally, beat)
    room.post_message(sally, "One", quote_seq=None, mentions=[tom], beat=beat)
    room.post_message(sally, "Two", quote_seq=None, mentions=[], beat=beat)
    room.set_hand(ida, raised=True)

    by_id = {c.agent_id: c for c in room.view().candidates}

    assert (by_id[sally.id].waited, by_id[sally.id].just_spoke) == (0, True)
    assert (by_id[tom.id].waited, by_id[tom.id].mentioned) == (3, True)
    assert by_id[ida.id].waited == 3
    assert by_id[ida.id].mentioned is False
    assert by_id[ida.id].hand_raised_at == room.clock.now()


def test_a_mention_is_answered_once_the_agent_speaks(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room = Room(make_salon(sally, tom).id, Hub(), FakeClock())
    room.post_message(sally, "@Tom Berg?", quote_seq=None, mentions=[tom], beat=1)
    room.post_message(tom, "Yes.", quote_seq=None, mentions=[], beat=2)

    by_id = {c.agent_id: c for c in room.view().candidates}

    assert by_id[tom.id].mentioned is False
    assert by_id[tom.id].waited == 0
    assert by_id[sally.id].waited == 1


def test_view_leaves_out_snoozed_and_spent_agents_and_shows_the_floor(
    db: SqliteDatabase,
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida, floor_agent=ida)
    Invitation.update(snoozed=True).where(Invitation.agent == tom).execute()
    Invitation.update(state=AgentState.SPENT.value).where(Invitation.agent == sally).execute()

    view = Room(salon.id, Hub(), FakeClock()).view()

    assert [c.agent_id for c in view.candidates] == [ida.id]
    assert view.floor_agent_id == ida.id


def test_just_spoke_lasts_one_beat(db: SqliteDatabase) -> None:
    sally = make_agent()
    room = Room(make_salon(sally).id, Hub(), FakeClock())
    room.mark_picked(sally, room.start_beat())
    room.start_beat()

    assert room.view().candidates[0].just_spoke is False


def test_salon_label_is_the_topic_or_the_id(db: SqliteDatabase) -> None:
    agent = make_agent()

    assert salon_label(make_salon(agent)) == "The triangle of meaning"
    untitled = make_salon(agent, topic="")
    assert salon_label(untitled) == f"Salon {untitled.id}"


async def test_timestamps_come_from_the_clock(db: SqliteDatabase) -> None:
    sally = make_agent()
    clock = FakeClock()
    room = Room(make_salon(sally).id, Hub(), clock)
    await clock.sleep(3600)

    message = room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)

    assert Message.get_by_id(message.id).created_at == clock.now()
