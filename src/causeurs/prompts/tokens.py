"""Rough token counts for responses that report no usage."""

import math

from causeurs.facts.chat import ChatRequest

WORDS_PER_TOKEN = 2 / 3  # an English word and its space are six characters, a token four


def estimate_tokens(text: str) -> int:
    """Rough token count from text length, for responses that report no usage."""
    return math.ceil(len(text) / 4)


def notes_tokens(memory_notes: str, knowledge_notes: str) -> int:
    """The two notes fields together, as tokens."""
    return estimate_tokens("\n".join(part for part in (memory_notes, knowledge_notes) if part))


def reservation(request: ChatRequest) -> int:
    """Rough tokens a call may spend: its prompt, plus its maximum reply."""
    return (
        sum(estimate_tokens(message.content) for message in request.messages) + request.max_tokens
    )
