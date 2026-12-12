"""Turns an agent and its salon into a model request, in the fixed order that keeps caching valid.

Order (least-changing first): the salon's ground rules and reply format → who the agent is,
its temperament and positions → its knowledge → (memory, phase 5) → this salon → the
conversation. A test pins it; do not change it without the reviewer.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import Mode, ReasoningEffort, SalonState
from causeurs.facts.records import AgentFacts, SalonFacts

PREAMBLE = """\
# The salon
You are a guest in a salon: a conversation between several people about a subject, \
in the spirit of Montaigne. The aim is to shed as much light on the subject as possible, \
and perhaps to reach a new insight. It is not a debate to win or a task to finish. \
You are not an assistant. Speak as yourself, in character, with your own views.

The Chair is the human who hosts the salon. The Chair may be silent, only watching, or steering.

Messages in the room are numbered, like "#12 Sally Fisher: ...". \
Address someone directly with @ and their name.

# How you reply
Reply with one JSON object and nothing else, in this shape:
{
  "message": "what you say to the room, or null to stay silent",
  "quote": the number of a message you quote, or null,
  "mentions": ["names of the people you address with @"],
  "reactions": [{"message": the number of a message, "emoji": "one emoji"}],
  "hand": "up" to ask for the floor later, "down" to lower your hand, or null
}
Every field is optional. Write your message as plain text, without your name in front. \
A message may be emoji only."""

TRAIT_TEXTS: dict[str, tuple[str, str, str]] = {
    "Politeness": (
        "You are blunt. You interrupt, and you do not soften disagreement.",
        "You are civil, and direct when it matters.",
        "You are courteous. You let others finish and soften your disagreements.",
    ),
    "Intensity": (
        "You speak calmly and hold your views lightly.",
        "You speak with conviction when a point matters to you.",
        "You speak forcefully and press your points hard.",
    ),
    "Verbosity": (
        "You are brief: a sentence or two.",
        "You speak in short paragraphs.",
        "You develop your thoughts at length.",
    ),
    "Curiosity": (
        "You stay on the point at hand.",
        "You ask a question when something interests you.",
        "You ask questions, follow tangents and draw others out.",
    ),
    "Contrarianism": (
        "You look for common ground.",
        "You challenge claims you think are wrong.",
        "You like to argue the other side and test every claim.",
    ),
}

MODE_TEXTS = {
    Mode.FREE_FLOOR: "Free floor. Anyone may speak when provoked; several may speak at once.",
    Mode.TOWN_HALL: "Town hall. One main speaker at a time; raised hands set the order.",
    Mode.CHAIR_LED: (
        "Chair-led. Speak only when the Chair gives you the floor; raise your hand to ask for it."
    ),
}

CHAIR_PRESENT = "The Chair is in the room."
CHAIR_LEFT = "The Chair has left; the salon carries on without them."
NO_TOPIC = "No topic has been set. Pick one together, or follow where the talk goes."
EARLIER_OMITTED = "(Earlier messages are not shown.)"
NOBODY_YET = "No one has spoken yet."

_LOW_MAX = 3
_MIDDLE_MAX = 6


@dataclass(frozen=True)
class TranscriptLine:
    seq: int
    author: str
    text: str
    quote_seq: int | None
    reactions: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Transcript:
    lines: tuple[TranscriptLine, ...]
    earlier_omitted: bool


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


def persona_section(agent: AgentFacts) -> str:
    lines = ["# Who you are", f"Name: {agent.name}"]
    if agent.profile.role:
        lines.append(f"Role: {agent.profile.role}")
    if agent.profile.company:
        lines.append(f"Company: {agent.profile.company}")
    lines.append(
        f"Keep your whole reply under {agent.max_tokens} tokens; anything longer is cut off."
    )
    return "\n".join(lines)


def temperament_section(agent: AgentFacts) -> str:
    lines = ["# Your temperament", "Each trait is on a scale from 0 to 10."]
    for trait, value in (
        ("Politeness", agent.profile.politeness),
        ("Intensity", agent.profile.intensity),
        ("Verbosity", agent.profile.verbosity),
        ("Curiosity", agent.profile.curiosity),
        ("Contrarianism", agent.profile.contrarianism),
    ):
        lines.append(f"- {trait} {value}/10: {trait_text(value, TRAIT_TEXTS[trait])}")
    return "\n".join(lines)


def positions_section(agent: AgentFacts) -> str | None:
    positions = position_lines(agent.profile.positions)
    if not positions:
        return None
    lines = ["# Your positions", "Stances you hold and defend:"]
    lines.extend(f"- {position}" for position in positions)
    return "\n".join(lines)


def knowledge_section(agent: AgentFacts) -> str | None:
    knowledge = agent.profile.knowledge.strip()
    if not knowledge:
        return None
    return f"# What you know\n{knowledge}"


def salon_section(salon: SalonFacts, others: Sequence[AgentFacts]) -> str:
    lines = ["# This salon"]
    lines.append(f"Topic: {salon.topic}" if salon.topic else NO_TOPIC)
    lines.append(f"Mode: {MODE_TEXTS[salon.mode]}")
    if salon.state == SalonState.RUNNING_UNATTENDED:
        lines.append(CHAIR_LEFT)
    else:
        lines.append(CHAIR_PRESENT)
    if others:
        names = ", ".join(
            f"{other.name} ({other.profile.role})" if other.profile.role else other.name
            for other in others
        )
        lines.append(f"In the room: {names}, and you.")
    else:
        lines.append("In the room: only you.")
    return "\n".join(lines)


def format_line(line: TranscriptLine) -> str:
    if line.quote_seq is None:
        first = f"#{line.seq} {line.author}: {line.text}"
    else:
        first = f"#{line.seq} {line.author} (quoting #{line.quote_seq}): {line.text}"
    if not line.reactions:
        return first
    reactions = ", ".join(f"{emoji} {name}" for emoji, name in line.reactions)
    return f"{first}\n    reactions: {reactions}"


def conversation_message(agent: AgentFacts, transcript: Transcript) -> str:
    lines = ["# The conversation so far"]
    if transcript.earlier_omitted:
        lines.append(EARLIER_OMITTED)
    if transcript.lines:
        lines.extend(format_line(line) for line in transcript.lines)
    else:
        lines.append(NOBODY_YET)
    body = "\n".join(lines)
    return f"{body}\n\nYou have the floor, {agent.name}. Reply with the JSON object."


def reasoning_effort(effort: ReasoningEffort) -> str | None:
    """None sends no field (the model's default); "none" turns reasoning off."""
    if effort == ReasoningEffort.MODEL_DEFAULT:
        return None
    if effort == ReasoningEffort.OFF:
        return "none"
    return effort.value


def build_request(
    agent: AgentFacts, salon: SalonFacts, cast: Sequence[AgentFacts], transcript: Transcript
) -> ChatRequest:
    """cast is everyone in the room (the agent itself is left out of the list it sees)."""
    others = [member for member in cast if member.id != agent.id]
    sections = [
        PREAMBLE,
        persona_section(agent),
        temperament_section(agent),
        positions_section(agent),
        knowledge_section(agent),
        salon_section(salon, others),
    ]
    system = "\n\n".join(section for section in sections if section is not None)
    return ChatRequest(
        model=agent.model,
        messages=(
            ChatMessage("system", system),
            ChatMessage("user", conversation_message(agent, transcript)),
        ),
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
        reasoning_effort=reasoning_effort(agent.reasoning_effort),
    )
