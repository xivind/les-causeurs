"""Action handlers: speaking, quoting, @-mentions, reacting and raising a hand."""

from factories import make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.actions import HANDLERS, apply_reply, is_emoji, resolve_mentions
from causeurs.facts.enums import Mode
from causeurs.hub import Hub
from causeurs.prompts.reply import parse_reply
from causeurs.room import Room
from causeurs.store.agents import Agent
from causeurs.store.salon import Mention, Message, Reaction


def setup(mode: Mode = Mode.FREE_FLOOR) -> tuple[Room, Agent, Agent, Agent]:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    room = Room(make_salon(sally, tom, ida, mode=mode.value).id, Hub(), FakeClock())
    return room, sally, tom, ida


def test_handlers_run_message_then_reactions_then_hand() -> None:
    assert [h.__name__ for h in HANDLERS] == ["handle_message", "handle_reactions", "handle_hand"]


def test_resolves_full_and_first_names_ignoring_case_and_at(db: SqliteDatabase) -> None:
    room, sally, tom, ida = setup()

    found = resolve_mentions(["@tom berg", " IDA ", "Nobody"], room.cast(), sally)

    assert found == [tom, ida]


def test_an_agent_cannot_mention_itself(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    assert resolve_mentions(["Sally Fisher", "Sally"], room.cast(), sally) == []


def test_is_emoji() -> None:
    assert is_emoji("👍")
    assert is_emoji("❤️")
    assert is_emoji("👨‍👩‍👧")
    assert not is_emoji("")
    assert not is_emoji("lol")
    assert not is_emoji("👍 yes")
    assert not is_emoji("🎉" * 17)


def test_speaking_posts_a_message_with_quote_and_mentions(db: SqliteDatabase) -> None:
    room, sally, tom, _ = setup()
    room.post_message(tom, "Words are labels.", quote_seq=None, mentions=[], beat=1)

    reply = parse_reply('{"message": "Not quite, @Tom.", "quote": 1, "mentions": ["Tom"]}')
    apply_reply(room, sally, reply, beat=2, mention_raises_hand=False)

    message = Message.get(Message.seq == 2)
    assert (message.author, message.text, message.quote_seq, message.beat) == (
        sally, "Not quite, @Tom.", 1, 2,
    )  # fmt: skip
    assert [m.agent for m in Mention.select().where(Mention.message == message)] == [tom]


def test_silence_posts_nothing(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    apply_reply(
        room,
        sally,
        parse_reply('{"message": null, "mentions": ["Tom"]}'),
        beat=1,
        mention_raises_hand=False,
    )

    assert Message.select().count() == 0


def test_unknown_quotes_and_names_are_dropped_but_the_message_stays(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    reply = parse_reply('{"message": "Hm.", "quote": 99, "mentions": ["Nobody", "Sally"]}')
    apply_reply(room, sally, reply, beat=1, mention_raises_hand=False)

    message = Message.get(Message.seq == 1)
    assert message.quote_seq is None
    assert Mention.select().count() == 0


def test_in_chair_led_a_mention_raises_the_named_agents_hand(db: SqliteDatabase) -> None:
    room, sally, tom, ida = setup(Mode.CHAIR_LED)

    apply_reply(
        room,
        sally,
        parse_reply('{"message": "Tom?", "mentions": ["Tom Berg"]}'),
        beat=1,
        mention_raises_hand=True,
    )

    assert room.invitation(tom).hand_raised_at is not None
    assert room.invitation(ida).hand_raised_at is None


def test_outside_chair_led_a_mention_raises_no_hand(db: SqliteDatabase) -> None:
    room, sally, tom, _ = setup(Mode.TOWN_HALL)

    apply_reply(
        room,
        sally,
        parse_reply('{"message": "Tom?", "mentions": ["Tom Berg"]}'),
        beat=1,
        mention_raises_hand=False,
    )

    assert room.invitation(tom).hand_raised_at is None


def test_reactions_skip_unknown_messages_and_words(db: SqliteDatabase) -> None:
    room, sally, tom, _ = setup()
    room.post_message(tom, "A claim.", quote_seq=None, mentions=[], beat=1)

    reply = parse_reply(
        '{"reactions": [{"message": 1, "emoji": "🤔"}, {"message": 1, "emoji": "wow"},'
        ' {"message": 7, "emoji": "👍"}]}'
    )
    apply_reply(room, sally, reply, beat=2, mention_raises_hand=False)

    assert [(r.author, r.emoji) for r in Reaction.select()] == [(sally, "🤔")]


def test_a_reaction_to_the_agents_own_new_message_works(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    reply = parse_reply('{"message": "Ha.", "reactions": [{"message": 1, "emoji": "😄"}]}')
    apply_reply(room, sally, reply, beat=1, mention_raises_hand=False)

    assert Reaction.select().count() == 1


def test_hand_up_and_down(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    apply_reply(room, sally, parse_reply('{"hand": "up"}'), beat=1, mention_raises_hand=False)
    raised = room.invitation(sally).hand_raised_at
    apply_reply(room, sally, parse_reply('{"hand": "down"}'), beat=2, mention_raises_hand=False)

    assert raised is not None
    assert room.invitation(sally).hand_raised_at is None
