"""The frozen records passed between layers."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    AuthorKind,
    ChangeAuthor,
    ChangeKind,
    EventKind,
    Hue,
    LineGroup,
    LineKey,
    LineSource,
    Mode,
    PauseReason,
    Phase,
    Problem,
    ReasoningEffort,
    SalonChange,
    SalonState,
    Stance,
    StreamKind,
    Thread,
    Tone,
    UsageKind,
)

START_ENGAGEMENT = 5.0
TRAIT_SCALE = 10
TRAITS = ("politeness", "intensity", "verbosity", "curiosity", "contrarianism")
NOTE_FIELDS = ("memory_notes", "knowledge_notes")
FieldValue = str | int | float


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
    motivation: str = ""
    assumptions: str = ""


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
    hue: Hue = Hue.ROSE
    takes_notes: bool = True
    changes_itself: bool = True
    memory: str = ""
    memory_notes: str = ""
    knowledge_notes: str = ""


@dataclass(frozen=True)
class Blueprint:
    """What the user defines of an agent: every field but its id and its kind."""

    name: str
    hue: Hue
    profile: AgentProfile
    model: str
    temperature: float
    max_tokens: int
    reasoning_effort: ReasoningEffort
    token_cap: int
    takes_notes: bool
    changes_itself: bool


@dataclass(frozen=True)
class FieldChange:
    """One field of a blueprint, before and after a change."""

    field: str
    before: FieldValue | None
    after: FieldValue


@dataclass(frozen=True)
class ChangeFacts:
    """One record of an agent's evolution log."""

    id: int
    agent_id: int
    kind: ChangeKind
    field: str
    before: FieldValue | None
    after: FieldValue | None
    snapshot: Mapping[str, FieldValue]
    author: ChangeAuthor
    salon_id: int | None
    reason: str
    created_at: datetime
    moved_by_seq: int | None = None
    moved_by: str = ""


@dataclass(frozen=True)
class LogPage:
    """A page of an agent's evolution log, newest first; more is True when older records remain."""

    records: tuple[ChangeFacts, ...]
    more: bool


@dataclass(frozen=True)
class Stamp:
    """Who made a change, when, and from which salon."""

    author: ChangeAuthor
    now: datetime
    salon_id: int | None


@dataclass(frozen=True)
class Cause:
    """Why an agent changed itself: its reason, and for a view the message that moved it."""

    reason: str
    moved_by_seq: int | None = None
    moved_by: str = ""


@dataclass(frozen=True)
class SelfChange:
    """A field the agent holds otherwise than the user wrote it, and what moved it last."""

    field: str
    yours: FieldValue
    now: FieldValue
    cause: Cause


@dataclass(frozen=True)
class AgentSummary:
    """A member as the agents list shows it: the agent, and in how many salons it is."""

    agent: AgentFacts
    salons: int


@dataclass(frozen=True)
class Stretch:
    start_seq: int
    topic: str
    mode: Mode
    chair_present: bool
    goal: str = ""
    cast_ids: tuple[int, ...] = ()
    summary: str = ""
    summary_seq: int = 0


@dataclass(frozen=True)
class SalonFacts:
    id: int
    topic: str
    mode: Mode
    state: SalonState
    token_cap: int
    max_agents: int
    conversation_max_tokens: int
    summary_max_tokens: int
    beat: int
    floor_agent_id: int | None
    stretch: Stretch
    goal: str = ""


@dataclass(frozen=True)
class SalonSummary:
    """A salon as the overview shows it: the salon, its cast, its tokens and its times."""

    salon: SalonFacts
    cast: tuple[AgentFacts, ...]
    tokens: int
    last_activity: datetime
    closed_at: datetime | None


@dataclass(frozen=True)
class CastMember:
    agent: AgentFacts
    snoozed: bool
    state: AgentState
    hand_raised_at: datetime | None
    last_picked_beat: int
    engagement: float = START_ENGAGEMENT
    low_streak: int = 0
    heard_seq: int = 0
    turn_seq: int = 0


@dataclass(frozen=True)
class MessageFacts:
    seq: int
    author_kind: AuthorKind
    author_id: int | None
    author_name: str
    text: str
    quote_seq: int | None
    beat: int
    mention_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class SalonEventFacts:
    seq: int
    kind: EventKind
    data: Mapping[str, Any]


@dataclass(frozen=True)
class ReportFacts:
    message_seq: int
    agent_id: int
    relevance: int
    challenged: bool
    stance: Stance
    thread: Thread
    moved: bool
    tone: Tone


@dataclass(frozen=True)
class MentionFacts:
    """A mention of an agent in a message, and how many agents that message names."""

    agent_id: int
    message_seq: int
    author_id: int | None
    named: int


@dataclass(frozen=True)
class FloorFacts:
    total_messages: int
    last_seq: Mapping[int, int]
    mentions: tuple[MentionFacts, ...]
    reports: tuple[ReportFacts, ...] = ()
    remark_seqs: frozenset[int] = frozenset()
    early_agreement: bool = False


@dataclass(frozen=True)
class StreamEntryFacts:
    agent_id: int | None
    kind: StreamKind
    data: Mapping[str, Any]
    created_at: datetime


MAX_ROW_ID = 2**63 - 1


@dataclass(frozen=True)
class RowBound:
    """Rows strictly older, or strictly newer, than (at, row_id), as (created_at, id) compares."""

    at: datetime
    row_id: int
    older: bool


