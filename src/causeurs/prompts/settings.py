"""The settings the prompt builder and the conversation renderer share."""

import math
from dataclasses import dataclass

from causeurs.facts.enums import GuardCategory

GUARD_MAX_TOKENS = 50


@dataclass(frozen=True)
class PromptSettings:
    quote_max_chars: int = 80
    reasoning_allowance_tokens: int = 2000
    listen_max_tokens: int = 400
    listen_max_messages: int = 5
    outburst_max_tokens: int = 130
    length_slack: float = 1.5

    def length_limit(self, limit: int) -> int:
        """The most tokens a text of that length may run to, slack included."""
        return math.floor(limit * self.length_slack)


@dataclass(frozen=True)
class GuardSettings:
    """The model that checks messages and the categories it enforces."""

    model: str = ""
    hate: bool = True
    sexual: bool = True
    threats: bool = True
    private_persons: bool = True
    dangerous: bool = True
    max_tokens: int = GUARD_MAX_TOKENS
    temperature: float = 0.0

    def categories(self) -> tuple[GuardCategory, ...]:
        """The categories switched on, in the enum's order."""
        return tuple(category for category in GuardCategory if getattr(self, category.value))
