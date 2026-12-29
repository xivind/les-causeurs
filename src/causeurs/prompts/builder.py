"""Turns an agent and its salon into a model request, in the fixed order that keeps caching valid.

Order (least-changing first): the ground rules, the hard limits and the reply format → who the
agent is, its temperament, positions, motivation and assumptions, each with what moved it → its
knowledge, the user's and its own notes → its memory, the user's and its own notes → this salon
as the stretch began, with the running summary → the conversation → the ending, where what is
new since the agent woke stands first. A test pins it; do not change it without the reviewer.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from causeurs.facts.actions import ActionSpec
from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import (
    ChangeKind,
    ChangeRefusal,
    GuardCategory,
    ReasoningEffort,
    UsageKind,
)
from causeurs.facts.records import (
    TRAITS,
    AgentFacts,
    ChangeFacts,
    MessageFacts,
    SalonEventFacts,
    SalonFacts,
    SelfChange,
)
from causeurs.prompts.conversation import render_conversation
from causeurs.prompts.settings import PromptSettings
from causeurs.rules.evolution import VIEWS
from causeurs.texts.agents import FIELD_LABELS
from causeurs.texts.evolution import (
    CAME_WITH_NOTHING,
    CHANGE_NOT_MADE,
    KNOWLEDGE_NOTES_HEADER,
    MEMORY_HEADER,
    MEMORY_NOTES_HEADER,
    NEW_KNOWLEDGE_NOTE,
    NEW_MEMORY_NOTE,
    NEW_TRAIT,
    NEW_VIEW,
    NOTHING_HELD,
    REFUSALS,
    TRAIT_HISTORY,
    VIEW_HISTORY,
)
from causeurs.texts.guard import (
    GUARD_RULE_NAMES,
    GUARD_RULES,
    HARD_LIMITS_HEAD,
    HARD_LIMITS_TAIL,
    WITHHELD_NOTE,
)
from causeurs.texts.prompt import (
    ALONE,
    ASSUMPTIONS_HEADER,
    CEILING_LINES,
    CHAIR_LEFT,
    CHAIR_PRESENT,
    COMPANY_LINE,
    GOAL_LINE,
    GROUND_RULES,
    HAND_UP,
    HEARD_ENTRY,
    IN_THE_SALON,
    KNOWLEDGE_HEADER,
    LISTEN_FORMAT_HEAD,
    LISTEN_GUIDE,
    LISTEN_TURN,
    MESSAGE_LIMIT,
    MODE_LINE,
    MODE_TEXTS,
    MOTIVATION_HEADER,
    NAME_LINE,
    NAMES_YOU,
    NO_TOPIC,
    NOBODY_YET,
    OUTBURST_TURN,
    PERSONA_HEADER,
    POSITIONS_HEADER,
    REPLY_FORMAT_HEAD,
    REPLY_FORMAT_TAIL,
    ROLE_LINE,
    SALON_HEADER,
    TEMPERAMENT_HEADER,
    TOPIC_LINE,
    TRAIT_LINE,
    TRAIT_TEXTS,
    YOUR_TURN,
)
from causeurs.texts.summary import SUMMARY_IN_PROMPT
from causeurs.texts.toasts import seqs_text

_LOW_MAX = 3
_MIDDLE_MAX = 6


@dataclass(frozen=True)
class PromptInput:
    """Everything one request is built from, read once per beat."""

    agent: AgentFacts
    salon: SalonFacts
    others: tuple[AgentFacts, ...]
    events: tuple[SalonEventFacts, ...]
    hand_raised: bool
    glasl_ceiling: int
    trait_step: int
    guardrails: tuple[GuardCategory, ...] = ()
    withheld: GuardCategory | None = None
    history: tuple[SelfChange, ...] = ()
    news: tuple[ChangeFacts, ...] = ()
    refused: ChangeRefusal | None = None


def trait_text(value: int, texts: tuple[str, str, str]) -> str:
    """0-3 low, 4-6 middle, 7-10 high."""
    if value <= _LOW_MAX:
        return texts[0]
    if value <= _MIDDLE_MAX:
        return texts[1]
    return texts[2]


def position_lines(positions: str) -> list[str]:
    """One position per non-blank line; a leading "- " is dropped."""
    lines = []
    for line in positions.splitlines():
        text = line.strip()
        if not text:
            continue
        if text.startswith("- "):
            text = text[2:]
        lines.append(text.strip())
    return lines


def reply_format(specs: Sequence[ActionSpec]) -> str:
    speaking = ",\n".join(
        line for spec in specs if UsageKind.SPEAKING in spec.calls for line in spec.shape_lines
    )
    listening = ",\n".join(
        line for spec in specs if UsageKind.LISTENING in spec.calls for line in spec.shape_lines
    )
    return "\n".join(
        [
            REPLY_FORMAT_HEAD,
            "{",
            speaking,
            "}",
            LISTEN_FORMAT_HEAD,
            "{",
            listening,
            "}",
            REPLY_FORMAT_TAIL,
        ]
    )


def identity_lines(agent: AgentFacts) -> list[str]:
    """The lines that say who the agent is: name, role and company, where given."""
    lines = [PERSONA_HEADER, NAME_LINE.format(name=agent.name)]
    if agent.profile.role:
        lines.append(ROLE_LINE.format(role=agent.profile.role))
    if agent.profile.company:
        lines.append(COMPANY_LINE.format(company=agent.profile.company))
    return lines


def persona_section(agent: AgentFacts) -> str:
    lines = [*identity_lines(agent), MESSAGE_LIMIT.format(max_tokens=agent.max_tokens)]
    return "\n".join(lines)


def _history_of(history: Sequence[SelfChange], field: str) -> SelfChange | None:
    return next((change for change in history if change.field == field), None)


def _view_history(change: SelfChange) -> str:
    yours = str(change.yours) or CAME_WITH_NOTHING
    return VIEW_HISTORY.format(yours=yours, who=change.cause.moved_by, reason=change.cause.reason)


def temperament_section(agent: AgentFacts, history: Sequence[SelfChange]) -> str:
    lines = [TEMPERAMENT_HEADER]
    for trait, value in (
        ("politeness", agent.profile.politeness),
        ("intensity", agent.profile.intensity),
        ("verbosity", agent.profile.verbosity),
        ("curiosity", agent.profile.curiosity),
        ("contrarianism", agent.profile.contrarianism),
    ):
        line = TRAIT_LINE.format(
            trait=FIELD_LABELS[trait],
            value=value,
            text=trait_text(value, TRAIT_TEXTS[trait]),
        )
        change = _history_of(history, trait)
        if change is not None:
            line += TRAIT_HISTORY.format(yours=change.yours, reason=change.cause.reason)
        lines.append(line)
    return "\n".join(lines)


def positions_section(agent: AgentFacts, history: Sequence[SelfChange]) -> str | None:
    positions = position_lines(agent.profile.positions)
    change = _history_of(history, "positions")
    if not positions and change is None:
        return None
    lines = [POSITIONS_HEADER]
    lines.extend(f"- {position}" for position in positions)
    if not positions:
        lines.append(NOTHING_HELD)
    if change is not None:
        lines.append(_view_history(change))
    return "\n".join(lines)


def knowledge_section(agent: AgentFacts) -> str | None:
    knowledge = agent.profile.knowledge.strip()
    notes = agent.knowledge_notes.strip()
    parts = []
    if knowledge:
        parts.append(f"{KNOWLEDGE_HEADER}\n{knowledge}")
    if notes:
        parts.append(f"{KNOWLEDGE_NOTES_HEADER}\n{notes}")
    return "\n\n".join(parts) or None


def memory_section(agent: AgentFacts) -> str | None:
    memory = agent.memory.strip()
    notes = agent.memory_notes.strip()
    parts = []
    if memory:
        parts.append(f"{MEMORY_HEADER}\n{memory}")
    if notes:
        parts.append(f"{MEMORY_NOTES_HEADER}\n{notes}")
    return "\n\n".join(parts) or None


def motivation_section(agent: AgentFacts, history: Sequence[SelfChange]) -> str | None:
    motivation = agent.profile.motivation.strip()
    change = _history_of(history, "motivation")
    if not motivation and change is None:
        return None
    lines = [MOTIVATION_HEADER, motivation or NOTHING_HELD]
    if change is not None:
        lines.append(_view_history(change))
    return "\n".join(lines)


def assumptions_section(agent: AgentFacts, history: Sequence[SelfChange]) -> str | None:
    assumptions = position_lines(agent.profile.assumptions)
    change = _history_of(history, "assumptions")
    if not assumptions and change is None:
        return None
    lines = [ASSUMPTIONS_HEADER]
    lines.extend(f"- {assumption}" for assumption in assumptions)
    if not assumptions:
        lines.append(NOTHING_HELD)
    if change is not None:
        lines.append(_view_history(change))
    return "\n".join(lines)


def introduced(agent: AgentFacts) -> str:
    """The agent as the others know it: its name, and its role when it has one."""
    if agent.profile.role:
        return f"{agent.name} ({agent.profile.role})"
    return agent.name


def salon_section(prompt: PromptInput) -> str:
    """The salon as it stood when the stretch began; changes arrive as conversation entries."""
    stretch = prompt.salon.stretch
    lines = [SALON_HEADER]
    lines.append(TOPIC_LINE.format(topic=stretch.topic) if stretch.topic else NO_TOPIC)
    if stretch.goal:
        lines.append(GOAL_LINE.format(goal=stretch.goal))
    lines.append(MODE_LINE.format(mode=MODE_TEXTS[stretch.mode]))
    lines.append(CHAIR_PRESENT if stretch.chair_present else CHAIR_LEFT)
    if prompt.others:
        names = ", ".join(introduced(other) for other in prompt.others)
        lines.append(IN_THE_SALON.format(names=names))
    else:
        lines.append(ALONE)
    if stretch.summary:
        lines.append("")
        lines.append(SUMMARY_IN_PROMPT)
        lines.append(stretch.summary)
    return "\n".join(lines)


def hard_limits_section(categories: Sequence[GuardCategory]) -> str | None:
    """The rules that hold in every mode, in the guard's words; None when none is on."""
    if not categories:
        return None
    lines = [HARD_LIMITS_HEAD]
    lines.extend(f"- {GUARD_RULES[category]}" for category in categories)
    lines.append(HARD_LIMITS_TAIL)
    return "\n".join(lines)


