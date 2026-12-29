"""The Salon stream's lines: each row in the app's own words, or none."""

from dataclasses import dataclass
from typing import Any

import pytest
from factories import T0

from causeurs.facts.enums import (
    AuthorKind,
    ChangeAuthor,
    ChangeKind,
    EventKind,
    LineGroup,
    LineKey,
    LineSource,
    Mode,
    PauseReason,
    Phase,
    Problem,
    SalonChange,
    SalonState,
    StreamKind,
)
from causeurs.facts.records import (
    ChangeFacts,
    LineContext,
    NameSpan,
    SalonEventFacts,
    StreamEntryFacts,
    StreamLine,
    TimedEntry,
    TimedEvent,
)
from causeurs.services.stream_lines import change_line, entry_line, event_line
from causeurs.texts.evolution import mark_words

NAMES = {1: "Hana Okafor", 2: "Carl Mendes", 3: "Jonas Berg", 9: "The Rapporteur"}
Row = TimedEvent | TimedEntry | ChangeFacts


def _context(
    *,
    authors: dict[int, str] | None = None,
    started_row_id: int | None = 1,
    previous_states: dict[int, SalonState | None] | None = None,
    salon_id: int = 3,
    salon_labels: dict[int, str] | None = None,
) -> LineContext:
    return LineContext(
        names=NAMES,
        authors={} if authors is None else authors,
        started_row_id=started_row_id,
        previous_states={} if previous_states is None else previous_states,
        salon_id=salon_id,
        salon_labels={} if salon_labels is None else salon_labels,
    )


def _event(row_id: int, kind: EventKind, data: dict[str, Any]) -> TimedEvent:
    return TimedEvent(
        row_id=row_id,
        created_at=T0,
        event=SalonEventFacts(seq=row_id, kind=kind, data=data),
    )


def _entry(
    row_id: int, kind: StreamKind, data: dict[str, Any], agent_id: int | None = None
) -> TimedEntry:
    return TimedEntry(
        row_id=row_id,
        entry=StreamEntryFacts(agent_id=agent_id, kind=kind, data=data, created_at=T0),
    )


def _change(  # noqa: PLR0913  # a test builder, one keyword per field it sets
    change_id: int,
    kind: ChangeKind,
    *,
    agent_id: int = 3,
    field: str = "",
    before: str | int | float | None = None,
    after: str | int | float | None = None,
    author: ChangeAuthor = ChangeAuthor.YOU,
    salon_id: int | None = 3,
) -> ChangeFacts:
    return ChangeFacts(
        id=change_id,
        agent_id=agent_id,
        kind=kind,
        field=field,
        before=before,
        after=after,
        snapshot={},
        author=author,
        salon_id=salon_id,
        reason="",
        created_at=T0,
    )


def _message(  # noqa: PLR0913  # a test builder, one keyword per field it sets
    *,
    author_id: int | None = 1,
    author_name: str = "Hana Okafor",
    author_kind: AuthorKind = AuthorKind.AGENT,
    text: str = "A message.",
    quote_seq: int | None = None,
    quote_author: str | None = None,
    quote_text: str | None = None,
    mention_ids: list[int] | None = None,
) -> dict[str, Any]:
    return {
        "seq": 1,
        "author_kind": author_kind.value,
        "author_id": author_id,
        "author_name": author_name,
        "text": text,
        "quote_seq": quote_seq,
        "quote_author": quote_author,
        "quote_text": quote_text,
        "mention_ids": [] if mention_ids is None else mention_ids,
        "beat": 1,
    }


def _chair_message(
    text: str = "A message.",
    mention_ids: list[int] | None = None,
    quote_seq: int | None = None,
    quote_author: str | None = None,
) -> dict[str, Any]:
    return _message(
        author_id=None,
        author_name="The Chair",
        author_kind=AuthorKind.CHAIR,
        text=text,
        quote_seq=quote_seq,
        quote_author=quote_author,
        mention_ids=mention_ids,
    )


