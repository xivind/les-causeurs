"""Rough token counts for responses that report no usage."""

import math


def estimate_tokens(text: str) -> int:
    """Rough token count from text length, for responses that report no usage."""
    return math.ceil(len(text) / 4)
