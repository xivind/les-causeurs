"""Whether a message is emoji only."""

import pytest

from causeurs.rules.emoji import is_emoji_only


@pytest.mark.parametrize("text", ["🔥", "👏👏 🎉", "❤️", "👍🏽", "👩‍🔬", "🇳🇴", "☀", "⌚", "⭐"])
def test_emoji_only(text: str) -> None:
    assert is_emoji_only(text)


@pytest.mark.parametrize("text", ["", "  ", "Yes 🔥", "1", "#", "!", "\u200d", "©", "→", "───"])
def test_not_emoji_only(text: str) -> None:
    assert not is_emoji_only(text)
