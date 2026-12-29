"""The rules of change: what an agent may change, what is the user's, and what is new."""

from datetime import UTC, datetime
from typing import Any

import pytest

from causeurs.facts.enums import (
    AgentKind,
    ChangeAuthor,
    ChangeKind,
    ChangeRefusal,
    Hue,
    ReasoningEffort,
)
from causeurs.facts.records import (
    AgentFacts,
    AgentProfile,
    Cause,
    ChangeFacts,
    FieldChange,
    FieldValue,
    SelfChange,
)
from causeurs.rules.evolution import (
    EvolutionSettings,
    Standing,
    Wish,
    before_news,
    judge,
    news,
    self_changes,
    with_note,
    yours,
)

SETTINGS = EvolutionSettings()
AT = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def make_agent(
    positions: str = "",
    motivation: str = "",
    assumptions: str = "",
    memory_notes: str = "",
    knowledge_notes: str = "",
    **traits: Any,
) -> AgentFacts:
    profile = AgentProfile(
        positions=positions,
        motivation=motivation,
        assumptions=assumptions,
        **traits,
    )
    return AgentFacts(
        id=1,
        name="Nina",
        profile=profile,
        model="m",
        temperature=0.8,
        max_tokens=300,
        reasoning_effort=ReasoningEffort.MODEL_DEFAULT,
        token_cap=100_000,
        kind=AgentKind.MEMBER,
        hue=Hue.ROSE,
        memory_notes=memory_notes,
        knowledge_notes=knowledge_notes,
    )


def record(  # noqa: PLR0913  # a test builder, one keyword per field it sets
    id: int,
    kind: ChangeKind,
    *,
    field: str = "",
    before: FieldValue | None = None,
    after: FieldValue | None = None,
    author: ChangeAuthor = ChangeAuthor.AGENT,
    snapshot: dict[str, FieldValue] | None = None,
    reason: str = "",
    moved_by_seq: int | None = None,
    moved_by: str = "",
) -> ChangeFacts:
    return ChangeFacts(
        id=id,
        agent_id=1,
        kind=kind,
        field=field,
        before=before,
        after=after,
        snapshot=snapshot or {},
        author=author,
        salon_id=None,
        reason=reason,
        created_at=AT,
        moved_by_seq=moved_by_seq,
        moved_by=moved_by,
    )


def trait_standing(
    now: int = 5,
    yours: int | None = None,
    messages_since: int | None = None,
) -> Standing:
    return Standing(
        now=now,
        yours=now if yours is None else yours,
        moved=False,
        messages_since=messages_since,
    )


def test_a_trait_moves_within_its_limits() -> None:
    def wish(new: str) -> Wish:
        return Wish("politeness", "", new, "the talk")

    assert judge(wish("6"), trait_standing(), SETTINGS) == FieldChange("politeness", 5, 6)
    assert judge(wish("7"), trait_standing(), SETTINGS) is ChangeRefusal.TOO_FAR_AT_ONCE
    assert judge(wish("9"), trait_standing(now=8, yours=5), SETTINGS) is ChangeRefusal.OUT_OF_REACH
    assert judge(wish("7"), trait_standing(now=8, yours=5), SETTINGS) == FieldChange(
        "politeness", 8, 7
    )
    assert judge(wish("6"), trait_standing(messages_since=9), SETTINGS) is ChangeRefusal.TOO_SOON
    assert judge(wish("6"), trait_standing(messages_since=10), SETTINGS) == FieldChange(
        "politeness", 5, 6
    )
    assert judge(wish("six"), trait_standing(), SETTINGS) is ChangeRefusal.NOT_A_NUMBER
    assert judge(wish("5"), trait_standing(), SETTINGS) is ChangeRefusal.NOTHING_NEW
    assert judge(wish("11"), trait_standing(now=10), SETTINGS) is ChangeRefusal.OUT_OF_REACH


def test_a_trait_out_of_reach_may_only_come_back() -> None:
    def wish(new: str) -> Wish:
        return Wish("politeness", "", new, "the talk")

    beyond = trait_standing(now=9, yours=5)
    assert judge(wish("8"), beyond, SETTINGS) == FieldChange("politeness", 9, 8)
    assert judge(wish("10"), beyond, SETTINGS) is ChangeRefusal.OUT_OF_REACH
    assert judge(wish("4"), beyond, EvolutionSettings(trait_step=5)) == FieldChange(
        "politeness", 9, 4
    )
    assert judge(wish("9"), trait_standing(now=10, yours=5), SETTINGS) == FieldChange(
        "politeness", 10, 9
    )


