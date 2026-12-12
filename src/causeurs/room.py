"""One salon's room: reads for the Director and the prompt, and writes that are stored in the
database first and published to the hub second.
"""

import json
from collections.abc import Iterable, Sequence
from typing import Any, cast

from peewee import fn

from causeurs.clock import Clock
from causeurs.director import Candidate, RoomView
from causeurs.facts.enums import AgentState, Mode, SalonState, UsageKind
from causeurs.hub import Hub, RoomUpdate
from causeurs.prompt import Transcript, TranscriptLine
from causeurs.store.agents import Agent
from causeurs.store.salon import (
    Invitation,
    Mention,
    Message,
    Reaction,
    Salon,
    SalonEvent,
    TokenUsage,
)


def salon_label(salon: Salon) -> str:
    """The topic, or a fallback that names the salon by its id."""
    return salon.topic or f"Salon {salon.id}"


class Room:
    """The room of one salon: it reads and writes the models and publishes room events."""

    def __init__(self, salon_id: int, hub: Hub, clock: Clock) -> None:
        self.salon_id = salon_id
        self.hub = hub
        self.clock = clock

    @property
    def salon(self) -> Salon:
        """The salon as stored now (a fresh read each time)."""
        return Salon.get_by_id(self.salon_id)

    def invitation(self, agent: Agent) -> Invitation:
        return Invitation.get((Invitation.salon == self.salon_id) & (Invitation.agent == agent))

    def invitations(self) -> list[Invitation]:
        return list(
            Invitation.select(Invitation, Agent)
            .join(Agent)
            .where(Invitation.salon == self.salon_id)
            .order_by(Agent.id)
        )

    def cast(self) -> list[Agent]:
        return [invitation.agent for invitation in self.invitations() if not invitation.snoozed]

    def find_message(self, seq: int) -> Message | None:
        return Message.get_or_none((Message.salon == self.salon_id) & (Message.seq == seq))

    def agent_tokens(self, agent: Agent) -> int:
        total = (
            TokenUsage.select(fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens))
            .where((TokenUsage.salon == self.salon_id) & (TokenUsage.agent == agent))
            .scalar()
        )
        return cast(int, total) if total is not None else 0

    def room_tokens(self) -> int:
        total = (
            TokenUsage.select(fn.SUM(TokenUsage.prompt_tokens + TokenUsage.completion_tokens))
            .where(TokenUsage.salon == self.salon_id)
            .scalar()
        )
        return cast(int, total) if total is not None else 0

    def transcript(self, limit: int) -> Transcript:
        """The last `limit` messages, oldest first, with their reactions (three queries)."""
        rows = list(
            Message.select(Message, Agent)
            .join(Agent)
            .where(Message.salon == self.salon_id)
            .order_by(Message.seq.desc())
            .limit(limit + 1)
        )
        earlier_omitted = len(rows) > limit
        rows = list(reversed(rows[:limit]))
        ids = [row.id for row in rows]
        id_to_seq = {row.id: row.seq for row in rows}
        reaction_rows = cast(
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

    def view(self) -> RoomView:
        """What the Director sees: the candidates (not snoozed, not spent) and the floor."""
        salon = self.salon
        total = Message.select().where(Message.salon == self.salon_id).count()
        last_rows = cast(
            Iterable[tuple[int, int]],
            Message.select(Message.author, fn.MAX(Message.seq))
            .where(Message.salon == self.salon_id)
            .group_by(Message.author)
            .tuples(),
        )
        last_seq = dict(last_rows)
        mention_rows = cast(
            Iterable[tuple[int, int, int]],
            Mention.select(Mention.agent, Message.seq, Message.author)
            .join(Message, on=(Mention.message == Message.id))
            .where(Message.salon == self.salon_id)
            .tuples(),
        )
        candidates = []
        for invitation in self.invitations():
            if invitation.snoozed or invitation.state == AgentState.SPENT.value:
                continue
            agent = invitation.agent
            last = last_seq.get(agent.id)
            waited = total + 1 if last is None else total - last
            own_last = last or 0
            mentioned = any(
                mentioned_id == agent.id and message_seq > own_last and message_author != agent.id
                for mentioned_id, message_seq, message_author in mention_rows
            )
            candidates.append(
                Candidate(
                    agent_id=agent.id,
                    intensity=agent.intensity,
                    waited=waited,
                    hand_raised_at=invitation.hand_raised_at,
                    mentioned=mentioned,
                    just_spoke=salon.beat > 0 and invitation.last_picked_beat == salon.beat,
                )
            )
        floor = salon.floor_agent
        return RoomView(
            mode=Mode(salon.mode),
            candidates=tuple(candidates),
            floor_agent_id=floor.id if floor is not None else None,
        )

    def _event(self, kind: str, payload: dict[str, Any]) -> None:
        last = (
            SalonEvent.select(fn.MAX(SalonEvent.seq))
            .where(SalonEvent.salon == self.salon_id)
            .scalar()
        )
        seq = (cast(int, last) if last is not None else 0) + 1
        SalonEvent.create(
            salon=self.salon_id,
            seq=seq,
            kind=kind,
            payload=json.dumps(payload, ensure_ascii=False),
            created_at=self.clock.now(),
        )
        self.hub.publish(RoomUpdate(self.salon_id, seq, kind, payload))

    def start_beat(self) -> int:
        beat = self.salon.beat + 1
        Salon.update(beat=beat).where(Salon.id == self.salon_id).execute()
        return beat

    def post_message(
        self,
        author: Agent,
        text: str,
        quote_seq: int | None,
        mentions: Sequence[Agent],
        beat: int,
    ) -> Message:
        last = Message.select(fn.MAX(Message.seq)).where(Message.salon == self.salon_id).scalar()
        seq = (cast(int, last) if last is not None else 0) + 1
        message = Message.create(
            salon=self.salon_id,
            seq=seq,
            author=author,
            text=text,
            quote_seq=quote_seq,
            beat=beat,
            created_at=self.clock.now(),
        )
        for agent in mentions:
            Mention.create(message=message, agent=agent)
        self._event(
            "message",
            {
                "seq": seq,
                "author_id": author.id,
                "author_name": author.name,
                "text": text,
                "quote_seq": quote_seq,
                "mention_ids": [agent.id for agent in mentions],
                "beat": beat,
            },
        )
        return message

    def add_reaction(self, message: Message, author: Agent, emoji: str) -> bool:
        existing = Reaction.get_or_none(
            (Reaction.message == message) & (Reaction.author == author) & (Reaction.emoji == emoji)
        )
        if existing is not None:
            return False
        Reaction.create(message=message, author=author, emoji=emoji, created_at=self.clock.now())
        self._event(
            "reaction",
            {
                "message_seq": message.seq,
                "author_id": author.id,
                "author_name": author.name,
                "emoji": emoji,
            },
        )
        return True

    def set_hand(self, agent: Agent, raised: bool) -> None:
        invitation = self.invitation(agent)
        if raised == (invitation.hand_raised_at is not None):
            return
        Invitation.update(hand_raised_at=self.clock.now() if raised else None).where(
            Invitation.id == invitation.id
        ).execute()
        self._event("hand", {"agent_id": agent.id, "agent_name": agent.name, "raised": raised})

    def set_agent_state(self, agent: Agent, state: AgentState) -> None:
        invitation = self.invitation(agent)
        if invitation.state == state.value:
            return
        Invitation.update(state=state.value).where(Invitation.id == invitation.id).execute()
        self._event("agent_state", {"agent_id": agent.id, "state": state.value})

    def record_usage(
        self, agent: Agent, kind: UsageKind, prompt_tokens: int, completion_tokens: int
    ) -> None:
        TokenUsage.create(
            salon=self.salon_id,
            agent=agent,
            kind=kind.value,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            created_at=self.clock.now(),
        )
        self._event(
            "tokens",
            {
                "agent_id": agent.id,
                "kind": kind.value,
                "agent_tokens": self.agent_tokens(agent),
                "room_tokens": self.room_tokens(),
            },
        )

    def set_salon_state(self, state: SalonState) -> None:
        Salon.update(state=state.value).where(Salon.id == self.salon_id).execute()
        self._event("salon_state", {"state": state.value})

    def set_floor(self, agent: Agent | None) -> None:
        Salon.update(floor_agent=agent).where(Salon.id == self.salon_id).execute()
        self._event("floor", {"agent_id": agent.id if agent is not None else None})

    def mark_picked(self, agent: Agent, beat: int) -> None:
        """The agent has the floor: note the beat, lower its hand, and use up a floor given."""
        Invitation.update(last_picked_beat=beat).where(
            (Invitation.salon == self.salon_id) & (Invitation.agent == agent)
        ).execute()
        self.set_hand(agent, raised=False)
        floor = self.salon.floor_agent
        if floor is not None and floor.id == agent.id:
            self.set_floor(None)
