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
    FloatField,
    ForeignKeyField,
    IntegerField,
    TextField,
    fn,
)

from causeurs.catalog.records import (
    SALON_CONVERSATION_MAX_TOKENS,
    SALON_MAX_AGENTS,
    SALON_SUMMARY_MAX_TOKENS,
    SALON_TOKEN_CAP,
    SalonSettings,
)
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    AuthorKind,
    EventKind,
    Limit,
    Mode,
    Phase,
    Problem,
    SalonChange,
    SalonState,
    Stance,
    Thread,
    Tone,
    UsageKind,
)
from causeurs.facts.records import (
    START_ENGAGEMENT,
    AgentFacts,
    CastMember,
    EpisodeFacts,
    FloorFacts,
    MentionFacts,
    MessageFacts,
    ReportFacts,
    RowBound,
    SalonEventFacts,
    SalonFacts,
    SalonStateFacts,
    Stretch,
    TimedEvent,
    UsageLine,
    UsageTotals,
)
from causeurs.store.agents import Agent, agents_by_id, get_agent
from causeurs.store.db import BaseModel, UtcDateTimeField, database
from causeurs.texts.prompt import CHAIR_NAME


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
    goal = TextField(default="")
    stretch_goal = TextField(default="")
    max_agents = IntegerField(default=SALON_MAX_AGENTS)
    stretch_cast = TextField(default="[]")
    stretch_summary = TextField(default="")
    stretch_summary_seq = IntegerField(default=0)
    conversation_max_tokens = IntegerField(default=SALON_CONVERSATION_MAX_TOKENS)
    summary_max_tokens = IntegerField(default=SALON_SUMMARY_MAX_TOKENS)


class SalonNumber(BaseModel):
    """The highest number a salon was given, in one row: a deleted salon's number is never given
    again, so an old link leads nowhere rather than to another salon."""

    last = IntegerField()


class Invitation(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    snoozed = BooleanField(default=False)
    state = CharField(default=AgentState.LISTENING.value)
    hand_raised_at = UtcDateTimeField(null=True)
    last_picked_beat = IntegerField(default=0)
    engagement = FloatField(default=START_ENGAGEMENT)
    low_streak = IntegerField(default=0)
    heard_seq = IntegerField(default=0)
    turn_seq = IntegerField(default=0)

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
    author = ForeignKeyField(Agent, null=True)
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
        indexes = ((("salon", "seq"), True), (("salon", "created_at", "id"), False))


class TokenUsage(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    kind = CharField()
    prompt_tokens = IntegerField()
    cached_tokens = IntegerField(default=0)
    completion_tokens = IntegerField()
    created_at = UtcDateTimeField()
    reasoning_tokens = IntegerField(default=0)


class Report(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    message_seq = IntegerField()
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    relevance = IntegerField()
    challenged = BooleanField()
    stance = CharField()
    thread = CharField()
    moved = BooleanField()
    tone = CharField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "message_seq", "agent"), True),)


class ArcState(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    message_seq = IntegerField()
    phase = CharField()
    taking_sides = FloatField()
    disagreement = FloatField()
    heat = FloatField()
    stage = IntegerField()
    moved_since_debate = BooleanField()
    answers = FloatField()
    forks = FloatField()
    repeats = FloatField()
    ignores = FloatField()
    servile = IntegerField()
    episodes = TextField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "message_seq"), True),)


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
    reasoning_tokens: int = 0


def salon_facts(salon: Salon) -> SalonFacts:
    """The plain record of a salon row, with its stretch snapshot."""
    return SalonFacts(
        id=salon.id,
        topic=salon.topic,
        mode=Mode(salon.mode),
        state=SalonState(salon.state),
        token_cap=salon.token_cap,
        max_agents=salon.max_agents,
        conversation_max_tokens=salon.conversation_max_tokens,
        summary_max_tokens=salon.summary_max_tokens,
        beat=salon.beat,
        floor_agent_id=salon.floor_agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        stretch=Stretch(
            start_seq=salon.stretch_start_seq,
            topic=salon.stretch_topic,
            mode=Mode(salon.stretch_mode),
            chair_present=salon.stretch_chair_present,
            goal=salon.stretch_goal,
            cast_ids=tuple(type_cast(list[int], json.loads(salon.stretch_cast))),
            summary=salon.stretch_summary,
            summary_seq=salon.stretch_summary_seq,
        ),
        goal=salon.goal,
    )


