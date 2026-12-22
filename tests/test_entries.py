"""Conversation entries keep what a message says, braces included."""

from causeurs.facts.enums import EventKind
from causeurs.facts.records import SalonEventFacts
from causeurs.prompts.conversation import render_entry
from causeurs.prompts.settings import PromptSettings

SETTINGS = PromptSettings()


def test_braces_in_a_message_are_kept() -> None:
    event = SalonEventFacts(
        1,
        EventKind.MESSAGE,
        {"seq": 1, "author_name": "Ida Holm", "text": "Use {name} here.", "quote_seq": None},
    )
    assert render_entry(event, SETTINGS) == "#1 Ida Holm: Use {name} here."