@dataclass(frozen=True)
class TimedEntry:
    row_id: int
    entry: StreamEntryFacts


@dataclass(frozen=True)
class TimedEvent:
    row_id: int
    created_at: datetime
    event: SalonEventFacts


@dataclass(frozen=True)
class StreamCursor:
    """Where a line stands in the Salon stream: its time, then its source, then its row."""

    at: datetime
    source: LineSource
    row_id: int


@dataclass(frozen=True)
class NameSpan:
    """An agent's name in a line: text[start:end]."""

    start: int
    end: int
    agent_id: int


@dataclass(frozen=True)
class StreamLine:
    cursor: StreamCursor
    group: LineGroup
    key: LineKey
    text: str
    names: tuple[NameSpan, ...]


@dataclass(frozen=True)
class StreamPage:
    """Lines of the Salon stream, newest first; more is True when the source has lines beyond them."""  # noqa: E501  # the plan's exact docstring

    lines: tuple[StreamLine, ...]
    more: bool


@dataclass(frozen=True)
class LineContext:
    """What a line needs besides its row: every agent's name, message authors, the salon's states."""  # noqa: E501  # the plan's exact docstring

    names: Mapping[int, str]
    authors: Mapping[int, str]
    started_row_id: int | None
    previous_states: Mapping[int, SalonState | None]
    salon_id: int
    salon_labels: Mapping[int, str]


@dataclass(frozen=True)
class EpisodeFacts:
    """A problem that holds; the message it began at; for how many messages it has held."""

    problem: Problem
    start_seq: int
    held: int


@dataclass(frozen=True)
class SalonStateFacts:
    """The salon's state after one message."""

    message_seq: int
    phase: Phase
    taking_sides: float
    disagreement: float
    heat: float
    stage: int
    moved_since_debate: bool
    answers: float
    forks: float
    repeats: float
    ignores: float
    servile: int
    episodes: tuple[EpisodeFacts, ...]


@dataclass(frozen=True)
class ReactionFacts:
    """One emoji on a message, and who gave it, in order."""

    emoji: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class MessageView:
    """A message as the salon page shows it."""

    message: MessageFacts
    at: datetime
    quote: MessageFacts | None
    reactions: tuple[ReactionFacts, ...]
    emoji_only: bool


@dataclass(frozen=True)
class ChangeView:
    """A change to the salon, as a line in the conversation."""

    seq: int
    change: SalonChange
    value: str
    at: datetime


@dataclass(frozen=True)
class SummaryView:
    """A summary, as a line in the conversation after the last event it covers. For the Chair:
    it is no salon event, and agents have the summary in their prompt."""

    upto_seq: int
    text: str
    at: datetime


@dataclass(frozen=True)
class Seat:
    """An agent in the Side bar: its place in the cast, its tokens in this salon by kind, and its
    mark."""

    member: CastMember
    tokens: Mapping[UsageKind, int]
    mark: ChangeFacts | None


@dataclass(frozen=True)
class SalonView:
    """Everything the salon page shows, as of one moment."""

    summary: SalonSummary
    last_event: int
    conversation: tuple[MessageView | ChangeView | SummaryView, ...]
    seats: tuple[Seat, ...]
    pause_reason: PauseReason | None
    gives_floor: bool
    summarizing: bool


@dataclass(frozen=True)
class UsageTotals:
    """Every model call of a salon, summed: tokens read, of which cached, and written."""

    calls: int
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int


@dataclass(frozen=True)
class UsageLine:
    """One agent's model calls of one kind in a salon, summed."""

    agent_id: int
    kind: UsageKind
    calls: int
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    reasoning_tokens: int


@dataclass(frozen=True)
class SalonFigures:
    """The dashboard's figures, as of one moment; None where no message has been measured yet."""

    phase: Phase | None
    heat: float | None
    disagreement: float | None
    stage: int | None
    ceiling: int
    messages: int
    usage: UsageTotals
    token_cap: int


@dataclass(frozen=True)
class AgentDiagnosis:
    """What one guest did in a salon, counted. unreported is the messages it heard and gave no
    report on; changed and refused are the changes to itself that it made, or asked for in vain."""

    agent: AgentFacts
    sent: int
    heard: int
    unreported: int
    moved: int
    changed: int
    refused: int
    notes: int
    tidied: int


@dataclass(frozen=True)
class PhaseMark:
    """The phase a salon moved to, and the message it moved at."""

    seq: int
    phase: Phase


@dataclass(frozen=True)
class ProblemMark:
    """A problem that began or ended, and the message it did so at."""

    seq: int
    problem: Problem
    began: bool


@dataclass(frozen=True)
class Trouble:
    """Something lost or stopped in a salon, and the text kept out of it, if there was one."""

    at: datetime
    line: str
    written: str


@dataclass(frozen=True)
class SalonDiagnosis:
    """How a salon went, for whoever tunes the app; seconds is the time it ran, pauses left out."""

    salon: SalonFacts
    started_at: datetime | None
    seconds: int
    messages: int
    usage: UsageTotals
    usage_lines: tuple[UsageLine, ...]
    names: Mapping[int, str]
    agents: tuple[AgentDiagnosis, ...]
    phases: tuple[PhaseMark, ...]
    problems: tuple[ProblemMark, ...]
    changes: tuple[ChangeFacts, ...]
    troubles: tuple[Trouble, ...]