def message_facts(message: Message) -> MessageFacts:
    """The plain record of a message row, with the agents it mentions in order."""
    mention_rows = type_cast(
        Iterable[tuple[int]],
        Mention.select(Mention.agent)
        .where(Mention.message == message.id)
        .order_by(Mention.id)
        .tuples(),
    )
    return MessageFacts(
        seq=message.seq,
        author_kind=AuthorKind(message.author_kind),
        author_id=message.author_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        author_name=author_name(message),
        text=message.text,
        quote_seq=message.quote_seq,
        beat=message.beat,
        mention_ids=tuple(agent_id for (agent_id,) in mention_rows),
    )


def event_facts(event: SalonEvent) -> SalonEventFacts:
    return SalonEventFacts(
        seq=event.seq,
        kind=EventKind(event.kind),
        data=type_cast(Mapping[str, Any], json.loads(event.payload)),
    )


def author_name(message: Message) -> str:
    author_id = message.author_id  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
    return CHAIR_NAME if author_id is None else get_agent(author_id).name


def create_salon(
    topic: str,
    mode: Mode,
    state: SalonState,
    settings: SalonSettings,
    now: datetime,
) -> SalonFacts:
    """Store a new salon; its stretch is the salon's own topic, mode and chair presence."""
    with database.atomic():
        SalonNumber.update(last=SalonNumber.last + 1).execute()
        row = Salon.create(
            id=SalonNumber.select(SalonNumber.last).scalar(),
            topic=topic,
            mode=mode.value,
            state=state.value,
            token_cap=settings.token_cap,
            max_agents=settings.max_agents,
            conversation_max_tokens=settings.conversation_max_tokens,
            summary_max_tokens=settings.summary_max_tokens,
            stretch_start_seq=1,
            stretch_topic=topic,
            stretch_mode=mode.value,
            stretch_chair_present=state == SalonState.RUNNING,
            stretch_goal="",
            created_at=now,
        )
    return salon_facts(row)


def invite(salon_id: int, agent_id: int) -> None:
    """Invite the agent; it has heard everything already said in the salon."""
    last = Message.select(fn.MAX(Message.seq)).where(Message.salon == salon_id).scalar()
    heard_seq = type_cast(int, last) if last is not None else 0
    Invitation.create(salon=salon_id, agent=agent_id, heard_seq=heard_seq)


def invitation_counts() -> dict[int, int]:
    """Agent id to its number of invitations; agents with none are left out."""
    rows = type_cast(
        Iterable[tuple[int, int]],
        Invitation.select(Invitation.agent, fn.COUNT(Invitation.id))
        .group_by(Invitation.agent)
        .tuples(),
    )
    return dict(rows)


def get_salon(salon_id: int) -> SalonFacts:
    return salon_facts(Salon.get_by_id(salon_id))


def find_salon(salon_id: int) -> SalonFacts | None:
    """The salon, or None when no salon has that id."""
    row = Salon.get_or_none(Salon.id == salon_id)
    return None if row is None else salon_facts(row)


def all_salons() -> list[SalonFacts]:
    """Every salon, by id."""
    return [salon_facts(row) for row in Salon.select().order_by(Salon.id)]


def last_activity(salon_id: int) -> datetime:
    """When the newest salon event was written, or the salon was created if it has none."""
    newest = (
        SalonEvent.select()
        .where(SalonEvent.salon == salon_id)
        .order_by(SalonEvent.created_at.desc())
        .first()
    )
    if newest is not None:
        return type_cast(datetime, newest.created_at)
    return type_cast(datetime, Salon.get_by_id(salon_id).created_at)


def delete_salon(salon_id: int) -> None:
    """Delete the salon; its foreign keys delete everything tied to it."""
    Salon.delete().where(Salon.id == salon_id).execute()


def salon_ids_in_states(states: Collection[SalonState]) -> list[int]:
    rows = (
        Salon.select(Salon.id)
        .where(Salon.state.in_([state.value for state in states]))
        .order_by(Salon.id)
    )
    return [row.id for row in rows]


def salons_of(agent_id: int, states: Collection[SalonState]) -> list[SalonFacts]:
    """The salons in those states that the agent is invited to, by id."""
    rows = (
        Salon.select()
        .join(Invitation, on=(Invitation.salon == Salon.id))
        .where((Invitation.agent == agent_id) & Salon.state.in_([state.value for state in states]))
        .order_by(Salon.id)
    )
    return [salon_facts(row) for row in rows]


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
        stretch_goal=stretch.goal,
        stretch_cast=json.dumps(list(stretch.cast_ids)),
        stretch_summary=stretch.summary,
        stretch_summary_seq=stretch.summary_seq,
    ).where(Salon.id == salon_id).execute()


