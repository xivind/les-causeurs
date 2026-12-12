"""The prompt builder. The first test pins the order that keeps the provider's cache valid."""

from typing import Any

from factories import make_agent, make_salon
from peewee import SqliteDatabase

from causeurs.facts.enums import Mode, ReasoningEffort, SalonState
from causeurs.facts.records import AgentFacts, SalonFacts
from causeurs.prompts.builder import (
    PREAMBLE,
    Transcript,
    TranscriptLine,
    build_request,
    position_lines,
    trait_text,
)
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import get_salon

EMPTY = Transcript(lines=(), earlier_omitted=False)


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


def test_prompt_sections_keep_the_cache_order(db: SqliteDatabase) -> None:
    agent, salon = solo()

    request = build_request(agent, salon, [agent], EMPTY)

    system, conversation = request.messages
    assert system.role == "system"
    assert conversation.role == "user"
    headers = [
        "# The salon",
        "# How you reply",
        "# Who you are",
        "# Your temperament",
        "# Your positions",
        "# What you know",
        "# This salon",
    ]
    positions = [system.content.index(header) for header in headers]
    assert positions == sorted(positions)
    assert system.content.startswith(PREAMBLE)
    assert conversation.content.startswith("# The conversation so far")


def test_request_carries_the_agents_model_settings(db: SqliteDatabase) -> None:
    agent, salon = solo()

    request = build_request(agent, salon, [agent], EMPTY)

    assert request.model == "test-model"
    assert request.temperature == 0.5
    assert request.max_tokens == 600
    assert request.reasoning_effort == "low"


def test_unset_reasoning_effort_is_not_sent(db: SqliteDatabase) -> None:
    row = make_agent()
    agent = as_facts(row)

    assert build_request(agent, salon_facts(row), [agent], EMPTY).reasoning_effort is None


def test_reasoning_effort_is_mapped(db: SqliteDatabase) -> None:
    mapped = {}
    for effort in (ReasoningEffort.MODEL_DEFAULT, ReasoningEffort.OFF, ReasoningEffort.HIGH):
        row = make_agent(reasoning_effort=effort.value)
        agent = as_facts(row)
        mapped[effort] = build_request(agent, salon_facts(row), [agent], EMPTY).reasoning_effort

    assert mapped == {ReasoningEffort.MODEL_DEFAULT: None, ReasoningEffort.OFF: "none",
                      ReasoningEffort.HIGH: "high"}  # fmt: skip


def test_persona_temperament_positions_and_knowledge_texts(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(agent, salon, [agent], EMPTY).messages[0].content

    assert (
        "# Who you are\nName: Sally Fisher\nRole: semiotician\nCompany: Institute of Signs\n"
        "Keep your whole reply under 600 tokens; anything longer is cut off."
    ) in system
    assert (
        "# Your temperament\nEach trait is on a scale from 0 to 10.\n"
        "- Politeness 2/10: You are blunt. You interrupt, and you do not soften disagreement.\n"
        "- Intensity 5/10: You speak with conviction when a point matters to you.\n"
        "- Verbosity 9/10: You develop your thoughts at length.\n"
        "- Curiosity 4/10: You ask a question when something interests you.\n"
        "- Contrarianism 7/10: You like to argue the other side and test every claim."
    ) in system
    assert (
        "# Your positions\nStances you hold and defend:\n"
        "- Meaning lives in use.\n- Words are not things."
    ) in system
    assert "# What you know\nOgden and Richards, 1923." in system


def test_empty_role_company_positions_and_knowledge_are_left_out(db: SqliteDatabase) -> None:
    row = make_agent(role="")
    agent = as_facts(row)

    system = build_request(agent, salon_facts(row), [agent], EMPTY).messages[0].content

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
    cast = [as_facts(sally), as_facts(tom), as_facts(ida)]

    system = build_request(as_facts(sally), salon, cast, EMPTY).messages[0].content

    assert system.endswith(
        "# This salon\nTopic: The triangle of meaning\n"
        "Mode: Town hall. One main speaker at a time; raised hands set the order.\n"
        "The Chair is in the room.\n"
        "In the room: Tom Berg (linguist), Ida Holm, and you."
    )


def test_salon_section_without_topic_alone_and_unattended(db: SqliteDatabase) -> None:
    row = make_agent()
    salon = salon_facts(
        row, topic="", mode=Mode.CHAIR_LED.value, state=SalonState.RUNNING_UNATTENDED.value
    )
    agent = as_facts(row)

    system = build_request(agent, salon, [agent], EMPTY).messages[0].content

    assert system.endswith(
        "# This salon\n"
        "No topic has been set. Pick one together, or follow where the talk goes.\n"
        "Mode: Chair-led. Speak only when the Chair gives you the floor; "
        "raise your hand to ask for it.\n"
        "The Chair has left; the salon carries on without them.\n"
        "In the room: only you."
    )


def test_free_floor_text(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(agent, salon, [agent], EMPTY).messages[0].content

    assert "Mode: Free floor. Anyone may speak when provoked; several may speak at once." in system


def test_conversation_with_quotes_reactions_and_omitted_start(db: SqliteDatabase) -> None:
    agent, salon = solo()
    transcript = Transcript(
        lines=(
            TranscriptLine(4, "Tom Berg", "Words point at thoughts.", None, (("👍", "Ida Holm"),)),
            TranscriptLine(5, "Ida Holm", "Not always.", 4, ()),
        ),
        earlier_omitted=True,
    )

    conversation = build_request(agent, salon, [agent], transcript).messages[1]

    assert conversation.content == (
        "# The conversation so far\n"
        "(Earlier messages are not shown.)\n"
        "#4 Tom Berg: Words point at thoughts.\n"
        "    reactions: 👍 Ida Holm\n"
        "#5 Ida Holm (quoting #4): Not always.\n"
        "\n"
        "You have the floor, Sally Fisher. Reply with the JSON object."
    )


def test_conversation_before_anyone_spoke(db: SqliteDatabase) -> None:
    agent, salon = solo()

    conversation = build_request(agent, salon, [agent], EMPTY).messages[1]

    assert conversation.content == (
        "# The conversation so far\n"
        "No one has spoken yet.\n"
        "\n"
        "You have the floor, Sally Fisher. Reply with the JSON object."
    )


def test_the_preamble_asks_for_json() -> None:
    assert "JSON" in PREAMBLE
    assert PREAMBLE.startswith("# The salon\nYou are a guest in a salon")