def _withheld_note(prompt: PromptInput) -> str | None:
    """Why the author's last message was not shown; None when nothing was withheld."""
    if prompt.withheld is None:
        return None
    return WITHHELD_NOTE.format(rule=GUARD_RULE_NAMES[prompt.withheld])


def _news_lines(prompt: PromptInput) -> list[str]:
    """What the agent noted and changed since it woke, oldest first, one entry per changed field."""
    lines: list[str] = []
    seen: set[str] = set()
    for record in reversed(prompt.news):
        if record.kind is ChangeKind.CHANGED:
            if record.field in seen:
                continue
            seen.add(record.field)
            if record.field in TRAITS:
                value = int(record.after or 0)
                lines.append(
                    NEW_TRAIT.format(
                        field=record.field,
                        now=value,
                        text=trait_text(value, TRAIT_TEXTS[record.field]),
                    )
                )
            elif record.field in VIEWS:
                lines.append(NEW_VIEW.format(field=record.field, now=record.after or NOTHING_HELD))
        elif record.kind is ChangeKind.NOTED:
            if record.field == "memory_notes":
                lines.append(NEW_MEMORY_NOTE.format(note=record.after))
            elif record.field == "knowledge_notes":
                lines.append(NEW_KNOWLEDGE_NOTE.format(note=record.after))
    lines.reverse()
    return lines


