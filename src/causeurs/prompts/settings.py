"""The settings the prompt builder and the conversation renderer share."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptSettings:
    quote_max_chars: int = 80
    conversation_max_tokens: int = 6000
    conversation_keep_tokens: int = 3000
    reasoning_allowance_tokens: int = 2000
    listen_max_tokens: int = 400
    listen_max_messages: int = 5
    outburst_max_tokens: int = 60
    length_slack: float = 1.5