def set_summary(salon_id: int, text: str, upto_seq: int) -> None:
    """Store the running summary, and the last event it covers."""
    Salon.update(stretch_summary=text, stretch_summary_seq=upto_seq).where(
        Salon.id == salon_id
    ).execute()


def set_goal(salon_id: int, goal: str) -> None:
    Salon.update(goal=goal).where(Salon.id == salon_id).execute()


def set_limit(salon_id: int, limit: Limit, value: int) -> None:
    Salon.update({limit.value: value}).where(Salon.id == salon_id).execute()


def start_beat(salon_id: int) -> int:
    """Increment the salon's beat and return it."""
    beat = Salon.get_by_id(salon_id).beat + 1
    Salon.update(beat=beat).where(Salon.id == salon_id).execute()
    return beat


def cast(salon_id: int) -> list[CastMember]:
    """Every invitation in the salon, by agent id, snoozed ones included."""
    rows = Invitation.select().where(Invitation.salon == salon_id).order_by(Invitation.agent)
    agents = agents_by_id(
        [row.agent_id for row in rows]  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
    )
    return [
        CastMember(
            agent=agents[row.agent_id],  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
            snoozed=row.snoozed,
            state=AgentState(row.state),
            hand_raised_at=row.hand_raised_at,
            last_picked_beat=row.last_picked_beat,
            engagement=row.engagement,
            low_streak=row.low_streak,
            heard_seq=row.heard_seq,
            turn_seq=row.turn_seq,
        )
        for row in rows
    ]


def floor_facts(salon_id: int, beat: int) -> FloorFacts:
    """What the floor rules read: the message count and each agent's last seq over all
    messages, the mentions someone may not have answered yet, and the last beat's reports."""
    total = Message.select().where(Message.salon == salon_id).count()
    last_rows = type_cast(
        Iterable[tuple[int, int]],
        Message.select(Message.author, fn.MAX(Message.seq))
        .where(Message.salon == salon_id)
        .group_by(Message.author)
        .tuples(),
    )
    read_by_all = (
        Invitation.select(fn.MIN(Invitation.turn_seq)).where(Invitation.salon == salon_id).scalar()
    )
    mention_rows = type_cast(
        Iterable[tuple[int, int, int | None, int]],
        Mention.select(Mention.agent, Message.seq, Message.author, Message.id)
        .join(Message, on=(Mention.message == Message.id))
        .where((Message.salon == salon_id) & (Message.seq > (read_by_all or 0)))
        .tuples(),
    )
    named: dict[int, int] = {}
    for _, _, _, message_id in mention_rows:
        named[message_id] = named.get(message_id, 0) + 1
    seq_rows = type_cast(
        Iterable[tuple[int]],
        Message.select(Message.seq)
        .where(
            (Message.salon == salon_id)
            & (Message.beat == beat)
            & (Message.author_kind != AuthorKind.RAPPORTEUR.value)
        )
        .tuples(),
    )
    return FloorFacts(
        total_messages=total,
        last_seq=dict(last_rows),
        mentions=tuple(
            MentionFacts(agent_id, seq, author, named[message_id])
            for agent_id, seq, author, message_id in mention_rows
        ),
        reports=tuple(reports(salon_id, [seq for (seq,) in seq_rows])),
        remark_seqs=frozenset(remark_seqs(salon_id)),
        early_agreement=_early_agreement(salon_id),
    )


def _early_agreement(salon_id: int) -> bool:
    """Whether the salon's last state holds an early-agreement episode."""
    state = last_state(salon_id)
    return state is not None and any(
        episode.problem is Problem.EARLY_AGREEMENT for episode in state.episodes
    )


def set_last_picked(salon_id: int, agent_id: int, beat: int) -> None:
    Invitation.update(last_picked_beat=beat).where(
        (Invitation.salon == salon_id) & (Invitation.agent == agent_id)
    ).execute()


def set_engagement(salon_id: int, agent_id: int, engagement: float, low_streak: int) -> None:
    Invitation.update(engagement=engagement, low_streak=low_streak).where(
        (Invitation.salon == salon_id) & (Invitation.agent == agent_id)
    ).execute()


def set_heard(salon_id: int, agent_id: int, seq: int) -> None:
    """Note what the agent has heard; what it has heard is never taken back."""
    Invitation.update(heard_seq=seq).where(
        (Invitation.salon == salon_id)
        & (Invitation.agent == agent_id)
        & (Invitation.heard_seq < seq)
    ).execute()