def test_one_line_changes_and_the_rest_stays() -> None:
    text = "- Definitions come first.\n- Use matters."
    standing = Standing(now=text, yours=text, moved=True, messages_since=None)

    def change(old: str, new: str, now: str = text) -> FieldChange | ChangeRefusal:
        return judge(
            Wish("positions", old, new, "why"),
            Standing(now=now, yours=now, moved=True, messages_since=None),
            SETTINGS,
        )

    assert change("definitions  come first.", "Use comes first.") == FieldChange(
        "positions", text, "- Use comes first.\n- Use matters."
    )
    assert change("- Use matters.", "") == FieldChange(
        "positions", text, "- Definitions come first."
    )
    assert change("", "New.") == FieldChange(
        "positions", text, "- Definitions come first.\n- Use matters.\n- New."
    )
    plain = "Definitions come first.\nUse matters."
    assert change("", "New.", plain) == FieldChange(
        "positions", plain, "Definitions come first.\nUse matters.\nNew."
    )
    spaced = "- Definitions come first.\n-  Use   matters."
    assert change("definitions come first.", "Use comes first.", spaced) == FieldChange(
        "positions", spaced, "- Use comes first.\n-  Use   matters."
    )
    assert standing.now == text


def test_a_view_is_refused() -> None:
    positions = "- Definitions come first.\n- Use matters."
    moved = Standing(now=positions, yours=positions, moved=True, messages_since=None)

    for field in ("knowledge", "memory", "name", "role"):
        assert (
            judge(Wish(field, "", "Anything.", "why"), moved, SETTINGS)
            is ChangeRefusal.UNKNOWN_FIELD
        )
    assert (
        judge(Wish("positions", "Use matters.", "Use counts.", ""), moved, SETTINGS)
        is ChangeRefusal.NO_REASON
    )
    assert (
        judge(
            Wish("positions", "Use matters.", "Use counts.", "why"),
            Standing(now=positions, yours=positions, moved=False, messages_since=None),
            SETTINGS,
        )
        is ChangeRefusal.NO_MESSAGE
    )
    assert (
        judge(Wish("positions", "No such line.", "Use counts.", "why"), moved, SETTINGS)
        is ChangeRefusal.NO_SUCH_LINE
    )
    assert (
        judge(Wish("positions", "", "Use matters.", "why"), moved, SETTINGS)
        is ChangeRefusal.NOTHING_NEW
    )
    motivation = Standing(now="Why I speak.", yours="Why I speak.", moved=True, messages_since=None)
    assert (
        judge(Wish("motivation", "", "", "why"), motivation, SETTINGS) is ChangeRefusal.NOTHING_NEW
    )
    long_text = "x" * 1_300
    assert judge(Wish("positions", "", long_text, "why"), moved, SETTINGS) is ChangeRefusal.TOO_LONG
    assert (
        judge(Wish("positions", "Use matters.", "Use counts.", long_text), moved, SETTINGS)
        is ChangeRefusal.TOO_LONG
    )
    assert (
        judge(Wish("politeness", "", "6", long_text), trait_standing(), SETTINGS)
        is ChangeRefusal.TOO_LONG
    )


def test_a_text_over_its_length_may_only_shrink() -> None:
    first = "- " + "a" * 798
    second = "- " + "b" * 798
    text = f"{first}\n{second}"
    standing = Standing(now=text, yours=text, moved=True, messages_since=None)

    shorter = judge(Wish("positions", "a" * 798, "short", "why"), standing, SETTINGS)
    assert shorter == FieldChange("positions", text, f"- short\n{second}")
    longer = judge(Wish("positions", "b" * 798, "c" * 900, "why"), standing, SETTINGS)
    assert longer is ChangeRefusal.TOO_LONG


def test_yours_is_the_users_last_word() -> None:
    created = record(
        1,
        ChangeKind.CREATED,
        author=ChangeAuthor.YOU,
        snapshot={"positions": "A"},
    )
    agent = record(
        2,
        ChangeKind.CHANGED,
        field="positions",
        before="A",
        after="B",
        author=ChangeAuthor.AGENT,
    )
    user = record(
        3,
        ChangeKind.CHANGED,
        field="positions",
        before="B",
        after="C",
        author=ChangeAuthor.YOU,
    )
    agent_again = record(
        4,
        ChangeKind.CHANGED,
        field="positions",
        before="C",
        after="D",
        author=ChangeAuthor.AGENT,
    )
    records = [agent_again, user, agent, created]

    assert yours(records, "positions") == "C"
    reset = record(
        5,
        ChangeKind.RESET,
        author=ChangeAuthor.YOU,
        snapshot={"positions": "E"},
    )
    assert yours([reset, *records], "positions") == "E"


