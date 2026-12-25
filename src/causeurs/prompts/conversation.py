"""Renders the salon's events as the conversation, which only ever grows at the end."""

from collections.abc import Mapping, Sequence
from typing import Any

from causeurs.facts.enums import EventKind, Mode, SalonChange
from causeurs.facts.records import SalonEventFacts
from causeurs.prompts.settings import PromptSettings
from causeurs.prompts.tokens import estimate_tokens
from causeurs.texts.prompt import (
    CHANGE_TEXTS,
    CONVERSATION_HEADER,
    EARLIER_OMITTED,
    GOAL_CLEARED,
    MESSAGE_ENTRY,
    MODE_TEXTS,
    QUOTING_ENTRY,
    REACTION_ENTRY,
    TOPIC_CLEARED,
)


def excerpt(text: str, limit: int) -> str:
    """Collapse whitespace; cut past `limit` characters and mark the cut with an ellipsis."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[:limit].rstrip() + "…"


def render_entry(event: SalonEventFacts, settings: PromptSettings) -> str:
    """One event as one line of the conversation."""
    data = event.data
    if event.kind == EventKind.MESSAGE:
        if data["quote_seq"] is not None:
            quote = excerpt(str(data["quote_text"]), settings.quote_max_chars)
            return QUOTING_ENTRY.format(
                seq=data["seq"],
                author=data["author_name"],
                quote_seq=data["quote_seq"],
                quote_author=data["quote_author"],
                quote=quote,
                text=data["text"],
            )
        return MESSAGE_ENTRY.format(seq=data["seq"], author=data["author_name"], text=data["text"])
    if event.kind == EventKind.REACTION:
        quote = excerpt(str(data["message_text"]), settings.quote_max_chars)
        return REACTION_ENTRY.format(
            author=data["author_name"],
            emoji=data["emoji"],
            seq=data["message_seq"],
            message_author=data["message_author"],
            quote=quote,
        )
    return _render_change(SalonChange(data["change"]), data)


def _render_change(change: SalonChange, data: Mapping[str, Any]) -> str:
    text = CHANGE_TEXTS[change]
    if change == SalonChange.TOPIC:
        value = str(data["value"])
        return text.format(value=value) if value else TOPIC_CLEARED
    if change == SalonChange.MODE:
        return text.format(mode_text=MODE_TEXTS[Mode(data["value"])])
    if change == SalonChange.GOAL:
        value = str(data["value"])
        return text.format(value=value) if value else GOAL_CLEARED
    if change in (SalonChange.INVITED, SalonChange.SNOOZED, SalonChange.WOKEN):
        return text.format(value=data["value"])
    return text


def render_conversation(
    events: Sequence[SalonEventFacts], earlier_omitted: bool, settings: PromptSettings
) -> str:
    """The header, the omission note and one line per event; no line changes once written."""
    lines = [CONVERSATION_HEADER]
    if earlier_omitted:
        lines.append(EARLIER_OMITTED)
    lines.extend(render_entry(event, settings) for event in events)
    return "\n".join(lines)


def oldest_within(
    events: Sequence[SalonEventFacts], limit: int, settings: PromptSettings
) -> Sequence[SalonEventFacts]:
    """The oldest events that fit the limit together; at least one, if there is any."""
    taken: list[SalonEventFacts] = []
    used = 0
    for event in events:
        cost = estimate_tokens(render_entry(event, settings))
        if taken and used + cost > limit:
            break
        taken.append(event)
        used += cost
    return taken


def jump_start(
    events: Sequence[SalonEventFacts], limit: int, settings: PromptSettings
) -> int | None:
    """The seq a jump would start at, or None while the whole conversation fits the limit; a
    jump keeps the newest half of it."""
    costs = [estimate_tokens(render_entry(event, settings)) for event in events]
    if sum(costs) <= limit:
        return None
    keep = limit // 2
    kept = 0
    earliest = events[-1].seq
    for event, cost in zip(reversed(events), reversed(costs), strict=True):
        if kept and kept + cost > keep:
            break
        kept += cost
        earliest = event.seq
    return earliest