def set_turn(salon_id: int, agent_id: int, seq: int) -> None:
    """Note the newest message the agent had read when it last had its turn to speak."""
    Invitation.update(turn_seq=seq).where(
        (Invitation.salon == salon_id) & (Invitation.agent == agent_id)
    ).execute()


def set_snoozed(salon_id: int, agent_id: int, snoozed: bool) -> None:
    Invitation.update(snoozed=snoozed).where(
        (Invitation.salon == salon_id) & (Invitation.agent == agent_id)
    ).execute()


def set_hand(salon_id: int, agent_id: int, raised_at: datetime | None) -> bool:
    """Set the hand; False when nothing changed. A snoozed agent's hand stays down."""
    invitation = Invitation.get((Invitation.salon == salon_id) & (Invitation.agent == agent_id))
    if raised_at is not None and invitation.snoozed:
        return False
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
        if new.author is None:
            kind = AuthorKind.CHAIR
        elif new.author.kind is AgentKind.RAPPORTEUR:
            kind = AuthorKind.RAPPORTEUR
        else:
            kind = AuthorKind.AGENT
        author_id = new.author.id if new.author is not None else None
        name = new.author.name if new.author is not None else CHAIR_NAME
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


def messages_after(salon_id: int, seq: int) -> list[MessageFacts]:
    rows = (
        Message.select()
        .where((Message.salon == salon_id) & (Message.seq > seq))
        .order_by(Message.seq)
    )
    return [message_facts(row) for row in rows]


def messages_since(agent_id: int, since: datetime) -> int:
    """How many messages the agent has written after that time, in every salon."""
    return (
        Message.select().where((Message.author == agent_id) & (Message.created_at > since)).count()
    )


def wrote_message_after(salon_id: int, agent_id: int, since: datetime) -> bool:
    """Whether the agent has written a message in the salon after that time."""
    return (
        Message.select()
        .where(
            (Message.salon == salon_id)
            & (Message.author == agent_id)
            & (Message.created_at > since)
        )
        .exists()
    )


def last_seq(salon_id: int) -> int:
    """The highest message number in the salon, 0 when there is none."""
    row = Message.select(fn.MAX(Message.seq)).where(Message.salon == salon_id).scalar()
    return row or 0


def add_reaction(
    salon_id: int,
    message_seq: int,
    author: AgentFacts | None,
    emoji: str,
    now: datetime,
) -> SalonEventFacts | None:
    """Store a reaction and its event; None when the author already gave that emoji."""
    message = Message.get((Message.salon == salon_id) & (Message.seq == message_seq))
    by_author = Reaction.author.is_null() if author is None else Reaction.author == author.id
    existing = Reaction.get_or_none(
        (Reaction.message == message) & by_author & (Reaction.emoji == emoji)
    )
    if existing is not None:
        return None
    author_id = author.id if author is not None else None
    name = author.name if author is not None else CHAIR_NAME
    with database.atomic():
        Reaction.create(message=message, author=author_id, emoji=emoji, created_at=now)
        data = {
            "message_seq": message_seq,
            "message_author": author_name(message),
            "message_text": message.text,
            "author_id": author_id,
            "author_name": name,
            "emoji": emoji,
        }
        event = _add_event(salon_id, EventKind.REACTION, data, now)
    return event_facts(event)


def reacted_seqs(salon_id: int, agent_id: int) -> set[int]:
    """The numbers of the messages the agent has reacted to."""
    rows = type_cast(
        Iterable[tuple[int]],
        Reaction.select(Message.seq)
        .join(Message, on=(Reaction.message == Message.id))
        .where((Message.salon == salon_id) & (Reaction.author == agent_id))
        .tuples(),
    )
    return {seq for (seq,) in rows}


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


def events_beyond(salon_id: int, bound: RowBound | None, limit: int) -> list[TimedEvent]:
    """The salon's events beyond the bound, a page at a time."""
    query = SalonEvent.select().where(SalonEvent.salon == salon_id)
    if bound is not None:
        query = query.where(_event_beyond(bound))
    newest_first = bound is None or bound.older
    order = (
        (SalonEvent.created_at.desc(), SalonEvent.id.desc())
        if newest_first
        else (SalonEvent.created_at, SalonEvent.id)
    )
    return [
        TimedEvent(row_id=row.id, created_at=row.created_at, event=event_facts(row))
        for row in query.order_by(*order).limit(limit)
    ]


