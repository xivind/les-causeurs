"""The guard's request and its verdict: one message checked before anyone sees it."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import GuardCategory
from causeurs.facts.records import AgentFacts
from causeurs.prompts.builder import listen_effort, reasoning_effort
from causeurs.prompts.reply import ReplyError, extract_json, folded
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.prompts.tokens import estimate_tokens
from causeurs.texts.guard import GUARD_HEAD, GUARD_RULES, GUARD_TAIL
from causeurs.texts.prompt import WITHHOLD_NEEDS_CATEGORY

GUARD_TEMPERATURE = 0.0


def guard_system(categories: Sequence[GuardCategory]) -> str:
    """The guard's system prompt: its head, one line per category, then its tail."""
    lines = [GUARD_HEAD]
    lines += [f"- {category.value}: {GUARD_RULES[category]}." for category in categories]
    lines.append(GUARD_TAIL)
    return "\n".join(lines)


def guard_reservation(text_limit: int, guard: GuardSettings, settings: PromptSettings) -> int:
    """Rough tokens a guard call may spend; 0 when no guardrail is on."""
    categories = guard.categories()
    if not categories:
        return 0
    return (
        estimate_tokens(guard_system(categories))
        + text_limit
        + guard.max_tokens
        + settings.reasoning_allowance_tokens
    )


def build_guard_request(
    text: str, author: AgentFacts, guard: GuardSettings, settings: PromptSettings
) -> ChatRequest:
    """One message, checked by the guard model at the author's listening effort."""
    return ChatRequest(
        model=guard.model or author.model,
        messages=(
            ChatMessage("system", guard_system(guard.categories())),
            ChatMessage("user", text),
        ),
        temperature=GUARD_TEMPERATURE,
        max_tokens=guard.max_tokens + settings.reasoning_allowance_tokens,
        reasoning_effort=reasoning_effort(listen_effort(author.reasoning_effort)),
    )


class GuardVerdict(BaseModel):
    """The guard's answer: a pass, or a withhold naming the rule it breaks."""

    verdict: Literal["pass", "withhold"]
    category: GuardCategory | None = None

    @field_validator("verdict", "category", mode="before")
    @classmethod
    def _ignores_case(cls, value: object) -> object:
        return folded(value)

    @model_validator(mode="after")
    def _withhold_names_a_category(self) -> "GuardVerdict":
        if self.verdict == "withhold" and self.category is None:
            raise ValueError(WITHHOLD_NEEDS_CATEGORY)
        return self


def parse_verdict(text: str) -> GuardVerdict:
    try:
        return GuardVerdict.model_validate_json(extract_json(text))
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        message = first["msg"]
        raise ReplyError(f"{where}: {message}" if where else message) from error
