"""The structured reply: schema, validation and the repair attempt."""

import pytest
from fakes import FakeModelClient
from rigs import NO_CAP

from causeurs.engine.reply import RepairBudget, UsageNumbers, get_reply
from causeurs.facts.chat import ChatMessage, ChatRequest, ChatResult
from causeurs.facts.enums import Stance, Thread, Tone
from causeurs.llm.client import ModelCallError
from causeurs.prompts.reply import NoteItem, ReplyError, folded, parse_reply
from causeurs.prompts.tokens import reservation
from causeurs.texts.prompt import REPAIR_TEXT

REQUEST = ChatRequest(
    model="m", messages=(ChatMessage("system", "s"), ChatMessage("user", "u")),
    temperature=0.8, max_tokens=600,
)  # fmt: skip


class Ledger:
    """A repair budget that records what it was asked to reserve and release."""

    def __init__(self, fits: bool) -> None:
        self.fits = fits
        self.reserved: list[int] = []
        self.released: list[int] = []

    def reserve(self, amount: int) -> bool:
        self.reserved.append(amount)
        return self.fits

    def release(self, amount: int) -> None:
        self.released.append(amount)

    def budget(self) -> RepairBudget:
        return RepairBudget(self.reserve, self.release)


def test_folded_text_ignores_case_and_space() -> None:
    assert folded(" Agree ") == "agree"
    assert folded(None) is None
    assert folded(3) == 3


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


def test_null_reports_are_empty() -> None:
    assert parse_reply('{"reports": null}').reports == []


def test_reports_are_parsed_ignoring_case() -> None:
    reply = parse_reply(
        '{"reports": [{"message": 3, "relevance": 7, "challenged": true, "stance": "Disagree",'
        ' "thread": " FORKS ", "moved": false, "tone": "Sharp"}]}'
    )

    report = reply.reports[0]
    assert (report.message, report.relevance, report.challenged) == (3, 7, True)
    assert (report.stance, report.thread, report.moved, report.tone) == (
        Stance.DISAGREE,
        Thread.FORKS,
        False,
        Tone.SHARP,
    )


def test_a_relevance_above_10_is_a_reply_error() -> None:
    with pytest.raises(ReplyError, match="relevance"):
        parse_reply(
            '{"reports": [{"message": 3, "relevance": 11, "challenged": false,'
            ' "stance": "agree", "thread": "answers", "moved": false, "tone": "calm"}]}'
        )


def test_a_report_missing_a_field_is_a_reply_error() -> None:
    with pytest.raises(ReplyError, match="tone"):
        parse_reply(
            '{"reports": [{"message": 3, "relevance": 7, "challenged": false,'
            ' "stance": "agree", "thread": "answers", "moved": false}]}'
        )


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
    client = FakeModelClient(['{"message": "Hi"}'], cached_tokens=7)

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reply is not None
    assert outcome.reply.message == "Hi"
    assert outcome.usage == UsageNumbers(100, 7, 20)
    assert outcome.failure is None
    assert outcome.detail is None
    assert outcome.reasoning_text == ""
    assert len(client.requests) == 1


async def test_an_invalid_reply_gets_one_repair_attempt() -> None:
    client = FakeModelClient(["not json", '{"message": "Fixed"}'])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reply is not None
    assert outcome.reply.message == "Fixed"
    assert outcome.usage == UsageNumbers(200, 0, 40)
    repair = client.requests[1]
    assert repair.messages[:2] == REQUEST.messages
    assert repair.messages[2] == ChatMessage("assistant", "not json")
    assert repair.messages[3].role == "user"
    assert repair.messages[3].content.startswith(
        "Your reply was not a valid JSON object of the required shape (Invalid JSON"
    )
    assert repair.messages[3].content.endswith("Reply again with only the JSON object.")
    assert REPAIR_TEXT.endswith("Reply again with only the JSON object.")


async def test_the_repairs_tokens_and_cached_tokens_add_up() -> None:
    client = FakeModelClient(
        [
            ChatResult("not json", 100, 20, cached_tokens=5),
            ChatResult('{"message": "Fixed"}', 30, 4, cached_tokens=3),
        ]
    )

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.usage == UsageNumbers(130, 8, 24)


async def test_the_reasoning_texts_of_both_calls_are_kept() -> None:
    client = FakeModelClient(
        [
            ChatResult("not json", 100, 20, reasoning_text="first thoughts"),
            ChatResult('{"message": "Fixed"}', 100, 20, reasoning_text="second thoughts"),
        ]
    )

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reasoning_text == "first thoughts\n\nsecond thoughts"


async def test_empty_reasoning_texts_are_left_out() -> None:
    client = FakeModelClient(
        [
            ChatResult("not json", 100, 20),
            ChatResult('{"message": "Fixed"}', 100, 20, reasoning_text="second thoughts"),
        ]
    )

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reasoning_text == "second thoughts"


async def test_a_second_invalid_reply_fails_the_turn() -> None:
    client = FakeModelClient(["not json", "still not json"])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reply is None
    assert outcome.failure == "invalid"
    assert outcome.detail is not None
    assert outcome.detail.startswith("Invalid JSON")
    assert outcome.usage == UsageNumbers(200, 0, 40)
    assert len(client.requests) == 2


