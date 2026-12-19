"""Whether a message is emoji only, so the browser shows it larger."""

EMOJI_BLOCKS = (
    (0x2300, 0x23FF),
    (0x2600, 0x27BF),
    (0x2B00, 0x2BFF),
    (0x1F000, 0x1FAFF),
)
IGNORED = frozenset({" ", "\u200d", "\ufe0f"})


def is_emoji_only(text: str) -> bool:
    """At least one emoji, and nothing else but spaces and what joins emoji together."""
    remaining = [char for char in text if char not in IGNORED]
    return bool(remaining) and all(
        any(start <= ord(char) <= end for start, end in EMOJI_BLOCKS) for char in remaining
    )
