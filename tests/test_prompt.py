"""The prompt builder. The first test pins the order that keeps the provider's cache valid."""

from dataclasses import replace
from typing import Any

from factories import T0, make_agent, make_salon
from peewee import SqliteDatabase

from causeurs.actions import ACTIONS
from causeurs.facts.actions import ActionSpec
from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import (
    AuthorKind,
    EventKind,
    GuardCategory,
    Mode,
    ReasoningEffort,
    SalonState,
    UsageKind,
)
from causeurs.facts.records import AgentFacts, MessageFacts, SalonEventFacts, SalonFacts
from causeurs.prompts.builder import (
    PromptInput,
    build_listen_request,
    build_outburst_request,
    build_request,
    ending,
    listen_effort,
    position_lines,
    trait_text,
)
from causeurs.prompts.conversation import render_conversation
from causeurs.prompts.settings import PromptSettings
from causeurs.prompts.tokens import reservation
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import NewMessage, add_message, add_reaction, events_from, get_salon
from causeurs.texts.guard import GUARD_RULES, HARD_LIMITS_HEAD, HARD_LIMITS_TAIL, WITHHELD_NOTE
from causeurs.texts.prompt import (
    ALONE,
    CEILING_LINES,
    CHAIR_LEFT,
    GROUND_RULES,
    HAND_UP,
    INTERJECT_TURN,
    LISTEN_FORMAT_HEAD,
    LISTEN_GUIDE,
    LISTEN_TURN,
    MESSAGE_LIMIT,
    MODE_NAMES,
    MODE_TEXTS,
    NO_TOPIC,
    NOBODY_YET,
    OUTBURST_TURN,
    REPLY_FORMAT_HEAD,
    REPLY_FORMAT_TAIL,
    VERBOSITY_TEXTS,
    YOUR_TURN,
)
from causeurs.texts.summary import SUMMARY_IN_PROMPT

SETTINGS = PromptSettings()
CEILING = 2
SPECS = tuple(action.spec for action in ACTIONS)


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
    return PromptInput(
        agent, salon, others, events, hand_raised, glasl_ceiling=CEILING, trait_step=1
    )


def a_message(seq: int = 1, author: str = "Tom Berg", text: str = "Line 1") -> SalonEventFacts:
    return SalonEventFacts(
        seq, EventKind.MESSAGE, {"seq": seq, "author_name": author, "text": text, "quote_seq": None}
    )


def heard_message(seq: int) -> MessageFacts:
    return MessageFacts(seq, AuthorKind.AGENT, 2, "Tom Berg", "Line", None, 1)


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
        "# When you listen",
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