async def test_a_failed_call_fails_the_turn_without_tokens() -> None:
    client = FakeModelClient([ModelCallError("timed out")])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reply is None
    assert outcome.failure == "call"
    assert outcome.detail == "timed out"
    assert outcome.usage == UsageNumbers(0, 0, 0)


async def test_a_failed_repair_call_keeps_the_first_calls_tokens() -> None:
    client = FakeModelClient(["not json", ModelCallError("HTTP 500")])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.failure == "call"
    assert outcome.usage == UsageNumbers(100, 0, 20)


async def test_a_cut_off_reply_is_not_repaired() -> None:
    client = FakeModelClient(
        [ChatResult('{"message": "Half', 100, 400, reasoning_tokens=380, finish_reason="length")]
    )

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.reply is None
    assert outcome.failure == "cut_off"
    assert outcome.usage == UsageNumbers(100, 0, 400, 380)
    assert len(client.requests) == 1


async def test_an_empty_reply_fails_the_call_with_its_tokens() -> None:
    client = FakeModelClient([ChatResult("", 100, 30, finish_reason="stop")])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.failure == "call"
    assert outcome.detail == "an empty reply, finish reason: stop"
    assert outcome.usage == UsageNumbers(100, 0, 30)


async def test_a_budget_error_is_its_own_failure() -> None:
    client = FakeModelClient([ModelCallError("HTTP 402 (budget)", budget=True)])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.failure == "budget"
    assert outcome.detail == "HTTP 402 (budget)"


async def test_a_cut_off_repair_is_cut_off() -> None:
    client = FakeModelClient(
        [
            "not json",
            ChatResult('{"message": "Half', 100, 400, finish_reason="length"),
        ]
    )

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.failure == "cut_off"
    assert outcome.usage == UsageNumbers(200, 0, 420)


async def test_a_refused_effort_is_passed_on() -> None:
    client = FakeModelClient([ChatResult('{"message": "Hi"}', 100, 20, refused_effort="high")])

    outcome = await get_reply(client, REQUEST, NO_CAP)

    assert outcome.refused_effort == "high"


async def test_a_repair_reserves_its_tokens_and_releases_them() -> None:
    client = FakeModelClient(["not json", '{"message": "Fixed"}'])
    ledger = Ledger(fits=True)

    outcome = await get_reply(client, REQUEST, ledger.budget())

    assert outcome.reply is not None
    assert outcome.reply.message == "Fixed"
    assert ledger.reserved == ledger.released == [reservation(client.requests[1])]


async def test_a_repair_that_does_not_fit_is_not_made() -> None:
    client = FakeModelClient(["not json", '{"message": "Fixed"}'])
    ledger = Ledger(fits=False)

    outcome = await get_reply(client, REQUEST, ledger.budget())

    assert len(client.requests) == 1
    assert outcome.reply is None
    assert outcome.failure == "invalid"
    assert outcome.detail is not None
    assert outcome.detail.startswith("Invalid JSON")
    assert outcome.usage == UsageNumbers(100, 0, 20)
    assert ledger.released == []


async def test_a_failed_repair_call_releases_its_tokens() -> None:
    client = FakeModelClient(["not json", ModelCallError("timed out")])
    ledger = Ledger(fits=True)

    outcome = await get_reply(client, REQUEST, ledger.budget())

    assert outcome.failure == "call"
    assert ledger.released == ledger.reserved
    assert len(ledger.reserved) == 1


async def test_a_reply_that_parses_reserves_nothing() -> None:
    client = FakeModelClient(['{"message": "Hi"}'])
    ledger = Ledger(fits=True)

    await get_reply(client, REQUEST, ledger.budget())

    assert ledger.reserved == []


def test_a_change_is_parsed_and_its_parts_folded() -> None:
    reply = parse_reply(
        '{"change": {"field": " Positions ", "old": null, "new": 6, "reason": 12, "moved_by": 3}}'
    )

    change = reply.change
    assert change is not None
    assert (change.field, change.old, change.new, change.reason, change.moved_by) == (
        "positions",
        "",
        "6",
        "12",
        3,
    )


def test_a_note_and_a_change_are_optional_and_a_blank_note_is_none() -> None:
    for blank in ("null", '{"kind": "memory", "text": "  "}', '{"kind": null, "text": null}', "{}"):
        reply = parse_reply(f'{{"note": {blank}, "change": null}}')
        assert (reply.note, reply.change) == (None, None)

    trimmed = parse_reply('{"note": {"kind": " Memory", "text": "  Tom doubted it.  "}}').note
    assert trimmed == NoteItem(kind="memory", text="Tom doubted it.")
    with pytest.raises(ReplyError, match=r"note\.kind"):
        parse_reply('{"note": {"kind": "gossip", "text": "Tom doubted it."}}')


def test_a_change_without_a_field_is_a_reply_error() -> None:
    with pytest.raises(ReplyError, match="field"):
        parse_reply('{"change": {"new": "A new line.", "reason": "It moved me."}}')