def _refusal_line(prompt: PromptInput) -> str | None:
    if prompt.refused is None:
        return None
    return CHANGE_NOT_MADE.format(why=REFUSALS[prompt.refused])


def ending(prompt: PromptInput, turn: str = YOUR_TURN, cut_in_on: Sequence[int] = ()) -> str:
    """What changes every call, after the conversation."""
    lines = _news_lines(prompt)
    refusal = _refusal_line(prompt)
    if refusal is not None:
        lines.append(refusal)
    note = _withheld_note(prompt)
    if note is not None:
        lines.append(note)
    if not prompt.events and prompt.salon.stretch.start_seq <= 1:
        lines.append(NOBODY_YET)
    if prompt.hand_raised:
        lines.append(HAND_UP)
    lines.append(CEILING_LINES[prompt.glasl_ceiling])
    lines.append(turn.format(name=prompt.agent.name, seqs=seqs_text(cut_in_on)))
    return "\n\n".join(lines)


def reasoning_effort(effort: ReasoningEffort) -> str | None:
    """None sends no field (the model's default); "none" turns reasoning off."""
    if effort == ReasoningEffort.MODEL_DEFAULT:
        return None
    if effort == ReasoningEffort.OFF:
        return "none"
    return effort.value


def effort_sent(sent: str) -> ReasoningEffort:
    """The setting that sends that field."""
    return ReasoningEffort.OFF if sent == "none" else ReasoningEffort(sent)


