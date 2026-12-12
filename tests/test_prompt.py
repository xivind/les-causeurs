"""The prompt builder. The first test pins the order that keeps the provider's cache valid."""

from typing import Any

from factories import make_agent, make_salon
from peewee import SqliteDatabase

from causeurs.actions import SPECS
from causeurs.facts.enums import EventKind, Mode, ReasoningEffort, SalonState
from causeurs.facts.records import AgentFacts, SalonEventFacts, SalonFacts
from causeurs.prompts.builder import (
    PromptInput,
    build_request,
    position_lines,
    trait_text,
)
from causeurs.prompts.settings import PromptSettings
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import get_salon
from causeurs.texts.prompt import (
    ALONE,
    CHAIR_LEFT,
    GROUND_RULES,
    HAND_UP,
    MESSAGE_LIMIT,
    NO_TOPIC,
    NOBODY_YET,
    REPLY_FORMAT_TAIL,
    VERBOSITY_TEXTS,
    YOUR_TURN,
)

SETTINGS = PromptSettings()


def full_agent() -> Agent:
    return make_agent(
        "Sally Fisher",
        role="semiotician",
        company="Institute of Signs",
        politeness=2,
        intensity=5,
        verbosity=9,
        curiosity=4,
        contrarianism=7,
        positions="- Meaning lives in use.\n\n  Words are not things.  ",
        motivation="  To show that meaning is never fixed in words alone.  ",
        assumptions="Every reader brings a different thought to the same word.",
        knowledge="  Ogden and Richards, 1923.  ",
        max_tokens=600,
        temperature=0.5,
        reasoning_effort="low",
    )


def as_facts(agent: Agent) -> AgentFacts:
    return get_agent(agent.id)


def salon_facts(*agents: Agent, **fields: Any) -> SalonFacts:
    return get_salon(make_salon(*agents, **fields).id)


def solo() -> tuple[AgentFacts, SalonFacts]:
    row = full_agent()
    return as_facts(row), salon_facts(row)


def prompt_for(
    agent: AgentFacts,
    salon: SalonFacts,
    events: tuple[SalonEventFacts, ...] = (),
    hand_raised: bool = False,
    others: tuple[AgentFacts, ...] = (),
) -> PromptInput:
    return PromptInput(agent, salon, others, events, hand_raised)


def a_message(seq: int = 1, author: str = "Tom Berg", text: str = "Line 1") -> SalonEventFacts:
    return SalonEventFacts(
        seq, EventKind.MESSAGE, {"author_name": author, "text": text, "quote_seq": None}
    )


def test_prompt_sections_keep_the_cache_order(db: SqliteDatabase) -> None:
    agent, salon = solo()

    request = build_request(prompt_for(agent, salon), SPECS, SETTINGS)

    system, conversation, ending = request.messages
    assert system.role == "system"
    assert conversation.role == "user"
    assert ending.role == "user"
    headers = [
        "# The salon",
        "# How you reply",
        "# Who you are",
        "# Your temperament",
        "# Your positions",
        "# What drives you",
        "# What you take for granted",
        "# What you know",
        "# This salon",
    ]
    positions = [system.content.index(header) for header in headers]
    assert positions == sorted(positions)
    assert system.content.startswith(GROUND_RULES)
    assert conversation.content.startswith("# The conversation so far")
    assert ending.content.endswith(YOUR_TURN.format(name="Sally Fisher"))


