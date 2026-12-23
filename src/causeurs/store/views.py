"""The salon's tables read for the browser: messages with their quotes and reactions, and the conversation in order."""  # noqa: E501  # the plan's exact module docstring

from collections.abc import Iterable
from typing import cast as type_cast

from peewee import fn

from causeurs.facts.enums import (
    AuthorKind,
    EventKind,
    SalonChange,
    StreamKind,
    SummaryStep,
    UsageKind,
)
from causeurs.facts.records import (
    ChangeView,
    MessageFacts,
    MessageView,
    ReactionFacts,
    SalonEventFacts,
    SummaryView,
)
from causeurs.rules.emoji import is_emoji_only
from causeurs.store.agents import agent_names
from causeurs.store.salon import (
    Mention,
    Message,
    Reaction,
    SalonEvent,
    TokenUsage,
    event_facts,
)
from causeurs.store.streams import entries_of_kind
from causeurs.texts.prompt import CHAIR_NAME


def _summary_views(salon_id: int) -> list[SummaryView]:
    """The summaries whose text was kept, by the last event each covers."""
    found = [
        SummaryView(int(kept.data["upto_seq"]), str(kept.data["text"]), kept.created_at)
        for kept in entries_of_kind(salon_id, StreamKind.SUMMARY)
        if kept.data["step"] == SummaryStep.WRITTEN.value and kept.data.get("text")
    ]
    return sorted(found, key=lambda view: view.upto_seq)


def conversation(salon_id: int) -> list[MessageView | ChangeView | SummaryView]:
    """Every message and change to the salon, in the order of their salon events, and each
    summary after the last event it covers."""
    summaries = _summary_views(salon_id)
    messages = _message_views(salon_id)
    rows = (
        SalonEvent.select()
        .where(
            (SalonEvent.salon == salon_id)
            & SalonEvent.kind.in_([EventKind.MESSAGE.value, EventKind.SALON_CHANGE.value])
        )
        .order_by(SalonEvent.seq)
    )
    entries: list[MessageView | ChangeView | SummaryView] = []
    for row in rows:
        while summaries and summaries[0].upto_seq < row.seq:
            entries.append(summaries.pop(0))
        event = event_facts(row)
        if event.kind is EventKind.MESSAGE:
            view = messages.get(int(event.data["seq"]))
            if view is not None:
                entries.append(view)
        else:
            entries.append(_change_view(row, event))
    return entries + summaries


def entry(salon_id: int, event_seq: int) -> MessageView | ChangeView | None:
    """What that event shows now: its message, the message it reacts to, or its change."""
    row = SalonEvent.get_or_none((SalonEvent.salon == salon_id) & (SalonEvent.seq == event_seq))
    if row is None:
        return None
    event = event_facts(row)
    if event.kind is EventKind.SALON_CHANGE:
        return _change_view(row, event)
    key = "seq" if event.kind is EventKind.MESSAGE else "message_seq"
    return _message_views(salon_id).get(int(event.data[key]))


def last_event(salon_id: int) -> int:
    """The highest event number, 0 when there is none."""
    highest = SalonEvent.select(fn.MAX(SalonEvent.seq)).where(SalonEvent.salon == salon_id).scalar()
    return type_cast(int, highest) if highest is not None else 0


def tokens_by_agent(salon_id: int) -> dict[int, dict[UsageKind, int]]:
    """Prompt plus completion tokens by agent and kind, one query; agents with no call are out."""
    rows = type_cast(
        Iterable[tuple[int, str, int]],
        TokenUsage.select(
            TokenUsage.agent,
            TokenUsage.kind,
            fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens),
        )
        .where(TokenUsage.salon == salon_id)
        .group_by(TokenUsage.agent, TokenUsage.kind)
        .tuples(),
    )
    by_agent: dict[int, dict[UsageKind, int]] = {}
    for agent_id, kind, total in rows:
        totals = by_agent.setdefault(agent_id, dict.fromkeys(UsageKind, 0))
        totals[UsageKind(kind)] = total
    return by_agent


def _change_view(row: SalonEvent, event: SalonEventFacts) -> ChangeView:
    return ChangeView(
        seq=event.seq,
        change=SalonChange(event.data["change"]),
        value=str(event.data["value"]),
        at=row.created_at,
    )


def _message_views(salon_id: int) -> dict[int, MessageView]:
    names = agent_names()
    rows = list(Message.select().where(Message.salon == salon_id).order_by(Message.seq))
    mentions: dict[int, list[int]] = {}
    for message_id, agent_id in type_cast(
        Iterable[tuple[int, int]],
        Mention.select(Mention.message, Mention.agent)
        .join(Message, on=(Mention.message == Message.id))
        .where(Message.salon == salon_id)
        .order_by(Mention.id)
        .tuples(),
    ):
        mentions.setdefault(message_id, []).append(agent_id)
    reactions: dict[int, dict[str, list[str]]] = {}
    for message_id, emoji, author in type_cast(
        Iterable[tuple[int, str, int | None]],
        Reaction.select(Reaction.message, Reaction.emoji, Reaction.author)
        .join(Message, on=(Reaction.message == Message.id))
        .where(Message.salon == salon_id)
        .order_by(Reaction.id)
        .tuples(),
    ):
        reactions.setdefault(message_id, {}).setdefault(emoji, []).append(
            CHAIR_NAME if author is None else names[author]
        )
    facts_by_seq = {
        row.seq: MessageFacts(
            seq=row.seq,
            author_kind=AuthorKind(row.author_kind),
            author_id=row.author_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
            author_name=(
                CHAIR_NAME
                if row.author_id is None  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
                else names[row.author_id]  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
            ),
            text=row.text,
            quote_seq=row.quote_seq,
            beat=row.beat,
            mention_ids=tuple(mentions.get(row.id, ())),
        )
        for row in rows
    }
    views: dict[int, MessageView] = {}
    for row in rows:
        facts = facts_by_seq[row.seq]
        quote = None if facts.quote_seq is None else facts_by_seq.get(facts.quote_seq)
        views[row.seq] = MessageView(
            message=facts,
            at=row.created_at,
            quote=quote,
            reactions=tuple(
                ReactionFacts(emoji, tuple(names))
                for emoji, names in reactions.get(row.id, {}).items()
            ),
            emoji_only=is_emoji_only(facts.text),
        )
    return views