def listen_effort(effort: ReasoningEffort) -> ReasoningEffort:
    """Listening is cheap work: everything but off is lowered to low."""
    if effort == ReasoningEffort.OFF:
        return ReasoningEffort.OFF
    return ReasoningEffort.LOW


def _guides(prompt: PromptInput, specs: Sequence[ActionSpec]) -> list[str]:
    """Each action's guide, with the trait step filled in."""
    return [
        spec.guide.replace("{trait_step}", str(prompt.trait_step)) for spec in specs if spec.guide
    ]


def _system(prompt: PromptInput, specs: Sequence[ActionSpec]) -> str:
    agent = prompt.agent
    sections = [
        GROUND_RULES,
        hard_limits_section(prompt.guardrails),
        reply_format(specs),
        LISTEN_GUIDE,
        *_guides(prompt, specs),
        persona_section(agent),
        temperament_section(agent, prompt.history),
        positions_section(agent, prompt.history),
        motivation_section(agent, prompt.history),
        assumptions_section(agent, prompt.history),
        knowledge_section(agent),
        memory_section(agent),
        salon_section(prompt),
    ]
    return "\n\n".join(section for section in sections if section is not None)


def _conversation(prompt: PromptInput, settings: PromptSettings) -> str:
    return render_conversation(
        prompt.events,
        earlier_omitted=prompt.salon.stretch.start_seq > 1,
        settings=settings,
    )


def build_request(
    prompt: PromptInput,
    specs: Sequence[ActionSpec],
    settings: PromptSettings,
    turn: str = YOUR_TURN,
    cut_in_on: Sequence[int] = (),
) -> ChatRequest:
    """Three messages: the cached system prompt, the conversation, and the ending."""
    agent = prompt.agent
    return ChatRequest(
        model=agent.model,
        messages=(
            ChatMessage("system", _system(prompt, specs)),
            ChatMessage("user", _conversation(prompt, settings)),
            ChatMessage("user", ending(prompt, turn, cut_in_on)),
        ),
        temperature=agent.temperature,
        max_tokens=agent.max_tokens + settings.reasoning_allowance_tokens,
        reasoning_effort=reasoning_effort(agent.reasoning_effort),
    )


def build_listen_request(
    prompt: PromptInput,
    heard: Sequence[MessageFacts],
    specs: Sequence[ActionSpec],
    settings: PromptSettings,
) -> ChatRequest:
    """The same prompt as speaking, ended by the listening turn for the messages heard."""
    agent = prompt.agent
    lines = _news_lines(prompt)
    if prompt.hand_raised:
        lines.append(HAND_UP)
    entries = ", ".join(
        HEARD_ENTRY.format(seq=message.seq, author=message.author_name)
        + (NAMES_YOU if agent.id in message.mention_ids else "")
        for message in heard
    )
    lines.append(LISTEN_TURN.format(name=agent.name, heard=entries))
    return ChatRequest(
        model=agent.model,
        messages=(
            ChatMessage("system", _system(prompt, specs)),
            ChatMessage("user", _conversation(prompt, settings)),
            ChatMessage("user", "\n\n".join(lines)),
        ),
        temperature=agent.temperature,
        max_tokens=settings.listen_max_tokens + settings.reasoning_allowance_tokens,
        reasoning_effort=reasoning_effort(listen_effort(agent.reasoning_effort)),
    )


def build_outburst_request(
    prompt: PromptInput,
    provoked_seq: int,
    specs: Sequence[ActionSpec],
    settings: PromptSettings,
) -> ChatRequest:
    """The speaking prompt, ended by the outburst turn for the message that provoked it."""
    agent = prompt.agent
    lines = _news_lines(prompt)
    refusal = _refusal_line(prompt)
    if refusal is not None:
        lines.append(refusal)
    note = _withheld_note(prompt)
    if note is not None:
        lines.append(note)
    if prompt.hand_raised:
        lines.append(HAND_UP)
    lines.append(CEILING_LINES[prompt.glasl_ceiling])
    lines.append(
        OUTBURST_TURN.format(
            seq=provoked_seq, name=agent.name, max_tokens=settings.outburst_max_tokens
        )
    )
    return ChatRequest(
        model=agent.model,
        messages=(
            ChatMessage("system", _system(prompt, specs)),
            ChatMessage("user", _conversation(prompt, settings)),
            ChatMessage("user", "\n\n".join(lines)),
        ),
        temperature=agent.temperature,
        max_tokens=settings.outburst_max_tokens + settings.reasoning_allowance_tokens,
        reasoning_effort=reasoning_effort(listen_effort(agent.reasoning_effort)),
    )