def test_the_reply_format_comes_from_the_specs(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    shape = ",\n".join(line for spec in SPECS for line in spec.shape_lines)
    assert (
        "# How you reply\nReply with one JSON object and nothing else, in this shape:\n"
        f"{{\n{shape}\n}}\n{REPLY_FORMAT_TAIL}"
    ) in system


def test_the_salon_section_comes_from_the_stretch(db: SqliteDatabase) -> None:
    row = full_agent()
    salon = salon_facts(row, topic="A new topic", stretch_topic="The old topic")
    agent = as_facts(row)

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert "Topic: The old topic" in system
    assert "Topic: A new topic" not in system


def test_the_ending(db: SqliteDatabase) -> None:
    agent, salon = solo()

    before = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[2].content
    raised = (
        build_request(prompt_for(agent, salon, hand_raised=True), SPECS, SETTINGS)
        .messages[2]
        .content
    )
    after = (
        build_request(prompt_for(agent, salon, events=(a_message(),)), SPECS, SETTINGS)
        .messages[2]
        .content
    )

    turn = YOUR_TURN.format(name="Sally Fisher")
    assert before == f"{NOBODY_YET}\n\n{turn}"
    assert raised == f"{NOBODY_YET}\n\n{HAND_UP}\n\n{turn}"
    assert after == turn


def test_max_tokens_include_the_reasoning_allowance(db: SqliteDatabase) -> None:
    row = make_agent()
    agent = as_facts(row)

    request = build_request(prompt_for(agent, salon_facts(row)), SPECS, SETTINGS)

    assert request.max_tokens == 300 + 2000


def test_reasoning_effort_is_mapped(db: SqliteDatabase) -> None:
    mapped = {}
    for effort in (ReasoningEffort.MODEL_DEFAULT, ReasoningEffort.OFF, ReasoningEffort.HIGH):
        row = make_agent(reasoning_effort=effort.value)
        agent = as_facts(row)
        mapped[effort] = build_request(
            prompt_for(agent, salon_facts(row)), SPECS, SETTINGS
        ).reasoning_effort

    assert mapped == {ReasoningEffort.MODEL_DEFAULT: None, ReasoningEffort.OFF: "none",
                      ReasoningEffort.HIGH: "high"}  # fmt: skip


def test_persona_temperament_positions_and_knowledge_texts(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert (
        "# Who you are\nName: Sally Fisher\nRole: semiotician\nCompany: Institute of Signs\n"
        f"{MESSAGE_LIMIT.format(max_tokens=600)}"
    ) in system
    assert (
        "# Your temperament\nEach trait is on a scale from 0 to 10.\n"
        "- Politeness 2/10: You are blunt. You interrupt, and you do not soften disagreement.\n"
        "- Intensity 5/10: You speak with conviction when a point matters to you.\n"
        f"- Verbosity 9/10: {VERBOSITY_TEXTS[2]}\n"
        "- Curiosity 4/10: You ask a question when something interests you.\n"
        "- Contrarianism 7/10: You like to argue the other side and test every claim."
    ) in system
    assert (
        "# Your positions\nStances you hold and defend:\n"
        "- Meaning lives in use.\n- Words are not things."
    ) in system
    assert "# What you know\nOgden and Richards, 1923." in system


def test_motivation_and_assumptions_follow_the_positions(db: SqliteDatabase) -> None:
    row = make_agent(
        "Sally Fisher",
        positions="Meaning lives in use.",
        motivation="  To show that meaning is never fixed in words alone.  ",
        assumptions=(
            "- Every reader brings a different thought to the same word.\nA word is a tool."
        ),
    )
    agent = as_facts(row)

    system = build_request(prompt_for(agent, salon_facts(row)), SPECS, SETTINGS).messages[0].content

    headers = [
        "# Your positions",
        "# What drives you",
        "# What you take for granted",
        "# This salon",
    ]
    positions = [system.index(header) for header in headers]
    assert positions == sorted(positions)
    assert ("# What drives you\nTo show that meaning is never fixed in words alone.") in system
    assert (
        "# What you take for granted\n"
        "- Every reader brings a different thought to the same word.\n"
        "- A word is a tool."
    ) in system

    blank_row = make_agent("Tom Berg")
    blank = as_facts(blank_row)
    blank_system = build_request(prompt_for(blank, salon_facts(blank_row)), SPECS, SETTINGS)
    assert "# What drives you" not in blank_system.messages[0].content
    assert "# What you take for granted" not in blank_system.messages[0].content


def test_the_goal_follows_the_topic(db: SqliteDatabase) -> None:
    row = make_agent()
    agent = as_facts(row)

    with_goal = (
        build_request(
            prompt_for(agent, salon_facts(row, stretch_goal="Agree on one example")),
            SPECS,
            SETTINGS,
        )
        .messages[0]
        .content
    )
    without = (
        build_request(prompt_for(agent, salon_facts(row)), SPECS, SETTINGS).messages[0].content
    )

    assert "Topic: The triangle of meaning\nGoal: Agree on one example\n" in with_goal
    assert "Goal:" not in without


def test_empty_role_company_positions_and_knowledge_are_left_out(db: SqliteDatabase) -> None:
    row = make_agent(role="")
    agent = as_facts(row)

    system = build_request(prompt_for(agent, salon_facts(row)), SPECS, SETTINGS).messages[0].content

    assert "Role:" not in system
    assert "Company:" not in system
    assert "# Your positions" not in system
    assert "# What you know" not in system


def test_trait_bands() -> None:
    texts = ("low", "middle", "high")

    assert [trait_text(v, texts) for v in range(11)] == ["low"] * 4 + ["middle"] * 3 + ["high"] * 4


def test_position_lines() -> None:
    assert position_lines("- One\n\n Two \n-  Three") == ["One", "Two", "Three"]


def test_salon_section_lists_the_others_topic_mode_and_chair(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", role="linguist")
    ida = make_agent("Ida Holm", role="")
    salon = salon_facts(sally, tom, ida, mode=Mode.TOWN_HALL.value)
    others = (as_facts(tom), as_facts(ida))

    system = (
        build_request(prompt_for(as_facts(sally), salon, others=others), SPECS, SETTINGS)
        .messages[0]
        .content
    )

    assert system.endswith(
        "# This salon\nTopic: The triangle of meaning\n"
        "Mode: Town hall. One main speaker at a time; raised hands set the order.\n"
        "The Chair is in the salon.\n"
        "In the salon: Tom Berg (linguist), Ida Holm, and you."
    )


def test_salon_section_without_topic_alone_and_unattended(db: SqliteDatabase) -> None:
    row = make_agent()
    salon = salon_facts(
        row, topic="", mode=Mode.CHAIR_LED.value, state=SalonState.RUNNING_UNATTENDED.value
    )
    agent = as_facts(row)

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert system.endswith(
        "# This salon\n"
        f"{NO_TOPIC}\n"
        "Mode: Chair-led. Speak only when the Chair gives you the floor; "
        "raise your hand to ask for it.\n"
        f"{CHAIR_LEFT}\n"
        f"{ALONE}"
    )


def test_free_floor_text(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert "Mode: Free floor. Anyone may speak when provoked; several may speak at once." in system
