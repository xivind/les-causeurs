"""The Rapporteur's prompt: what it reads, and what leaves the view."""

from factories import make_agent, make_salon
from peewee import SqliteDatabase

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import EventKind
from causeurs.facts.records import SalonEventFacts
from causeurs.prompts.conversation import oldest_within
from causeurs.prompts.settings import PromptSettings
from causeurs.prompts.summary import build_summary_request
from causeurs.store.agents import get_agent
from causeurs.store.salon import get_salon, set_summary
from causeurs.texts.prompt import GOAL_LINE, TOPIC_LINE
from causeurs.texts.summary import (
    SUMMARY_CAST,
    SUMMARY_NO_TOPIC,
    SUMMARY_NONE_YET,
    SUMMARY_PART,
    SUMMARY_SALON,
    SUMMARY_SO_FAR,
    SUMMARY_SYSTEM,
    SUMMARY_TURN,
)

SETTINGS = PromptSettings()


def a_message(seq: int, author: str, text: str) -> SalonEventFacts:
    return SalonEventFacts(
        seq, EventKind.MESSAGE, {"seq": seq, "author_name": author, "text": text, "quote_seq": None}
    )


def test_oldest_within() -> None:
    # "#1 A: " is 6 characters, so a 31-character text makes an entry of 10 tokens.
    events = [a_message(seq, "A", "x" * 31) for seq in range(1, 4)]

    assert [event.seq for event in oldest_within(events, 20, SETTINGS)] == [1, 2]
    assert [event.seq for event in oldest_within(events, 30, SETTINGS)] == [1, 2, 3]
    assert [event.seq for event in oldest_within(events, 5, SETTINGS)] == [1]
    assert list(oldest_within([], 20, SETTINGS)) == []


def test_the_summary_request(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", role="")
    rapporteur_row = make_agent(
        "The Rapporteur",
        role="",
        kind="rapporteur",
        temperature=0.4,
        model="summary-model",
        reasoning_effort="low",
    )
    salon_row = make_salon(
        sally,
        tom,
        topic="Who owns a river?",
        goal="Agree on one example",
        summary_max_tokens=500,
    )
    set_summary(salon_row.id, "Sally holds that use decides.", 4)
    events = [
        a_message(5, "Sally Fisher", "Rivers belong to those who use them."),
        a_message(6, "Tom Berg", "Use is not ownership."),
    ]

    request = build_summary_request(
        get_agent(rapporteur_row.id),
        get_salon(salon_row.id),
        (get_agent(sally.id), get_agent(tom.id)),
        events,
        SETTINGS,
    )

    assert request == ChatRequest(
        model="summary-model",
        messages=(
            ChatMessage("system", SUMMARY_SYSTEM.format(max_words=333)),
            ChatMessage(
                "user",
                "\n\n".join(
                    [
                        "\n".join(
                            [
                                SUMMARY_SALON,
                                TOPIC_LINE.format(topic="Who owns a river?"),
                                GOAL_LINE.format(goal="Agree on one example"),
                                SUMMARY_CAST.format(names="Sally Fisher (semiotician), Tom Berg"),
                            ]
                        ),
                        "\n".join([SUMMARY_SO_FAR, "Sally holds that use decides."]),
                        "\n".join(
                            [
                                SUMMARY_PART,
                                "#5 Sally Fisher: Rivers belong to those who use them.",
                                "#6 Tom Berg: Use is not ownership.",
                            ]
                        ),
                        SUMMARY_TURN.format(max_words=333),
                    ]
                ),
            ),
        ),
        temperature=0.4,
        max_tokens=500 + SETTINGS.reasoning_allowance_tokens,
        reasoning_effort="low",
        plain_text=True,
    )


def test_the_summary_request_without_topic_goal_or_summary(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    rapporteur_row = make_agent(
        "The Rapporteur", role="", kind="rapporteur", model="summary-model", temperature=0.4
    )
    salon_row = make_salon(sally, topic="", goal="")
    events = [a_message(1, "Sally Fisher", "Words point at thoughts.")]

    request = build_summary_request(
        get_agent(rapporteur_row.id),
        get_salon(salon_row.id),
        (get_agent(sally.id),),
        events,
        SETTINGS,
    )

    system, user = request.messages
    assert system.content == SUMMARY_SYSTEM.format(max_words=400)
    assert user.content == "\n\n".join(
        [
            "\n".join(
                [
                    SUMMARY_SALON,
                    SUMMARY_NO_TOPIC,
                    SUMMARY_CAST.format(names="Sally Fisher (semiotician)"),
                ]
            ),
            "\n".join([SUMMARY_SO_FAR, SUMMARY_NONE_YET]),
            "\n".join([SUMMARY_PART, "#1 Sally Fisher: Words point at thoughts."]),
            SUMMARY_TURN.format(max_words=400),
        ]
    )
    assert request.model == "summary-model"
    assert request.reasoning_effort is None
    assert request.temperature == 0.4
    assert request.max_tokens == 600 + SETTINGS.reasoning_allowance_tokens
