"""The salon's tables and the functions that read and write them."""

import json
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from typing import cast as type_cast

from peewee import (
    BooleanField,
    CharField,
    ForeignKeyField,
    IntegerField,
    TextField,
    fn,
)

from causeurs.facts.enums import (
    AgentState,
    AuthorKind,
    EventKind,
    Mode,
    SalonChange,
    SalonState,
    UsageKind,
)
from causeurs.facts.records import (
    AgentFacts,
    CastMember,
    FloorFacts,
    MessageFacts,
    SalonEventFacts,
    SalonFacts,
    Stretch,
)
from causeurs.prompts.builder import Transcript, TranscriptLine
from causeurs.settings import SALON_TOKEN_CAP
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.db import BaseModel, UtcDateTimeField, database


class Salon(BaseModel):
    topic = TextField(default="")
    mode = CharField(default=Mode.FREE_FLOOR.value)
    state = CharField(default=SalonState.PAUSED.value)
    token_cap = IntegerField(default=SALON_TOKEN_CAP)
    beat = IntegerField(default=0)
    floor_agent = ForeignKeyField(Agent, null=True, on_delete="SET NULL")
    stretch_start_seq = IntegerField(default=1)
    stretch_topic = TextField(default="")
    stretch_mode = CharField(default=Mode.FREE_FLOOR.value)
    stretch_chair_present = BooleanField(default=True)
    created_at = UtcDateTimeField()


class Invitation(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    snoozed = BooleanField(default=False)
    state = CharField(default=AgentState.LISTENING.value)
    hand_raised_at = UtcDateTimeField(null=True)
    last_picked_beat = IntegerField(default=0)

    class Meta:
        indexes = ((("salon", "agent"), True),)


class Message(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    seq = IntegerField()
    author = ForeignKeyField(Agent, null=True)
    author_kind = CharField(default=AuthorKind.AGENT.value)
    text = TextField()
    quote_seq = IntegerField(null=True)
    beat = IntegerField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "seq"), True),)


class Mention(BaseModel):
    message = ForeignKeyField(Message, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")


class Reaction(BaseModel):
    message = ForeignKeyField(Message, on_delete="CASCADE")
    author = ForeignKeyField(Agent)
    emoji = CharField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("message", "author", "emoji"), True),)


class SalonEvent(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    seq = IntegerField()
    kind = CharField()
    payload = TextField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "seq"), True),)


