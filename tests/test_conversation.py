"""The conversation renderer: entries only ever append, and the jump keeps the newest ones."""

from causeurs.facts.enums import EventKind, Mode
from causeurs.facts.records import SalonEventFacts
from causeurs.prompts.conversation import excerpt, jump_start, render_conversation, render_entry
from causeurs.prompts.settings import PromptSettings
from causeurs.texts.prompt import MODE_TEXTS

SETTINGS = PromptSettings()


def a_message(
    seq: int, text: str = "Words point at thoughts.", author: str = "Tom Berg"
) -> SalonEventFacts:
    return SalonEventFacts(
        seq, EventKind.MESSAGE, {"seq": seq, "author_name": author, "text": text, "quote_seq": None}
    )


def test_excerpt_collapses_and_cuts() -> None:
    assert excerpt("a  b\nc", 80) == "a b c"
    assert excerpt("x" * 100, 80) == "x" * 80 + "…"


def test_render_entry_formats() -> None:
    message = a_message(1, "Words point at thoughts.")
    quoted = SalonEventFacts(
        2,
        EventKind.MESSAGE,
        {
            "seq": 2,
            "author_name": "Ida Holm",
            "text": "Not always.",
            "quote_seq": 1,
            "quote_author": "Tom Berg",
            "quote_text": "Words point at thoughts.",
        },
    )
    reaction = SalonEventFacts(
        3,
        EventKind.REACTION,
        {
            "author_name": "Sally Fisher",
            "emoji": "👍",
            "message_seq": 1,
            "message_author": "Tom Berg",
            "message_text": "Words point at thoughts.",
        },
    )
    topic = SalonEventFacts(4, EventKind.SALON_CHANGE, {"change": "topic", "value": "A new topic"})
    mode = SalonEventFacts(5, EventKind.SALON_CHANGE, {"change": "mode", "value": "town_hall"})
    chair_left = SalonEventFacts(6, EventKind.SALON_CHANGE, {"change": "chair_left", "value": ""})

    assert render_entry(message, SETTINGS) == "#1 Tom Berg: Words point at thoughts."
    assert render_entry(quoted, SETTINGS) == (
        '#2 Ida Holm (quoting #1 Tom Berg: "Words point at thoughts."): Not always.'
    )
    assert render_entry(reaction, SETTINGS) == (
        'Sally Fisher reacted 👍 to #1 Tom Berg: "Words point at thoughts."'
    )
    assert render_entry(topic, SETTINGS) == "(The Chair set the topic: A new topic)"
    assert render_entry(mode, SETTINGS) == (
        "(The Chair changed the mode. " + MODE_TEXTS[Mode.TOWN_HALL] + ")"
    )
    assert render_entry(chair_left, SETTINGS) == (
        "(The Chair has left; the salon carries on without them.)"
    )


def test_goal_changes_render() -> None:
    set_goal = SalonEventFacts(
        7, EventKind.SALON_CHANGE, {"change": "goal", "value": "Agree on one example"}
    )
    cleared = SalonEventFacts(8, EventKind.SALON_CHANGE, {"change": "goal", "value": ""})

    assert render_entry(set_goal, SETTINGS) == "(The Chair set the goal: Agree on one example)"
    assert render_entry(cleared, SETTINGS) == "(The Chair cleared the goal.)"


def test_a_cleared_topic_is_said_as_such() -> None:
    cleared = SalonEventFacts(9, EventKind.SALON_CHANGE, {"change": "topic", "value": ""})

    assert render_entry(cleared, SETTINGS) == "(The Chair cleared the topic.)"


def test_cast_changes_are_entries() -> None:
    changes = [
        SalonEventFacts(seq, EventKind.SALON_CHANGE, {"change": change, "value": "Tom Berg"})
        for seq, change in enumerate(("invited", "snoozed", "woken"), start=1)
    ]

    assert [render_entry(change, SETTINGS) for change in changes] == [
        "(The Chair invited Tom Berg.)",
        "(Tom Berg is sitting out for now.)",
        "(Tom Berg is back.)",
    ]


def test_render_conversation_only_appends() -> None:
    events = [
        a_message(1),
        SalonEventFacts(
            2,
            EventKind.REACTION,
            {
                "author_name": "Sally Fisher",
                "emoji": "👍",
                "message_seq": 1,
                "message_author": "Tom Berg",
                "message_text": "Words point at thoughts.",
            },
        ),
        SalonEventFacts(3, EventKind.SALON_CHANGE, {"change": "topic", "value": "A new topic"}),
    ]

    for count in range(len(events)):
        before = render_conversation(events[:count], False, SETTINGS)
        after = render_conversation(events[: count + 1], False, SETTINGS)
        assert after.startswith(before)
        assert after.startswith("# The conversation so far")


def test_no_jump_under_the_limit() -> None:
    events = [a_message(1), a_message(2)]

    assert jump_start(events, SETTINGS) is None


def test_a_jump_keeps_the_newest_events_within_the_keep_limit() -> None:
    # "#1 A: " is 6 characters, so a 31-character text makes an entry of 10 tokens.
    events = [a_message(seq, "x" * 31, author="A") for seq in range(1, 7)]
    settings = PromptSettings(conversation_max_tokens=50, conversation_keep_tokens=25)

    assert jump_start(events, settings) == 5


def test_the_last_event_is_always_kept() -> None:
    events = [a_message(1, "x" * 400)]
    settings = PromptSettings(conversation_max_tokens=10, conversation_keep_tokens=1)

    assert jump_start(events, settings) == 1
