"""The agent's request to tidy its own notes: who it is, what it holds and what it noted."""

import math

from pydantic import BaseModel, ValidationError, field_validator

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import ReasoningEffort
from causeurs.facts.records import AgentFacts
from causeurs.prompts.builder import (
    assumptions_section,
    identity_lines,
    motivation_section,
    positions_section,
    reasoning_effort,
    temperament_section,
)
from causeurs.prompts.reply import ReplyError, extract_json
from causeurs.prompts.settings import PromptSettings
from causeurs.prompts.tokens import WORDS_PER_TOKEN
from causeurs.rules.evolution import EvolutionSettings
from causeurs.texts.evolution import (
    TIDY_KNOWLEDGE,
    TIDY_MEMORY,
    TIDY_NONE,
    TIDY_SYSTEM,
    TIDY_YOURS,
)

# The length is asked in lines: a limit in words made a model spend its whole reply counting them.
WORDS_PER_LINE = 30
MIN_LINES = 2


class Tidied(BaseModel):
    memory: str
    knowledge: str

    @field_validator("memory", "knowledge", mode="before")
    @classmethod
    def _text(cls, value: object) -> object:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else value


def parse_tidied(text: str) -> Tidied:
    try:
        return Tidied.model_validate_json(extract_json(text))
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        message = first["msg"]
        raise ReplyError(f"{where}: {message}" if where else message) from error


def build_tidy_request(
    agent: AgentFacts, evolution: EvolutionSettings, settings: PromptSettings
) -> ChatRequest:
    """Whatever the agent's own effort, it is asked not to reason: a model that does drafts its
    notes over and over there, until it has no room left to write them."""
    words = evolution.memory_max_tokens * evolution.tidied_share * WORDS_PER_TOKEN
    lines = max(MIN_LINES, math.floor(words / WORDS_PER_LINE))
    views = [
        section
        for section in (
            positions_section(agent, ()),
            motivation_section(agent, ()),
            assumptions_section(agent, ()),
        )
        if section is not None
    ]
    parts = [
        "\n".join(identity_lines(agent)),
        temperament_section(agent, ()),
        *views,
        f"{TIDY_YOURS}\n{agent.memory.strip() or TIDY_NONE}",
        f"{TIDY_MEMORY}\n{agent.memory_notes.strip() or TIDY_NONE}",
        f"{TIDY_KNOWLEDGE}\n{agent.knowledge_notes.strip() or TIDY_NONE}",
    ]
    return ChatRequest(
        model=agent.model,
        messages=(
            ChatMessage("system", TIDY_SYSTEM.format(name=agent.name, lines=lines)),
            ChatMessage("user", "\n\n".join(parts)),
        ),
        temperature=agent.temperature,
        max_tokens=evolution.memory_max_tokens + settings.reasoning_allowance_tokens,
        reasoning_effort=reasoning_effort(ReasoningEffort.OFF),
    )