class TokenUsage(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    kind = CharField()
    prompt_tokens = IntegerField()
    cached_tokens = IntegerField(default=0)
    completion_tokens = IntegerField()
    created_at = UtcDateTimeField()


@dataclass(frozen=True)
class NewMessage:
    author: AgentFacts | None
    text: str
    quote_seq: int | None
    mention_ids: tuple[int, ...]
    beat: int
    now: datetime


@dataclass(frozen=True)
class NewUsage:
    agent_id: int
    kind: UsageKind
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    now: datetime


def salon_facts(salon: Salon) -> SalonFacts:
    """The plain record of a salon row, with its stretch snapshot."""
    return SalonFacts(
        id=salon.id,
        topic=salon.topic,
        mode=Mode(salon.mode),
        state=SalonState(salon.state),
        token_cap=salon.token_cap,
        beat=salon.beat,
        floor_agent_id=salon.floor_agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        stretch=Stretch(
            start_seq=salon.stretch_start_seq,
            topic=salon.stretch_topic,
            mode=Mode(salon.stretch_mode),
            chair_present=salon.stretch_chair_present,
        ),
    )


def message_facts(message: Message) -> MessageFacts:
    """The plain record of a message row."""
    return MessageFacts(
        seq=message.seq,
        author_kind=AuthorKind(message.author_kind),
        author_id=message.author_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        author_name=author_name(message),
        text=message.text,
        quote_seq=message.quote_seq,
        beat=message.beat,
    )


def event_facts(event: SalonEvent) -> SalonEventFacts:
    return SalonEventFacts(
        seq=event.seq,
        kind=EventKind(event.kind),
        data=type_cast(Mapping[str, Any], json.loads(event.payload)),
    )


def author_name(message: Message) -> str:
    return "The Chair" if message.author is None else message.author.name


def create_salon(
    topic: str,
    mode: Mode,
    state: SalonState,
    token_cap: int | None,
    now: datetime,
) -> SalonFacts:
    """Store a new salon; its stretch is the salon's own topic, mode and chair presence."""
    values: dict[str, object] = {
        "topic": topic,
        "mode": mode.value,
        "state": state.value,
        "stretch_start_seq": 1,
        "stretch_topic": topic,
        "stretch_mode": mode.value,
        "stretch_chair_present": state == SalonState.RUNNING,
        "created_at": now,
    }
    if token_cap is not None:
        values["token_cap"] = token_cap
    return salon_facts(Salon.create(**values))


def invite(salon_id: int, agent_id: int) -> None:
    Invitation.create(salon=salon_id, agent=agent_id)


def get_salon(salon_id: int) -> SalonFacts:
    return salon_facts(Salon.get_by_id(salon_id))


def salon_ids_in_states(states: Collection[SalonState]) -> list[int]:
    rows = (
        Salon.select(Salon.id)
        .where(Salon.state.in_([state.value for state in states]))
        .order_by(Salon.id)
    )
    return [row.id for row in rows]


def set_state(salon_id: int, state: SalonState) -> None:
    Salon.update(state=state.value).where(Salon.id == salon_id).execute()


def set_topic(salon_id: int, topic: str) -> None:
    Salon.update(topic=topic).where(Salon.id == salon_id).execute()


def set_mode(salon_id: int, mode: Mode) -> None:
    Salon.update(mode=mode.value).where(Salon.id == salon_id).execute()


def set_floor(salon_id: int, agent_id: int | None) -> None:
    Salon.update(floor_agent=agent_id).where(Salon.id == salon_id).execute()


def set_stretch(salon_id: int, stretch: Stretch) -> None:
    Salon.update(
        stretch_start_seq=stretch.start_seq,
        stretch_topic=stretch.topic,
        stretch_mode=stretch.mode.value,
        stretch_chair_present=stretch.chair_present,
    ).where(Salon.id == salon_id).execute()


def start_beat(salon_id: int) -> int:
    """Increment the salon's beat and return it."""
    beat = Salon.get_by_id(salon_id).beat + 1
    Salon.update(beat=beat).where(Salon.id == salon_id).execute()
    return beat


def cast(salon_id: int) -> list[CastMember]:
    """Every invitation in the salon, by agent id, snoozed ones included."""
    rows = (
        Invitation.select(Invitation, Agent)
        .join(Agent)
        .where(Invitation.salon == salon_id)
        .order_by(Agent.id)
    )
    return [
        CastMember(
            agent=agent_facts(row.agent),
            snoozed=row.snoozed,
            state=AgentState(row.state),
            hand_raised_at=row.hand_raised_at,
            last_picked_beat=row.last_picked_beat,
        )
        for row in rows
    ]


def floor_facts(salon_id: int) -> FloorFacts:
    """What the floor rules read: the message count, each agent's last seq, and the mentions."""
    total = Message.select().where(Message.salon == salon_id).count()
    last_rows = type_cast(
        Iterable[tuple[int, int]],
        Message.select(Message.author, fn.MAX(Message.seq))
        .where(Message.salon == salon_id)
        .group_by(Message.author)
        .tuples(),
    )
    mention_rows = type_cast(
        Iterable[tuple[int, int, int | None]],
        Mention.select(Mention.agent, Message.seq, Message.author)
        .join(Message, on=(Mention.message == Message.id))
        .where(Message.salon == salon_id)
        .tuples(),
    )
    return FloorFacts(
        total_messages=total,
        last_seq=dict(last_rows),
        mentions=tuple(mention_rows),
    )


def set_last_picked(salon_id: int, agent_id: int, beat: int) -> None:
    Invitation.update(last_picked_beat=beat).where(
        (Invitation.salon == salon_id) & (Invitation.agent == agent_id)
    ).execute()


def set_hand(salon_id: int, agent_id: int, raised_at: datetime | None) -> bool:
    """Set the hand; False when it was already up or already down."""
    invitation = Invitation.get((Invitation.salon == salon_id) & (Invitation.agent == agent_id))
    if (invitation.hand_raised_at is not None) == (raised_at is not None):
        return False
    Invitation.update(hand_raised_at=raised_at).where(Invitation.id == invitation.id).execute()
    return True


def set_agent_state(salon_id: int, agent_id: int, state: AgentState) -> bool:
    """Set the agent's state; False when it is unchanged."""
    invitation = Invitation.get((Invitation.salon == salon_id) & (Invitation.agent == agent_id))
    if invitation.state == state.value:
        return False
    Invitation.update(state=state.value).where(Invitation.id == invitation.id).execute()
    return True


def _add_event(
    salon_id: int, kind: EventKind, data: Mapping[str, Any], now: datetime
) -> SalonEvent:
    last = SalonEvent.select(fn.MAX(SalonEvent.seq)).where(SalonEvent.salon == salon_id).scalar()
    seq = (type_cast(int, last) if last is not None else 0) + 1
    return SalonEvent.create(
        salon=salon_id,
        seq=seq,
        kind=kind.value,
        payload=json.dumps(data, ensure_ascii=False),
        created_at=now,
    )


def add_message(salon_id: int, new: NewMessage) -> tuple[MessageFacts, SalonEventFacts]:
    """Store the message, its mentions and its event in one transaction."""
    with database.atomic():
        quote = (
            Message.get_or_none((Message.salon == salon_id) & (Message.seq == new.quote_seq))
            if new.quote_seq is not None
            else None
        )
        last = Message.select(fn.MAX(Message.seq)).where(Message.salon == salon_id).scalar()
        seq = (type_cast(int, last) if last is not None else 0) + 1
        kind = AuthorKind.AGENT if new.author is not None else AuthorKind.CHAIR
        author_id = new.author.id if new.author is not None else None
        name = new.author.name if new.author is not None else "The Chair"
        message = Message.create(
            salon=salon_id,
            seq=seq,
            author=author_id,
            author_kind=kind.value,
            text=new.text,
            quote_seq=new.quote_seq,
            beat=new.beat,
            created_at=new.now,
        )
        for agent_id in new.mention_ids:
            Mention.create(message=message, agent=agent_id)
        data = {
            "seq": seq,
            "author_kind": kind.value,
            "author_id": author_id,
            "author_name": name,
            "text": new.text,
            "quote_seq": new.quote_seq,
            "quote_author": author_name(quote) if quote is not None else None,
            "quote_text": quote.text if quote is not None else None,
            "mention_ids": list(new.mention_ids),
            "beat": new.beat,
        }
        event = _add_event(salon_id, EventKind.MESSAGE, data, new.now)
    return message_facts(message), event_facts(event)


def find_message(salon_id: int, seq: int) -> MessageFacts | None:
    row = Message.get_or_none((Message.salon == salon_id) & (Message.seq == seq))
    return None if row is None else message_facts(row)


def messages(salon_id: int) -> list[MessageFacts]:
    rows = Message.select().where(Message.salon == salon_id).order_by(Message.seq)
    return [message_facts(row) for row in rows]


def transcript(salon_id: int, limit: int) -> Transcript:
    """The last `limit` messages, oldest first, with their reactions (three queries)."""
    rows = list(
        Message.select(Message, Agent)
        .join(Agent)
        .where(Message.salon == salon_id)
        .order_by(Message.seq.desc())
        .limit(limit + 1)
    )
    earlier_omitted = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    ids = [row.id for row in rows]
    id_to_seq = {row.id: row.seq for row in rows}
    reaction_rows = type_cast(
        Iterable[tuple[int, str, str]],
        Reaction.select(Reaction.message, Reaction.emoji, Agent.name)
        .join(Agent, on=(Reaction.author == Agent.id))
        .where(Reaction.message.in_(ids))
        .order_by(Reaction.id)
        .tuples(),
    )
    by_seq: dict[int, list[tuple[str, str]]] = {}
    for message_id, emoji, name in reaction_rows:
        by_seq.setdefault(id_to_seq[message_id], []).append((emoji, name))
    lines = tuple(
        TranscriptLine(
            seq=row.seq,
            author=row.author.name if row.author is not None else "The Chair",
            text=row.text,
            quote_seq=row.quote_seq,
            reactions=tuple(by_seq.get(row.seq, [])),
        )
        for row in rows
    )
    return Transcript(lines=lines, earlier_omitted=earlier_omitted)


def add_reaction(
    salon_id: int,
    message_seq: int,
    author: AgentFacts,
    emoji: str,
    now: datetime,
) -> SalonEventFacts | None:
    """Store a reaction and its event; None when the author already gave that emoji."""
    message = Message.get((Message.salon == salon_id) & (Message.seq == message_seq))
    existing = Reaction.get_or_none(
        (Reaction.message == message) & (Reaction.author == author.id) & (Reaction.emoji == emoji)
    )
    if existing is not None:
        return None
    with database.atomic():
        Reaction.create(message=message, author=author.id, emoji=emoji, created_at=now)
        data = {
            "message_seq": message_seq,
            "message_author": author_name(message),
            "message_text": message.text,
            "author_id": author.id,
            "author_name": author.name,
            "emoji": emoji,
        }
        event = _add_event(salon_id, EventKind.REACTION, data, now)
    return event_facts(event)


def add_salon_change(
    salon_id: int, change: SalonChange, value: str, now: datetime
) -> SalonEventFacts:
    with database.atomic():
        event = _add_event(
            salon_id, EventKind.SALON_CHANGE, {"change": change.value, "value": value}, now
        )
    return event_facts(event)


def events_from(salon_id: int, start_seq: int) -> list[SalonEventFacts]:
    rows = (
        SalonEvent.select()
        .where((SalonEvent.salon == salon_id) & (SalonEvent.seq >= start_seq))
        .order_by(SalonEvent.seq)
    )
    return [event_facts(row) for row in rows]


def record_usage(salon_id: int, usage: NewUsage) -> None:
    TokenUsage.create(
        salon=salon_id,
        agent=usage.agent_id,
        kind=usage.kind.value,
        prompt_tokens=usage.prompt_tokens,
        cached_tokens=usage.cached_tokens,
        completion_tokens=usage.completion_tokens,
        created_at=usage.now,
    )


def agent_tokens(salon_id: int, agent_id: int) -> int:
    total = (
        TokenUsage.select(fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens))
        .where((TokenUsage.salon == salon_id) & (TokenUsage.agent == agent_id))
        .scalar()
    )
    return type_cast(int, total) if total is not None else 0


def salon_tokens(salon_id: int) -> int:
    total = (
        TokenUsage.select(fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens))
        .where(TokenUsage.salon == salon_id)
        .scalar()
    )
    return type_cast(int, total) if total is not None else 0
