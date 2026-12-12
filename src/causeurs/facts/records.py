"""The frozen records passed between layers."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    AuthorKind,
    EventKind,
    Mode,
    ReasoningEffort,
    SalonState,
    StreamKind,
)


@dataclass(frozen=True)
class AgentProfile:
    role: str = ""
    company: str = ""
    politeness: int = 5
    intensity: int = 5
    verbosity: int = 5
    curiosity: int = 5
    contrarianism: int = 5
    knowledge: str = ""
    positions: str = ""


@dataclass(frozen=True)
class AgentFacts:
    id: int
    name: str
    profile: AgentProfile
    model: str
    temperature: float
    max_tokens: int
    reasoning_effort: ReasoningEffort
    token_cap: int
    kind: AgentKind


@dataclass(frozen=True)
class Stretch:
    start_seq: int
    topic: str
    mode: Mode
    chair_present: bool


@dataclass(frozen=True)
class SalonFacts:
    id: int
    topic: str
    mode: Mode
    state: SalonState
    token_cap: int
    beat: int
    floor_agent_id: int | None
    stretch: Stretch


@dataclass(frozen=True)
class CastMember:
    agent: AgentFacts
    snoozed: bool
    state: AgentState
    hand_raised_at: datetime | None
    last_picked_beat: int


@dataclass(frozen=True)
class MessageFacts:
    seq: int
    author_kind: AuthorKind
    author_id: int | None
    author_name: str
    text: str
    quote_seq: int | None
    beat: int


@dataclass(frozen=True)
class SalonEventFacts:
    seq: int
    kind: EventKind
    data: Mapping[str, Any]


@dataclass(frozen=True)
class FloorFacts:
    total_messages: int
    last_seq: Mapping[int, int]
    mentions: tuple[tuple[int, int, int | None], ...]


@dataclass(frozen=True)
class StreamEntryFacts:
    agent_id: int | None
    kind: StreamKind
    data: Mapping[str, Any]
    created_at: datetime
