"""The Rapporteur's request for the running summary: the old one, and what is about to go."""

from collections.abc import Sequence

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.records import AgentFacts, SalonEventFacts, SalonFacts
from causeurs.prompts.builder import introduced, reasoning_effort
from causeurs.prompts.conversation import render_entry
from causeurs.prompts.settings import PromptSettings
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

SUMMARY_TEMPERATURE = 0.3
WORDS_PER_TOKEN = 2 / 3  # an English word and its space are six characters, a token four


def build_summary_request(
    rapporteur: AgentFacts,
    salon: SalonFacts,
    cast: Sequence[AgentFacts],
    events: Sequence[SalonEventFacts],
    settings: PromptSettings,
) -> ChatRequest:
    """Two messages: the Rapporteur's instructions, then the salon, the old summary and the part."""
    max_words = int(salon.summary_max_tokens * WORDS_PER_TOKEN)
    salon_lines = [
        SUMMARY_SALON,
        TOPIC_LINE.format(topic=salon.topic) if salon.topic else SUMMARY_NO_TOPIC,
    ]
    if salon.goal:
        salon_lines.append(GOAL_LINE.format(goal=salon.goal))
    names = ", ".join(introduced(agent) for agent in cast)
    salon_lines.append(SUMMARY_CAST.format(names=names))
    so_far_lines = [SUMMARY_SO_FAR, salon.stretch.summary or SUMMARY_NONE_YET]
    part_lines = [SUMMARY_PART]
    part_lines.extend(render_entry(event, settings) for event in events)
    user = "\n\n".join(
        [
            "\n".join(salon_lines),
            "\n".join(so_far_lines),
            "\n".join(part_lines),
            SUMMARY_TURN.format(max_words=max_words),
        ]
    )
    return ChatRequest(
        model=rapporteur.model,
        messages=(
            ChatMessage("system", SUMMARY_SYSTEM.format(max_words=max_words)),
            ChatMessage("user", user),
        ),
        temperature=SUMMARY_TEMPERATURE,
        max_tokens=salon.summary_max_tokens + settings.reasoning_allowance_tokens,
        reasoning_effort=reasoning_effort(rapporteur.reasoning_effort),
        plain_text=True,
    )