def test_what_is_new_stops_at_a_user_or_a_tidying() -> None:
    before = make_agent(memory_notes="", knowledge_notes="", politeness=5)
    after = make_agent(
        memory_notes=with_note(with_note("", "first"), "second"),
        knowledge_notes=with_note("", "fact"),
        politeness=7,
    )
    noted_first = record(11, ChangeKind.NOTED, field="memory_notes", after="first")
    noted_second = record(12, ChangeKind.NOTED, field="memory_notes", after="second")
    noted_knowledge = record(13, ChangeKind.NOTED, field="knowledge_notes", after="fact")
    trait_first = record(
        15, ChangeKind.CHANGED, field="politeness", before=5, after=6, reason="talk"
    )
    trait_second = record(
        16, ChangeKind.CHANGED, field="politeness", before=6, after=7, reason="talk"
    )
    records = [trait_second, trait_first, noted_knowledge, noted_second, noted_first]

    fresh = news(records, woke_id=10)
    assert fresh == (noted_first, noted_second, noted_knowledge, trait_first, trait_second)
    assert before_news(after, fresh) == before

    user = record(
        14,
        ChangeKind.CHANGED,
        field="memory_notes",
        before="- first\n- second",
        after="- rewritten",
        author=ChangeAuthor.YOU,
    )
    assert news([trait_second, trait_first, user, noted_second, noted_first], woke_id=10) == (
        trait_first,
        trait_second,
    )
    assert news(
        [trait_second, trait_first, noted_knowledge, noted_second, noted_first], woke_id=12
    ) == (
        noted_knowledge,
        trait_first,
        trait_second,
    )
    tidied = record(14, ChangeKind.TIDIED, field="memory_notes", after="tidied")
    assert news([trait_second, trait_first, tidied, noted_second, noted_first], woke_id=10) == (
        trait_first,
        trait_second,
    )
    assert news(records, woke_id=16) == ()


def test_before_news_undoes_what_is_new() -> None:
    old = make_agent(memory_notes="", knowledge_notes="", politeness=5)
    new = make_agent(
        memory_notes="- first\n- second",
        knowledge_notes="- fact",
        politeness=7,
    )
    noted_first = record(11, ChangeKind.NOTED, field="memory_notes", after="first")
    noted_second = record(12, ChangeKind.NOTED, field="memory_notes", after="second")
    noted_knowledge = record(13, ChangeKind.NOTED, field="knowledge_notes", after="fact")
    trait_first = record(
        14, ChangeKind.CHANGED, field="politeness", before=5, after=6, reason="talk"
    )
    trait_second = record(
        15, ChangeKind.CHANGED, field="politeness", before=6, after=7, reason="talk"
    )
    records = [trait_second, trait_first, noted_knowledge, noted_second, noted_first]

    fresh = news(records, woke_id=10)
    assert fresh == (noted_first, noted_second, noted_knowledge, trait_first, trait_second)
    assert before_news(new, fresh) == old

    view_before = make_agent(positions="- A")
    view_after = make_agent(positions="- B")
    view_record = record(
        13, ChangeKind.CHANGED, field="positions", before="- A", after="- B", reason="why"
    )
    assert before_news(view_after, (view_record,)) == view_before


def test_self_changes_names_the_cause() -> None:
    agent = make_agent(positions="- B", politeness=6)
    created = record(
        1,
        ChangeKind.CREATED,
        author=ChangeAuthor.YOU,
        snapshot={
            "positions": "- A",
            "motivation": "",
            "assumptions": "",
            "politeness": 5,
            "intensity": 5,
            "verbosity": 5,
            "curiosity": 5,
            "contrarianism": 5,
        },
    )
    view = record(
        2,
        ChangeKind.CHANGED,
        field="positions",
        before="- A",
        after="- B",
        reason="a good argument",
        moved_by_seq=12,
        moved_by="Fred Faraday",
    )
    trait = record(
        3,
        ChangeKind.CHANGED,
        field="politeness",
        before=5,
        after=6,
        reason="a hard talk",
    )

    changes = self_changes(agent, [trait, view, created])
    assert [change.field for change in changes] == ["positions", "politeness"]
    assert changes == (
        SelfChange(
            "positions",
            "- A",
            "- B",
            Cause("a good argument", 12, "Fred Faraday"),
        ),
        SelfChange("politeness", 5, 6, Cause("a hard talk")),
    )
    assert self_changes(make_agent(positions="- A"), [created]) == ()


