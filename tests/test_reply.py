"""The structured reply: schema, validation and the repair attempt."""

import pytest
from fakes import FakeModelClient

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.llm.client import ModelCallError
from causeurs.prompts.reply import REPAIR_TEXT, ReplyError, parse_reply
from causeurs.reply import get_reply

REQUEST = ChatRequest(
    model="m", messages=(ChatMessage("system", "s"), ChatMessage("user", "u")),
    temperature=0.8, max_tokens=600,
)  # fmt: skip


def test_parses_every_field() -> None:
    reply = parse_reply(
        '{"message": "I disagree.", "quote": 3, "mentions": ["Tom Berg"],'
        ' "reactions": [{"message": 2, "emoji": "👍"}], "hand": "down"}'
    )

    assert reply.message == "I disagree."
    assert reply.quote == 3
    assert reply.mentions == ["Tom Berg"]
    assert [(r.message, r.emoji) for r in reply.reactions] == [(2, "👍")]
    assert reply.hand == "down"


def test_every_field_is_optional() -> None:
    reply = parse_reply("{}")

    assert reply.message is None
    assert reply.quote is None
    assert reply.mentions == []
    assert reply.reactions == []
    assert reply.hand is None


def test_a_blank_message_is_silence_and_text_is_trimmed() -> None:
    assert parse_reply('{"message": "   "}').message is None
    assert parse_reply('{"message": "  Yes.  "}').message == "Yes."


def test_forgiving_about_null_lists_hand_case_and_extra_fields() -> None:
    reply = parse_reply('{"mentions": null, "reactions": null, "hand": " Up ", "mood": "x"}')

    assert reply.mentions == []
    assert reply.reactions == []
    assert reply.hand == "up"


def test_strips_a_code_fence() -> None:
    assert parse_reply('```json\n{"message": "Hi"}\n```').message == "Hi"


def test_ignores_prose_around_the_object() -> None:
    assert parse_reply('Here is my reply: {"message": "Hi"} Thanks.').message == "Hi"


def test_not_json_is_a_reply_error() -> None:
    with pytest.raises(ReplyError, match="Invalid JSON"):
        parse_reply("I would rather not.")


def test_a_wrong_field_is_a_reply_error_naming_the_field() -> None:
    with pytest.raises(ReplyError, match="hand: Input should be 'up' or 'down'"):
        parse_reply('{"hand": "sideways"}')


async def test_a_valid_reply_needs_one_call() -> None:
    client = FakeModelClient(['{"message": "Hi"}'])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is not None
    assert outcome.reply.message == "Hi"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (100, 20)
    assert outcome.failure is None
    assert outcome.detail is None
    assert len(client.requests) == 1


async def test_an_invalid_reply_gets_one_repair_attempt() -> None:
    client = FakeModelClient(["not json", '{"message": "Fixed"}'])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is not None
    assert outcome.reply.message == "Fixed"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (200, 40)
    repair = client.requests[1]
    assert repair.messages[:2] == REQUEST.messages
    assert repair.messages[2] == ChatMessage("assistant", "not json")
    assert repair.messages[3].role == "user"
    assert repair.messages[3].content.startswith(
        "Your reply was not a valid JSON object of the required shape (Invalid JSON"
    )
    assert repair.messages[3].content.endswith("Reply again with only the JSON object.")
    assert REPAIR_TEXT.endswith("Reply again with only the JSON object.")


async def test_a_second_invalid_reply_fails_the_turn() -> None:
    client = FakeModelClient(["not json", "still not json"])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is None
    assert outcome.failure == "invalid"
    assert outcome.detail is not None
    assert outcome.detail.startswith("Invalid JSON")
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (200, 40)
    assert len(client.requests) == 2


async def test_a_failed_call_fails_the_turn_without_tokens() -> None:
    client = FakeModelClient([ModelCallError("timed out")])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is None
    assert outcome.failure == "call"
    assert outcome.detail == "timed out"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (0, 0)


async def test_a_failed_repair_call_keeps_the_first_calls_tokens() -> None:
    client = FakeModelClient(["not json", ModelCallError("HTTP 500")])

    outcome = await get_reply(client, REQUEST)

    assert outcome.failure == "call"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (100, 20)