def _event_beyond(bound: RowBound) -> Any:
    """The events strictly on the bound's side of (at, row_id), an equal time falling to the id."""
    if bound.older:
        return (SalonEvent.created_at < bound.at) | (
            (SalonEvent.created_at == bound.at) & (SalonEvent.id < bound.row_id)
        )
    return (SalonEvent.created_at > bound.at) | (
        (SalonEvent.created_at == bound.at) & (SalonEvent.id > bound.row_id)
    )


def message_authors(salon_id: int, seqs: Collection[int]) -> dict[int, int | None]:
    """Each of those message numbers to its author's agent id, None for the Chair."""
    rows = type_cast(
        Iterable[tuple[int, int | None]],
        Message.select(Message.seq, Message.author)
        .where((Message.salon == salon_id) & (Message.seq.in_(list(seqs))))
        .tuples(),
    )
    return dict(rows)


def add_report(salon_id: int, report: ReportFacts, now: datetime) -> bool:
    """Store the agent's report on a message; False when it already reported on it."""
    existing = Report.get_or_none(
        (Report.salon == salon_id)
        & (Report.message_seq == report.message_seq)
        & (Report.agent == report.agent_id)
    )
    if existing is not None:
        return False
    Report.create(
        salon=salon_id,
        message_seq=report.message_seq,
        agent=report.agent_id,
        relevance=report.relevance,
        challenged=report.challenged,
        stance=report.stance.value,
        thread=report.thread.value,
        moved=report.moved,
        tone=report.tone.value,
        created_at=now,
    )
    return True


def reports(salon_id: int, message_seqs: Collection[int]) -> list[ReportFacts]:
    """The reports on those messages, by message seq, then agent id."""
    rows = (
        Report.select()
        .where((Report.salon == salon_id) & (Report.message_seq.in_(message_seqs)))
        .order_by(Report.message_seq, Report.agent)
    )
    return [
        ReportFacts(
            message_seq=row.message_seq,
            agent_id=row.agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
            relevance=row.relevance,
            challenged=row.challenged,
            stance=Stance(row.stance),
            thread=Thread(row.thread),
            moved=row.moved,
            tone=Tone(row.tone),
        )
        for row in rows
    ]


def add_state(salon_id: int, state: SalonStateFacts, now: datetime) -> None:
    """Store the salon's state after a message."""
    ArcState.create(
        salon=salon_id,
        message_seq=state.message_seq,
        phase=state.phase.value,
        taking_sides=state.taking_sides,
        disagreement=state.disagreement,
        heat=state.heat,
        stage=state.stage,
        moved_since_debate=state.moved_since_debate,
        answers=state.answers,
        forks=state.forks,
        repeats=state.repeats,
        ignores=state.ignores,
        servile=state.servile,
        episodes=json.dumps(
            [[episode.problem.value, episode.start_seq, episode.held] for episode in state.episodes]
        ),
        created_at=now,
    )


def state_facts(row: ArcState) -> SalonStateFacts:
    """The stored state as facts."""
    episodes = type_cast(list[tuple[str, int, int]], json.loads(row.episodes))
    return SalonStateFacts(
        message_seq=row.message_seq,
        phase=Phase(row.phase),
        taking_sides=row.taking_sides,
        disagreement=row.disagreement,
        heat=row.heat,
        stage=row.stage,
        moved_since_debate=row.moved_since_debate,
        answers=row.answers,
        forks=row.forks,
        repeats=row.repeats,
        ignores=row.ignores,
        servile=row.servile,
        episodes=tuple(
            EpisodeFacts(Problem(problem), start, held) for problem, start, held in episodes
        ),
    )


def last_state(salon_id: int) -> SalonStateFacts | None:
    """The state after the highest measured message, or None when there is none."""
    row = (
        ArcState.select()
        .where(ArcState.salon == salon_id)
        .order_by(ArcState.message_seq.desc())
        .first()
    )
    return None if row is None else state_facts(row)


def states(salon_id: int) -> list[SalonStateFacts]:
    """Every stored state, by message seq."""
    rows = ArcState.select().where(ArcState.salon == salon_id).order_by(ArcState.message_seq)
    return [state_facts(row) for row in rows]