def test_with_note_folds_white_space() -> None:
    assert with_note("", "  one\n  note ") == "- one note"
    assert with_note("- one", "two") == "- one\n- two"


def test_a_new_line_keeps_one_dash() -> None:
    text = "- Definitions come first.\n- Use matters."
    plain = "Definitions come first.\nUse matters."

    def change(old: str, new: str, now: str = text) -> FieldChange | ChangeRefusal:
        return judge(
            Wish("positions", old, new, "why"),
            Standing(now=now, yours=now, moved=True, messages_since=None),
            SETTINGS,
        )

    assert change("Use matters.", "- Rules matter.") == FieldChange(
        "positions", text, "- Definitions come first.\n- Rules matter."
    )
    assert change("Use matters.", "- Rules matter.", plain) == FieldChange(
        "positions", plain, "Definitions come first.\nRules matter."
    )
    assert change("", "- Rules matter.") == FieldChange(
        "positions", text, "- Definitions come first.\n- Use matters.\n- Rules matter."
    )
    assert change("", "- Rules matter.", plain) == FieldChange(
        "positions", plain, "Definitions come first.\nUse matters.\nRules matter."
    )


def test_a_note_keeps_one_dash_and_before_news_undoes_it() -> None:
    assert with_note("", "- A note.") == "- A note."
    assert with_note("- One", "- Two.") == "- One\n- Two."
    agent = make_agent(memory_notes="- Earlier\n- A note.")
    noted = record(1, ChangeKind.NOTED, field="memory_notes", after="- A note.")

    assert before_news(agent, (noted,)) == make_agent(memory_notes="- Earlier")


def test_an_indented_line_can_be_changed() -> None:
    text = "  - Definitions come first.\n  - Use matters."
    standing = Standing(now=text, yours=text, moved=True, messages_since=None)

    def change(old: str, new: str) -> FieldChange | ChangeRefusal:
        return judge(Wish("positions", old, new, "why"), standing, SETTINGS)

    assert change("- Use matters.", "Use counts.") == FieldChange(
        "positions", text, "  - Definitions come first.\n- Use counts."
    )
    assert change("- Use matters.", "") == FieldChange(
        "positions", text, "  - Definitions come first."
    )


def test_a_trait_below_zero_is_out_of_reach() -> None:
    assert (
        judge(
            Wish("politeness", "", "-1", "why"),
            trait_standing(now=0, yours=1),
            SETTINGS,
        )
        is ChangeRefusal.OUT_OF_REACH
    )


def test_a_text_over_its_length_cannot_be_replaced_by_one_as_long() -> None:
    first = "- " + "a" * 798
    second = "- " + "b" * 798
    text = f"{first}\n{second}"
    standing = Standing(now=text, yours=text, moved=True, messages_since=None)
    same_length = "- " + "c" * 798

    assert (
        judge(Wish("positions", "a" * 798, same_length, "why"), standing, SETTINGS)
        is ChangeRefusal.TOO_LONG
    )


def test_a_new_line_is_stored_on_one_line() -> None:
    text = "- Definitions come first.\n- Use matters."
    standing = Standing(now=text, yours=text, moved=True, messages_since=None)

    def change(old: str, new: str) -> FieldChange | ChangeRefusal:
        return judge(Wish("positions", old, new, "why"), standing, SETTINGS)

    assert change("Use matters.", "Use\ncounts.") == FieldChange(
        "positions", text, "- Definitions come first.\n- Use counts."
    )
    assert change("", "New\nline.") == FieldChange(
        "positions", text, "- Definitions come first.\n- Use matters.\n- New line."
    )


def test_a_line_revised_to_itself_is_nothing_new() -> None:
    text = "- Definitions come first.\n- Use matters."
    standing = Standing(now=text, yours=text, moved=True, messages_since=None)

    assert (
        judge(Wish("positions", "Use matters.", "Use matters.", "why"), standing, SETTINGS)
        is ChangeRefusal.NOTHING_NEW
    )


def test_too_soon_wins_over_too_far() -> None:
    assert (
        judge(
            Wish("politeness", "", "7", "why"),
            trait_standing(now=5, messages_since=0),
            SETTINGS,
        )
        is ChangeRefusal.TOO_SOON
    )


def test_a_field_the_log_does_not_know_is_an_error() -> None:
    with pytest.raises(LookupError):
        yours([], "positions")