def test_both_reply_shapes_come_from_the_specs(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    speaking, _, listening = system.partition(LISTEN_FORMAT_HEAD)
    speaking_fields = [
        f'"{name}"' for name in ("message", "quote", "mentions", "reactions", "hand")
    ]
    listening_fields = [f'"{name}"' for name in ("reactions", "hand", "reports")]
    assert [system.index(field) for field in speaking_fields] == sorted(
        system.index(field) for field in speaking_fields
    )
    assert all(field in speaking for field in speaking_fields)
    assert '"reports"' not in speaking
    assert [listening.index(field) for field in listening_fields] == sorted(
        listening.index(field) for field in listening_fields
    )
    assert all(field in listening for field in listening_fields)
    assert '  "message": "what you say to the salon, or null to stay silent"' not in listening


def test_the_listen_guide_follows_the_reply_format(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert (
        system.index(REPLY_FORMAT_HEAD) < system.index(LISTEN_GUIDE) < system.index("# Who you are")
    )
    assert LISTEN_GUIDE.startswith("# When you listen")


def test_the_guides_follow_the_listening_guide(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = replace(prompt_for(agent, salon), trait_step=4)
    specs = (
        ActionSpec("first", ('  "first": null',), guide="# First\nAt most {trait_step}."),
        ActionSpec("second", ('  "second": null',), guide="# Second\nAt most {trait_step}."),
    )

    system = build_request(prompt, specs, SETTINGS).messages[0].content

    first, second = "# First\nAt most 4.", "# Second\nAt most 4."
    assert (
        system.index(LISTEN_GUIDE)
        < system.index(first)
        < system.index(second)
        < system.index("# Who you are")
    )


def test_the_reply_format_comes_from_the_specs(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    speaking = ",\n".join(
        line for spec in SPECS if UsageKind.SPEAKING in spec.calls for line in spec.shape_lines
    )
    listening = ",\n".join(
        line for spec in SPECS if UsageKind.LISTENING in spec.calls for line in spec.shape_lines
    )
    assert (
        f"{REPLY_FORMAT_HEAD}\n{{\n{speaking}\n}}\n"
        f"{LISTEN_FORMAT_HEAD}\n{{\n{listening}\n}}\n{REPLY_FORMAT_TAIL}"
    ) in system


def test_a_listen_request_shares_the_speaking_prompt(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = prompt_for(agent, salon, events=(a_message(1),))

    speaking = build_request(prompt, SPECS, SETTINGS)
    listening = build_listen_request(prompt, [heard_message(2)], SPECS, SETTINGS)

    assert listening.messages[:2] == speaking.messages[:2]


def test_the_listen_ending(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = prompt_for(agent, salon)

    request = build_listen_request(prompt, [heard_message(3), heard_message(4)], SPECS, SETTINGS)

    assert request.messages[2].content == LISTEN_TURN.format(
        name="Sally Fisher", heard="#3 from Tom Berg, #4 from Tom Berg"
    )
    raised = build_listen_request(
        prompt_for(agent, salon, hand_raised=True), [heard_message(3)], SPECS, SETTINGS
    )
    assert raised.messages[2].content == (
        f"{HAND_UP}\n\n{LISTEN_TURN.format(name='Sally Fisher', heard='#3 from Tom Berg')}"
    )


def test_the_listen_ending_names_authors_and_mentions(db: SqliteDatabase) -> None:
    agent, salon = solo()
    chair = MessageFacts(4, AuthorKind.CHAIR, None, "The Chair", "Line", None, 1, (agent.id,))

    request = build_listen_request(
        prompt_for(agent, salon), [heard_message(3), chair], SPECS, SETTINGS
    )

    assert request.messages[2].content == (
        "You are listening, Sally Fisher. New: #3 from Tom Berg, #4 from The Chair (names you). "
        "Reply with the listening JSON object, one report for each new message."
    )


def test_listen_calls_lower_the_reasoning() -> None:
    assert listen_effort(ReasoningEffort.MODEL_DEFAULT) == ReasoningEffort.LOW
    assert listen_effort(ReasoningEffort.OFF) == ReasoningEffort.OFF
    assert listen_effort(ReasoningEffort.LOW) == ReasoningEffort.LOW
    assert listen_effort(ReasoningEffort.MEDIUM) == ReasoningEffort.LOW
    assert listen_effort(ReasoningEffort.HIGH) == ReasoningEffort.LOW


def test_a_listen_call_has_room_for_its_reasoning(db: SqliteDatabase) -> None:
    agent, salon = solo()

    request = build_listen_request(prompt_for(agent, salon), [heard_message(1)], SPECS, SETTINGS)

    assert request.max_tokens == 400 + 2000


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
    ceiling = CEILING_LINES[CEILING]
    assert before == f"{NOBODY_YET}\n\n{ceiling}\n\n{turn}"
    assert raised == f"{NOBODY_YET}\n\n{HAND_UP}\n\n{ceiling}\n\n{turn}"
    assert after == f"{ceiling}\n\n{turn}"


def test_the_interjection_ending(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = prompt_for(agent, salon, events=(a_message(),))

    plain = build_request(prompt, SPECS, SETTINGS)
    cutting_in = build_request(prompt, SPECS, SETTINGS, turn=INTERJECT_TURN, cut_in_on=[2])

    assert cutting_in.messages[:2] == plain.messages[:2]
    assert cutting_in.messages[2].content == (
        f"{CEILING_LINES[CEILING]}\n\n"
        "You cut in on #2, Sally Fisher, before anyone else has the floor. "
        "Reply with the JSON object."
    )


def test_the_outburst_request(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = prompt_for(agent, salon, events=(a_message(4),))

    plain = build_request(prompt, SPECS, SETTINGS)
    request = build_outburst_request(prompt, 4, SPECS, SETTINGS)

    assert request.messages[:2] == plain.messages[:2]
    assert request.messages[2].content == (
        f"{CEILING_LINES[CEILING]}\n\n"
        "#4 provoked you, Sally Fisher. You may burst out of turn with one short line, at most "
        "60 tokens, or stay silent with an empty object. Reply with the JSON object."
    )
    assert request.max_tokens == 60 + 2000
    assert request.reasoning_effort == "low"

    raised = build_outburst_request(
        prompt_for(agent, salon, events=(a_message(4),), hand_raised=True), 4, SPECS, SETTINGS
    )
    assert raised.messages[2].content == (
        f"{HAND_UP}\n\n{CEILING_LINES[CEILING]}\n\n"
        f"{OUTBURST_TURN.format(seq=4, name='Sally Fisher', max_tokens=60)}"
    )

    off = make_agent(reasoning_effort="off")
    off_prompt = prompt_for(as_facts(off), salon_facts(off), events=(a_message(4),))
    assert build_outburst_request(off_prompt, 4, SPECS, SETTINGS).reasoning_effort == "none"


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
        f"Mode: {MODE_TEXTS[Mode.TOWN_HALL]}\n"
        "The Chair is in the salon.\n"
        "In the salon: Tom Berg (linguist), Ida Holm, and you."
    )


def test_the_salon_section_ends_with_the_summary(db: SqliteDatabase) -> None:
    agent, salon = solo()
    summary = "Sally holds that use decides."
    with_summary = replace(salon, stretch=replace(salon.stretch, summary=summary))

    without = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content
    system = build_request(prompt_for(agent, with_summary), SPECS, SETTINGS).messages[0].content

    assert system == f"{without}\n\n{SUMMARY_IN_PROMPT}\n{summary}"
    assert system.endswith(f"{SUMMARY_IN_PROMPT}\n{summary}")


def test_salon_section_without_topic_alone_and_unattended(db: SqliteDatabase) -> None:
    row = make_agent()
    salon = salon_facts(
        row, topic="", mode=Mode.CHAIR_LED.value, state=SalonState.RUNNING_UNATTENDED.value
    )
    agent = as_facts(row)

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert system.endswith(
        f"# This salon\n{NO_TOPIC}\nMode: {MODE_TEXTS[Mode.CHAIR_LED]}\n{CHAIR_LEFT}\n{ALONE}"
    )


def test_free_floor_text(db: SqliteDatabase) -> None:
    agent, salon = solo()

    system = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content

    assert f"Mode: {MODE_TEXTS[Mode.FREE_FLOOR]}" in system


def test_every_mode_has_its_text_and_name() -> None:
    assert set(MODE_TEXTS) == set(Mode) == set(MODE_NAMES)
    assert MODE_TEXTS[Mode.MONTAIGNE].endswith("The aim is a good hunt, not a verdict.")


def test_the_ground_rules_ask_for_at_only_in_particular() -> None:
    assert (
        "Address someone directly with @ and their name, only when you speak to them in particular."
        in GROUND_RULES
    )


def test_a_reservation_is_the_prompt_and_the_maximum() -> None:
    request = ChatRequest(
        "m", (ChatMessage("system", "x" * 40), ChatMessage("user", "y" * 8)), 0.8, 100
    )

    assert reservation(request) == 112


def test_the_hard_limits_follow_the_ground_rules(db: SqliteDatabase) -> None:
    agent, salon = solo()
    all_five = tuple(GuardCategory)

    system = (
        build_request(replace(prompt_for(agent, salon), guardrails=all_five), SPECS, SETTINGS)
        .messages[0]
        .content
    )

    assert system.startswith(GROUND_RULES + "\n\n" + HARD_LIMITS_HEAD)
    head, reply = system.index(HARD_LIMITS_HEAD), system.index("# How you reply")
    assert head < reply
    assert system[head:reply].rstrip().endswith(HARD_LIMITS_TAIL)

    hate_only = (
        build_request(
            replace(prompt_for(agent, salon), guardrails=(GuardCategory.HATE,)), SPECS, SETTINGS
        )
        .messages[0]
        .content
    )
    assert f"- {GUARD_RULES[GuardCategory.HATE]}" in hate_only
    assert f"- {GUARD_RULES[GuardCategory.SEXUAL]}" not in hate_only

    without = build_request(prompt_for(agent, salon), SPECS, SETTINGS).messages[0].content
    assert HARD_LIMITS_HEAD not in without

    listen = build_listen_request(
        replace(prompt_for(agent, salon), guardrails=all_five),
        (heard_message(1),),
        SPECS,
        SETTINGS,
    )
    assert listen.messages[0].content == system


def test_the_withheld_note(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = replace(
        prompt_for(agent, salon, events=(a_message(),), hand_raised=True),
        withheld=GuardCategory.PRIVATE_PERSONS,
    )
    note = WITHHELD_NOTE.format(rule="private persons")

    assert ending(prompt) == (
        f"{note}\n\n{HAND_UP}\n\n{CEILING_LINES[CEILING]}\n\n{YOUR_TURN.format(name=agent.name)}"
    )

    outburst = build_outburst_request(prompt, 1, SPECS, SETTINGS)
    assert outburst.messages[2].content == (
        f"{note}\n\n{HAND_UP}\n\n{CEILING_LINES[CEILING]}\n\n"
        + OUTBURST_TURN.format(seq=1, name=agent.name, max_tokens=SETTINGS.outburst_max_tokens)
    )

    listen = build_listen_request(prompt, (heard_message(1),), SPECS, SETTINGS)
    assert note not in listen.messages[2].content


def test_the_ceiling_line_ends_every_speaking_prompt(db: SqliteDatabase) -> None:
    agent, salon = solo()
    prompt = prompt_for(agent, salon, events=(a_message(),))

    for ceiling in (1, 2, 4, 5, 6):
        speaking = replace(prompt, glasl_ceiling=ceiling)
        line = CEILING_LINES[ceiling]

        assert ending(speaking).split("\n\n")[-2] == line
        outburst = build_outburst_request(speaking, 1, SPECS, SETTINGS)
        assert outburst.messages[2].content.split("\n\n")[-2] == line
        listen = build_listen_request(speaking, (heard_message(1),), SPECS, SETTINGS)
        assert line not in listen.messages[2].content


def test_the_ground_rules_introduce_the_rapporteur() -> None:
    assert (
        "The Rapporteur speaks about the conversation, not the subject. "
        "Take its remarks into account; you need not answer them." in GROUND_RULES
    )


def test_no_mode_text_speaks_of_jabs() -> None:
    assert not [text for text in MODE_TEXTS.values() if "jabs" in text]


def test_a_message_keeps_its_own_number_after_a_reaction(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    first, _ = add_message(
        salon.id, NewMessage(as_facts(sally), "Words point at thoughts.", None, (), 1, T0)
    )
    add_reaction(salon.id, first.seq, as_facts(tom), "👍", T0)
    add_message(salon.id, NewMessage(as_facts(ida), "Not always.", None, (), 2, T0))

    lines = render_conversation(events_from(salon.id, 1), False, SETTINGS).splitlines()

    assert any(line.startswith("#2 Ida Holm:") for line in lines)
    assert not any(line.startswith("#3 ") for line in lines)