def _reaction(
    *,
    message_author: str = "Hana Okafor",
    message_text: str = "A message.",
    author_id: int | None = None,
    author_name: str = "The Chair",
    emoji: str = "👍",
) -> dict[str, Any]:
    return {
        "message_seq": 1,
        "message_author": message_author,
        "message_text": message_text,
        "author_id": author_id,
        "author_name": author_name,
        "emoji": emoji,
    }


def _salon_change(change: SalonChange, value: str = "") -> dict[str, Any]:
    return {"change": change.value, "value": value}


@dataclass(frozen=True)
class _Case:
    row: Row
    context: LineContext
    text: str
    group: LineGroup


def _line(case: _Case) -> StreamLine | None:
    row = case.row
    if isinstance(row, TimedEvent):
        return event_line(row, case.context)
    if isinstance(row, TimedEntry):
        return entry_line(row, case.context)
    return change_line(row, case.context)


def _build_cases() -> dict[LineKey, list[_Case]]:
    elsewhere = _context(salon_id=3, salon_labels={7: "The triangle of meaning"})
    in_seven = _context(salon_id=7)
    moved = _context(authors={1: "Hana Okafor"})

    def c(
        row: Row,
        text: str,
        group: LineGroup,
        context: LineContext | None = None,
    ) -> _Case:
        return _Case(row, _context() if context is None else context, text, group)

    cases: dict[LineKey, list[_Case]] = {
        LineKey.SENT: [
            c(
                _event(1, EventKind.MESSAGE, _message()),
                "Hana Okafor sent a message.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.SENT_MENTIONING: [
            c(
                _event(1, EventKind.MESSAGE, _chair_message(mention_ids=[2])),
                "You sent a message, mentioning Carl Mendes.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.REPLIED: [
            c(
                _event(
                    1,
                    EventKind.MESSAGE,
                    _message(quote_seq=1, quote_author="Carl Mendes", quote_text="Earlier."),
                ),
                "Hana Okafor replied to Carl Mendes.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.REPLIED_MENTIONING: [
            c(
                _event(
                    1,
                    EventKind.MESSAGE,
                    _message(
                        quote_seq=1,
                        quote_author="The Chair",
                        quote_text="Earlier.",
                        mention_ids=[2, 3],
                    ),
                ),
                "Hana Okafor replied to you, mentioning Carl Mendes and Jonas Berg.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.REACTED: [
            c(
                _event(1, EventKind.REACTION, _reaction()),
                "You reacted to a message from Hana Okafor.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.WITHHELD: [
            c(
                _entry(
                    1, StreamKind.WITHHELD, {"text": "X.", "category": "hate", "after_seq": 1}, 2
                ),
                "A message from Carl Mendes was withheld (guardrail: hate).",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.GUARD_FAILED: [
            c(
                _entry(1, StreamKind.WITHHELD, {"text": "X.", "category": None, "after_seq": 1}, 2),
                "A message from Carl Mendes was withheld: the guard check failed.",
                LineGroup.MESSAGES,
            ),
            c(
                _entry(
                    1,
                    StreamKind.WITHHELD,
                    {"text": "X.", "category": None, "after_seq": 1, "why": "it was cut off"},
                    2,
                ),
                "A message from Carl Mendes was withheld, because the guard check failed: "
                "it was cut off.",
                LineGroup.MESSAGES,
            ),
        ],
        LineKey.TOO_LONG: [
            c(
                _entry(1, StreamKind.TOO_LONG, {"text": "X.", "tokens": 900, "limit": 300}, 3),
                "Jonas Berg skipped a turn: over the max length.",
                LineGroup.MESSAGES,
            ),
            c(
                _entry(
                    1,
                    StreamKind.TOO_LONG,
                    {"text": "X.", "tokens": 900, "limit": 300, "outburst": False},
                    3,
                ),
                "Jonas Berg skipped a turn: over the max length.",
                LineGroup.MESSAGES,
            ),
        ],
        LineKey.OUTBURST_TOO_LONG: [
            c(
                _entry(
                    1,
                    StreamKind.TOO_LONG,
                    {"text": "X.", "tokens": 900, "limit": 90, "outburst": True},
                    3,
                ),
                "Jonas Berg's outburst was not shown: over the outburst length.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.CALL_FAILED: [
            c(
                _entry(
                    1,
                    StreamKind.FAILED,
                    {"failure": "call", "outburst": False, "tokens": 400, "reasoning": 380},
                    3,
                ),
                "Jonas Berg skipped a turn: the model call failed.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.CUT_OFF: [
            c(
                _entry(
                    1,
                    StreamKind.FAILED,
                    {"failure": "cut_off", "outburst": False, "tokens": 400, "reasoning": 380},
                    3,
                ),
                "Jonas Berg skipped a turn: the reply was cut off at 400 tokens, "
                "380 of them reasoning.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.REPLY_INVALID: [
            c(
                _entry(
                    1,
                    StreamKind.FAILED,
                    {"failure": "invalid", "outburst": False, "tokens": 400, "reasoning": 380},
                    3,
                ),
                "Jonas Berg skipped a turn: the reply was not valid.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.OUTBURST_CALL_FAILED: [
            c(
                _entry(
                    1,
                    StreamKind.FAILED,
                    {"failure": "call", "outburst": True, "tokens": 400, "reasoning": 380},
                    3,
                ),
                "Jonas Berg's outburst was lost: the model call failed.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.OUTBURST_CUT_OFF: [
            c(
                _entry(
                    1,
                    StreamKind.FAILED,
                    {"failure": "cut_off", "outburst": True, "tokens": 400, "reasoning": 380},
                    3,
                ),
                "Jonas Berg's outburst was lost: the reply was cut off at 400 tokens, "
                "380 of them reasoning.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.OUTBURST_REPLY_INVALID: [
            c(
                _entry(
                    1,
                    StreamKind.FAILED,
                    {"failure": "invalid", "outburst": True, "tokens": 400, "reasoning": 380},
                    3,
                ),
                "Jonas Berg's outburst was lost: the reply was not valid.",
                LineGroup.MESSAGES,
            )
        ],
        LineKey.CAP_REACHED: [
            c(
                _entry(1, StreamKind.STATE, {"state": "spent"}, 2),
                "Carl Mendes reached their token cap.",
                LineGroup.STATES,
            )
        ],
        LineKey.RAISED_HAND: [
            c(
                _entry(1, StreamKind.HAND, {"raised": True}, 3),
                "Jonas Berg raised a hand.",
                LineGroup.STATES,
            )
        ],
        LineKey.DOZED: [
            c(_entry(1, StreamKind.DOZED, {}, 2), "Carl Mendes dozed off.", LineGroup.STATES)
        ],
        LineKey.WOKE: [
            c(
                _entry(1, StreamKind.WOKE, {"message_seq": 1}, 2),
                "Carl Mendes woke up.",
                LineGroup.STATES,
            )
        ],
        LineKey.CUT_IN: [
            c(
                _entry(1, StreamKind.INTERJECTED, {"beat": 2, "message_seq": 1}, 1),
                "Hana Okafor cut in.",
                LineGroup.STATES,
            )
        ],
        LineKey.BURST_OUT: [
            c(
                _entry(1, StreamKind.BURST_OUT, {"message_seq": 1, "beat": 2}, 3),
                "Jonas Berg burst out.",
                LineGroup.STATES,
            )
        ],
        LineKey.MOVED: [
            c(
                _entry(
                    1,
                    StreamKind.REPORT,
                    {
                        "message_seq": 1,
                        "relevance": 5,
                        "challenged": False,
                        "stance": "agree",
                        "thread": "answers",
                        "moved": True,
                        "tone": "calm",
                    },
                    2,
                ),
                "Carl Mendes was moved by a message from Hana Okafor.",
                LineGroup.STATES,
                moved,
            )
        ],
        LineKey.LEFT: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.CHAIR_LEFT)),
                "You left the salon.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.RETURNED: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.CHAIR_RETURNED)),
                "You came back.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.TOPIC: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.TOPIC, "Meaning")),
                "You changed the topic.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.TOPIC_CLEARED: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.TOPIC, "")),
                "You cleared the topic.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.GOAL: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.GOAL, "Clarity")),
                "You changed the goal.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.GOAL_CLEARED: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.GOAL, "")),
                "You cleared the goal.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.MODE: [
            c(
                _event(
                    1, EventKind.SALON_CHANGE, _salon_change(SalonChange.MODE, Mode.TOWN_HALL.value)
                ),
                "You changed the mode to Town hall.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.INVITED: [
            c(
                _event(
                    1,
                    EventKind.SALON_CHANGE,
                    _salon_change(SalonChange.INVITED, "Carl Mendes (historian)"),
                ),
                "You invited Carl Mendes.",
                LineGroup.CHANGES,
            ),
            c(
                _event(
                    1,
                    EventKind.SALON_CHANGE,
                    _salon_change(SalonChange.INVITED, "Carlo Mendes (historian)"),
                ),
                "You invited Carlo Mendes.",
                LineGroup.CHANGES,
            ),
        ],
        LineKey.SNOOZED: [
            c(
                _event(
                    1, EventKind.SALON_CHANGE, _salon_change(SalonChange.SNOOZED, "Carl Mendes")
                ),
                "You snoozed Carl Mendes.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.WOKEN: [
            c(
                _event(1, EventKind.SALON_CHANGE, _salon_change(SalonChange.WOKEN, "Carl Mendes")),
                "You woke Carl Mendes.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.FLOOR: [
            c(
                _entry(1, StreamKind.FLOOR, {"agent_id": 2}),
                "You gave the floor to Carl Mendes.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.TOKEN_CAP: [
            c(
                _entry(
                    1, StreamKind.LIMIT, {"limit": "token_cap", "before": 500000, "after": 600000}
                ),
                "You changed the token cap from 500,000 to 600,000.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.AGENT_LIMIT: [
            c(
                _entry(1, StreamKind.LIMIT, {"limit": "max_agents", "before": 4, "after": 6}),
                "You changed the agent limit from 4 to 6.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.CONVERSATION_LENGTH: [
            c(
                _entry(
                    1,
                    StreamKind.LIMIT,
                    {"limit": "conversation_max_tokens", "before": 3000, "after": 8000},
                ),
                "You changed the conversation length from 3,000 to 8,000.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.SUMMARY_LENGTH: [
            c(
                _entry(
                    1,
                    StreamKind.LIMIT,
                    {"limit": "summary_max_tokens", "before": 600, "after": 1000},
                ),
                "You changed the summary length from 600 to 1,000.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.AGENT_CHANGED: [
            c(
                _change(1, ChangeKind.CHANGED, field="politeness", before=6, after=4, salon_id=3),
                "You changed Jonas Berg's politeness from 6 to 4.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    1,
                    ChangeKind.CHANGED,
                    field="token_cap",
                    before=200_000,
                    after=300_000,
                    salon_id=3,
                ),
                "You changed Jonas Berg's token cap from 200,000 to 300,000.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    2,
                    ChangeKind.CHANGED,
                    field="reasoning_effort",
                    before="model_default",
                    after="high",
                    salon_id=3,
                ),
                "You changed Jonas Berg's reasoning effort from Model default to High.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    3,
                    ChangeKind.CHANGED,
                    field="takes_notes",
                    before=True,
                    after=False,
                    salon_id=3,
                ),
                "You changed Jonas Berg's take notes from on to off.",
                LineGroup.CHANGES,
            ),
            c(
                _change(4, ChangeKind.CHANGED, field="politeness", before=6, after=4, salon_id=7),
                "You changed Jonas Berg's politeness from 6 to 4.",
                LineGroup.CHANGES,
                in_seven,
            ),
        ],
        LineKey.AGENT_TEXT_CHANGED: [
            c(
                _change(
                    1,
                    ChangeKind.CHANGED,
                    field="positions",
                    before="Old.",
                    after="New.",
                    salon_id=3,
                ),
                "You changed Jonas Berg's positions.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    2,
                    ChangeKind.CHANGED,
                    field="memory",
                    before="Old.",
                    after="New.",
                    salon_id=3,
                ),
                "You changed Jonas Berg's memories.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    3,
                    ChangeKind.CHANGED,
                    field="memory_notes",
                    before="Old.",
                    after="New.",
                    salon_id=3,
                ),
                "You changed Jonas Berg's stored memories.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    4,
                    ChangeKind.CHANGED,
                    field="knowledge_notes",
                    before="Old.",
                    after="New.",
                    salon_id=3,
                ),
                "You changed Jonas Berg's stored knowledge.",
                LineGroup.CHANGES,
            ),
        ],
        LineKey.SELF_CHANGED: [
            c(
                _change(
                    1,
                    ChangeKind.CHANGED,
                    field="politeness",
                    before=5,
                    after=6,
                    author=ChangeAuthor.AGENT,
                    salon_id=3,
                ),
                "Jonas Berg changed their politeness from 5 to 6.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.SELF_TEXT_CHANGED: [
            c(
                _change(
                    1,
                    ChangeKind.CHANGED,
                    field="positions",
                    before="Old.",
                    after="New.",
                    author=ChangeAuthor.AGENT,
                    salon_id=3,
                ),
                "Jonas Berg changed their positions.",
                LineGroup.CHANGES,
            )
        ],
        LineKey.SELF_NOTED: [
            c(
                _change(
                    1,
                    ChangeKind.NOTED,
                    field="memory_notes",
                    after="A note.",
                    author=ChangeAuthor.AGENT,
                    salon_id=3,
                ),
                "Jonas Berg updated their stored memories.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    2,
                    ChangeKind.NOTED,
                    field="knowledge_notes",
                    after="A fact.",
                    author=ChangeAuthor.AGENT,
                    salon_id=3,
                ),
                "Jonas Berg updated their stored knowledge.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    3,
                    ChangeKind.TIDIED,
                    field="memory_notes",
                    before="Old.",
                    after="New.",
                    author=ChangeAuthor.AGENT,
                    salon_id=3,
                ),
                "Jonas Berg updated their stored memories.",
                LineGroup.CHANGES,
            ),
            c(
                _change(
                    4,
                    ChangeKind.TIDIED,
                    field="knowledge_notes",
                    before="Old.",
                    after="New.",
                    author=ChangeAuthor.AGENT,
                    salon_id=3,
                ),
                "Jonas Berg updated their stored knowledge.",
                LineGroup.CHANGES,
            ),
        ],
        LineKey.AGENT_RESET: [
            c(_change(1, ChangeKind.RESET, salon_id=3), "You reset Jonas Berg.", LineGroup.CHANGES)
        ],
        LineKey.AGENT_CHANGED_ELSEWHERE: [
            c(
                _change(1, ChangeKind.CHANGED, field="politeness", before=6, after=4, salon_id=7),
                "In The triangle of meaning, you changed Jonas Berg's politeness from 6 to 4.",
                LineGroup.CHANGES,
                elsewhere,
            )
        ],
        LineKey.AGENT_TEXT_CHANGED_ELSEWHERE: [
            c(
                _change(
                    1,
                    ChangeKind.CHANGED,
                    field="positions",
                    before="Old.",
                    after="New.",
                    salon_id=7,
                ),
                "In The triangle of meaning, you changed Jonas Berg's positions.",
                LineGroup.CHANGES,
                elsewhere,
            )
        ],
        LineKey.AGENT_RESET_ELSEWHERE: [
            c(
                _change(1, ChangeKind.RESET, salon_id=7),
                "In The triangle of meaning, you reset Jonas Berg.",
                LineGroup.CHANGES,
                elsewhere,
            )
        ],
        LineKey.STARTED: [
            c(
                _entry(1, StreamKind.SALON_STATE, {"state": "running"}),
                "You started the salon.",
                LineGroup.STATUS,
            )
        ],
        LineKey.STARTED_UNATTENDED: [
            c(
                _entry(1, StreamKind.SALON_STATE, {"state": "running_unattended"}),
                "You started the salon and left it to run on its own.",
                LineGroup.STATUS,
            )
        ],
        LineKey.RESUMED: [
            c(
                _entry(6, StreamKind.SALON_STATE, {"state": "running"}),
                "You resumed the salon.",
                LineGroup.STATUS,
                _context(started_row_id=5, previous_states={6: SalonState.PAUSED}),
            )
        ],
        LineKey.PAUSED: [
            c(
                _entry(
                    1,
                    StreamKind.SALON_STATE,
                    {"state": "paused", "reason": PauseReason.CHAIR.value},
                ),
                "You paused the salon.",
                LineGroup.STATUS,
            )
        ],
        LineKey.PAUSED_BECAUSE: [
            c(
                _entry(
                    1,
                    StreamKind.SALON_STATE,
                    {"state": "paused", "reason": PauseReason.SALON_CAP.value},
                ),
                "The salon paused: its token cap is reached.",
                LineGroup.STATUS,
            )
        ],
        LineKey.PAUSED_PLAIN: [
            c(
                _entry(1, StreamKind.SALON_STATE, {"state": "paused"}),
                "The salon paused.",
                LineGroup.STATUS,
            )
        ],
        LineKey.CLOSED: [
            c(
                _entry(1, StreamKind.SALON_STATE, {"state": "closed"}),
                "You closed the salon.",
                LineGroup.STATUS,
            )
        ],
        LineKey.PHASE: [
            c(
                _entry(1, StreamKind.PHASE, {"phase": Phase.DEBATE.value, "message_seq": 1}),
                "The salon moved to Debate.",
                LineGroup.STATUS,
            )
        ],
        LineKey.PROBLEM_BEGAN: [
            c(
                _entry(
                    1,
                    StreamKind.PROBLEM,
                    {"problem": Problem.CIRCLING.value, "began": True, "message_seq": 1},
                ),
                "The salon is circling.",
                LineGroup.STATUS,
            )
        ],
        LineKey.PROBLEM_ENDED: [
            c(
                _entry(
                    1,
                    StreamKind.PROBLEM,
                    {"problem": Problem.CIRCLING.value, "began": False, "message_seq": 1},
                ),
                "The salon is no longer circling.",
                LineGroup.STATUS,
            )
        ],
        LineKey.REMARKED: [
            c(
                _entry(
                    1,
                    StreamKind.REMARK,
                    {
                        "problem": Problem.EARLY_AGREEMENT.value,
                        "episode_start": 1,
                        "message_seq": 2,
                    },
                ),
                "The Rapporteur remarked on early agreement.",
                LineGroup.STATUS,
            )
        ],
        LineKey.REMARKED_MIDPOINT: [
            c(
                _entry(
                    1, StreamKind.REMARK, {"problem": None, "episode_start": 1, "message_seq": 2}
                ),
                "The Rapporteur remarked on the halfway point.",
                LineGroup.STATUS,
            )
        ],
        LineKey.SUMMARIZED: [
            c(
                _entry(1, StreamKind.SUMMARY, {"step": "written", "upto_seq": 4}),
                "The Rapporteur summed up the earlier conversation.",
                LineGroup.STATUS,
            )
        ],
        LineKey.SUMMARY_WITHHELD: [
            c(
                _entry(1, StreamKind.SUMMARY, {"step": "withheld", "upto_seq": 4}),
                "The Rapporteur's summary was withheld by a guardrail.",
                LineGroup.STATUS,
            )
        ],
        LineKey.SUMMARY_LOST: [
            c(
                _entry(1, StreamKind.SUMMARY, {"step": "failed", "upto_seq": 4}),
                "The Rapporteur's summary was lost.",
                LineGroup.STATUS,
            )
        ],
    }
    return cases


CASES = _build_cases()


@pytest.mark.parametrize("key", list(LineKey))
def test_every_line_as_worded(key: LineKey) -> None:
    assert key in CASES
    for case in CASES[key]:
        line = _line(case)
        assert line is not None
        assert line.key is key
        assert line.text == case.text
        assert line.group is case.group


def test_names_are_marked() -> None:
    replied = _line(CASES[LineKey.REPLIED_MENTIONING][0])
    assert replied is not None
    assert replied.text == "Hana Okafor replied to you, mentioning Carl Mendes and Jonas Berg."
    assert replied.names == (NameSpan(0, 11, 1), NameSpan(39, 50, 2), NameSpan(55, 65, 3))
    you_at = replied.text.index("you")
    assert all(not (span.start <= you_at < span.end) for span in replied.names)

    invited = _line(CASES[LineKey.INVITED][0])
    assert invited is not None
    assert invited.names == (NameSpan(12, 23, 2),)


def test_no_line_carries_what_was_written() -> None:
    secret = "SECRET-7"
    rows: list[Row] = [
        _event(0, EventKind.MESSAGE, _message(text=secret)),
        _event(
            1,
            EventKind.MESSAGE,
            _message(text=secret, quote_seq=1, quote_author="Carl Mendes", quote_text=secret),
        ),
        _event(2, EventKind.REACTION, _reaction(message_text=secret, emoji=secret)),
        _entry(3, StreamKind.WITHHELD, {"text": secret, "category": "hate", "after_seq": 1}, 2),
        _entry(4, StreamKind.TOO_LONG, {"text": secret, "tokens": 900, "limit": 300}, 3),
        _entry(5, StreamKind.REASONING, {"text": secret}, 2),
        _event(6, EventKind.SALON_CHANGE, _salon_change(SalonChange.TOPIC, secret)),
        _event(7, EventKind.SALON_CHANGE, _salon_change(SalonChange.GOAL, secret)),
        _event(
            8, EventKind.SALON_CHANGE, _salon_change(SalonChange.INVITED, f"Carl Mendes ({secret})")
        ),
        _event(
            10,
            EventKind.SALON_CHANGE,
            _salon_change(SalonChange.INVITED, f"Carlo Mendes ({secret})"),
        ),
        _change(
            9,
            ChangeKind.CHANGED,
            field="positions",
            before=secret,
            after=f"{secret} too",
            salon_id=3,
        ),
        _change(
            10,
            ChangeKind.CHANGED,
            field="positions",
            before=secret,
            after=f"{secret} too",
            author=ChangeAuthor.AGENT,
            salon_id=3,
        ),
        _change(
            11,
            ChangeKind.NOTED,
            field="memory_notes",
            after=secret,
            author=ChangeAuthor.AGENT,
            salon_id=3,
        ),
        _change(
            12,
            ChangeKind.TIDIED,
            field="knowledge_notes",
            before=secret,
            after=f"{secret} too",
            author=ChangeAuthor.AGENT,
            salon_id=3,
        ),
    ]
    context = _context(authors={1: "Hana Okafor"})
    for row in rows:
        if isinstance(row, TimedEvent):
            line = event_line(row, context)
        elif isinstance(row, TimedEntry):
            line = entry_line(row, context)
        else:
            line = change_line(row, context)
        if line is not None:
            assert secret not in line.text


@pytest.mark.parametrize(
    ("row", "context"),
    [
        (
            _event(
                1,
                EventKind.MESSAGE,
                _message(
                    author_id=9, author_name="The Rapporteur", author_kind=AuthorKind.RAPPORTEUR
                ),
            ),
            _context(),
        ),
        (_entry(2, StreamKind.REASONING, {"text": "Thought."}, 2), _context()),
        (_entry(3, StreamKind.NO_REPORT, {"message_seqs": [1], "reported_on": []}, 2), _context()),
        (_entry(4, StreamKind.REASONING_REFUSED, {"model": "test-model"}, 2), _context()),
        (_entry(5, StreamKind.STATE, {"state": "composing"}, 2), _context()),
        (_entry(6, StreamKind.STATE, {"state": "listening"}, 2), _context()),
        (_entry(7, StreamKind.STATE, {"state": "dozing"}, 2), _context()),
        (_entry(8, StreamKind.STATE, {"state": "sharpening_ears"}, 2), _context()),
        (_entry(9, StreamKind.HAND, {"raised": False}, 2), _context()),
        (_entry(10, StreamKind.FLOOR, {"agent_id": None}), _context()),
        (
            _entry(
                11,
                StreamKind.REPORT,
                {
                    "message_seq": 1,
                    "relevance": 3,
                    "challenged": False,
                    "stance": "neither",
                    "thread": "ignores",
                    "moved": False,
                    "tone": "calm",
                },
                2,
            ),
            _context(authors={1: "Hana Okafor"}),
        ),
        (
            _entry(12, StreamKind.SALON_STATE, {"state": "running"}, None),
            _context(started_row_id=11, previous_states={12: SalonState.RUNNING_UNATTENDED}),
        ),
        (
            _entry(13, StreamKind.SALON_STATE, {"state": "running_unattended"}, None),
            _context(started_row_id=11, previous_states={13: SalonState.RUNNING}),
        ),
        (_change(14, ChangeKind.CREATED, salon_id=3), _context()),
        (
            _change(
                15,
                ChangeKind.CHANGED,
                field="politeness",
                before=6,
                after=4,
                author=ChangeAuthor.AGENT,
                salon_id=7,
            ),
            _context(),
        ),
        (
            _change(
                16,
                ChangeKind.NOTED,
                field="memory_notes",
                after="A note.",
                author=ChangeAuthor.AGENT,
                salon_id=7,
            ),
            _context(),
        ),
        (
            _change(
                17,
                ChangeKind.TIDIED,
                field="knowledge_notes",
                before="Old.",
                after="New.",
                author=ChangeAuthor.AGENT,
                salon_id=7,
            ),
            _context(),
        ),
    ],
)
def test_what_is_left_out(row: Row, context: LineContext) -> None:
    if isinstance(row, TimedEvent):
        assert event_line(row, context) is None
    elif isinstance(row, TimedEntry):
        assert entry_line(row, context) is None
    else:
        assert change_line(row, context) is None


def test_the_mark_words_for_each_kind() -> None:
    assert (
        mark_words(
            _change(
                1,
                ChangeKind.CHANGED,
                field="politeness",
                before=5,
                after=6,
                author=ChangeAuthor.AGENT,
            )
        )
        == "Politeness 5 to 6"
    )
    assert (
        mark_words(_change(2, ChangeKind.CHANGED, field="positions", author=ChangeAuthor.AGENT))
        == "Changed a position"
    )
    assert (
        mark_words(_change(3, ChangeKind.CHANGED, field="motivation", author=ChangeAuthor.AGENT))
        == "Changed their motivation"
    )
    assert (
        mark_words(_change(4, ChangeKind.CHANGED, field="assumptions", author=ChangeAuthor.AGENT))
        == "Changed an assumption"
    )
    assert (
        mark_words(
            _change(
                5,
                ChangeKind.NOTED,
                field="memory_notes",
                after="A note.",
                author=ChangeAuthor.AGENT,
            )
        )
        == "Took a note"
    )
    assert (
        mark_words(
            _change(
                6,
                ChangeKind.TIDIED,
                field="memory_notes",
                before="A.",
                after="B.",
                author=ChangeAuthor.AGENT,
            )
        )
        == "Tidied their notes"
    )


def test_the_salon_starts_once() -> None:
    context = _context(started_row_id=5, previous_states={5: None, 6: SalonState.PAUSED})
    first = entry_line(_entry(5, StreamKind.SALON_STATE, {"state": "running"}), context)
    second = entry_line(_entry(6, StreamKind.SALON_STATE, {"state": "running"}), context)
    assert first is not None
    assert first.key is LineKey.STARTED
    assert first.cursor == first.cursor.__class__(at=T0, source=LineSource.ENTRY, row_id=5)
    assert second is not None
    assert second.key is LineKey.RESUMED
    assert second.cursor.row_id == 6

    unattended = entry_line(
        _entry(5, StreamKind.SALON_STATE, {"state": "running_unattended"}),
        _context(started_row_id=5, previous_states={5: None}),
    )
    assert unattended is not None
    assert unattended.key is LineKey.STARTED_UNATTENDED
    after = entry_line(
        _entry(6, StreamKind.SALON_STATE, {"state": "running"}),
        _context(started_row_id=5, previous_states={6: SalonState.RUNNING_UNATTENDED}),
    )
    assert after is None