def measured_authors(salon_id: int) -> list[tuple[int, int | None]]:
    """(seq, author id) of every message the arc measures: the Rapporteur's left out."""
    rows = type_cast(
        Iterable[tuple[int, int | None]],
        Message.select(Message.seq, Message.author)
        .where((Message.salon == salon_id) & (Message.author_kind != AuthorKind.RAPPORTEUR.value))
        .order_by(Message.seq)
        .tuples(),
    )
    return [(seq, author) for seq, author in rows]


def remark_seqs(salon_id: int) -> set[int]:
    """The seqs of the Rapporteur's messages."""
    rows = type_cast(
        Iterable[tuple[int]],
        Message.select(Message.seq)
        .where((Message.salon == salon_id) & (Message.author_kind == AuthorKind.RAPPORTEUR.value))
        .tuples(),
    )
    return {seq for (seq,) in rows}


def record_usage(salon_id: int, usage: NewUsage) -> None:
    TokenUsage.create(
        salon=salon_id,
        agent=usage.agent_id,
        kind=usage.kind.value,
        prompt_tokens=usage.prompt_tokens,
        cached_tokens=usage.cached_tokens,
        completion_tokens=usage.completion_tokens,
        reasoning_tokens=usage.reasoning_tokens,
        created_at=usage.now,
    )


def agent_tokens(salon_id: int, agent_id: int) -> int:
    total = (
        TokenUsage.select(fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens))
        .where((TokenUsage.salon == salon_id) & (TokenUsage.agent == agent_id))
        .scalar()
    )
    return type_cast(int, total) if total is not None else 0


def agent_tokens_by_kind(salon_id: int, agent_id: int) -> dict[UsageKind, int]:
    """The agent's prompt plus completion tokens in the salon, split by kind."""
    rows = type_cast(
        Iterable[tuple[str, int]],
        TokenUsage.select(
            TokenUsage.kind,
            fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens),
        )
        .where((TokenUsage.salon == salon_id) & (TokenUsage.agent == agent_id))
        .group_by(TokenUsage.kind)
        .tuples(),
    )
    totals = {UsageKind(kind): total for kind, total in rows}
    return {kind: totals.get(kind, 0) for kind in UsageKind}


def salon_tokens(salon_id: int) -> int:
    total = (
        TokenUsage.select(fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens))
        .where(TokenUsage.salon == salon_id)
        .scalar()
    )
    return type_cast(int, total) if total is not None else 0


def usage_totals(salon_id: int) -> UsageTotals:
    """Every model call of the salon, summed; zeros for a salon without calls."""
    rows = type_cast(
        Iterable[tuple[int, int | None, int | None, int | None]],
        TokenUsage.select(
            fn.COUNT(TokenUsage.id),
            fn.SUM(TokenUsage.prompt_tokens),
            fn.SUM(TokenUsage.cached_tokens),
            fn.SUM(TokenUsage.completion_tokens),
        )
        .where(TokenUsage.salon == salon_id)
        .tuples(),
    )
    calls, prompt_tokens, cached_tokens, completion_tokens = next(iter(rows))
    return UsageTotals(
        calls=calls,
        prompt_tokens=prompt_tokens or 0,
        cached_tokens=cached_tokens or 0,
        completion_tokens=completion_tokens or 0,
    )


def usage_lines(salon_id: int) -> list[UsageLine]:
    """The salon's model calls summed by agent and kind, by agent id, then kind."""
    rows = type_cast(
        Iterable[tuple[int, str, int, int, int, int, int]],
        TokenUsage.select(
            TokenUsage.agent,
            TokenUsage.kind,
            fn.COUNT(TokenUsage.id),
            fn.SUM(TokenUsage.prompt_tokens),
            fn.SUM(TokenUsage.cached_tokens),
            fn.SUM(TokenUsage.completion_tokens),
            fn.SUM(TokenUsage.reasoning_tokens),
        )
        .where(TokenUsage.salon == salon_id)
        .group_by(TokenUsage.agent, TokenUsage.kind)
        .order_by(TokenUsage.agent, TokenUsage.kind)
        .tuples(),
    )
    return [UsageLine(agent_id, UsageKind(kind), *sums) for agent_id, kind, *sums in rows]


def message_count(salon_id: int) -> int:
    """How many messages the salon holds."""
    return Message.select().where(Message.salon == salon_id).count()


def last_reported_stage(salon_id: int) -> int | None:
    """The stage of the last message the listeners reported on; None before any."""
    row = (
        ArcState.select()
        .where((ArcState.salon == salon_id) & (ArcState.stage > 0))
        .order_by(ArcState.message_seq.desc())
        .first()
    )
    return None if row is None else type_cast(int, row.stage)
