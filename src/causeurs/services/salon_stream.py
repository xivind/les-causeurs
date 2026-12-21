"""The Salon stream: each owner's rows merged in time order, a page at a time; never stored apart (decision 4)."""  # noqa: E501  # the plan's exact module docstring

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import datetime

from causeurs.facts.enums import LineGroup, LineSource, SalonState, StreamKind
from causeurs.facts.records import (
    MAX_ROW_ID,
    ChangeFacts,
    LineContext,
    RowBound,
    StreamCursor,
    StreamLine,
    StreamPage,
)
from causeurs.services.stream_lines import ENTRY_KINDS, change_line, entry_line, event_line
from causeurs.store import agents as agent_store
from causeurs.store import evolution as evolution_store
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.texts.prompt import CHAIR_NAME
from causeurs.texts.toasts import salon_label

STREAM_PAGE = 100


@dataclass(frozen=True)
class SalonStates:
    """The salon's states, and what the stream reads from them."""

    started_row_id: int | None
    started_at: datetime | None
    closed_at: datetime | None
    previous: Mapping[int, SalonState | None]


def salon_states(salon_id: int) -> SalonStates:
    """The salon's first Start, its last close, and the state before each state entry."""
    entries = streams.timed_entries_of_kind(salon_id, StreamKind.SALON_STATE)
    previous: dict[int, SalonState | None] = {}
    started_row_id: int | None = None
    started_at: datetime | None = None
    closed_at: datetime | None = None
    prior: SalonState | None = None
    for timed in entries:
        previous[timed.row_id] = prior
        state = SalonState(timed.entry.data["state"])
        if started_row_id is None and state in (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED):
            started_row_id = timed.row_id
            started_at = timed.entry.created_at
        if state is SalonState.CLOSED:
            closed_at = timed.entry.created_at
        prior = state
    return SalonStates(started_row_id, started_at, closed_at, previous)


class _Context:
    """The line context as the batches are read: authors and labels fetched on demand."""

    def __init__(self, salon_id: int, states: SalonStates) -> None:
        self.salon_id = salon_id
        self.names = agent_store.agent_names()
        self.started_row_id = states.started_row_id
        self.previous_states = states.previous
        self.authors: dict[int, str] = {}
        self.salon_labels: dict[int, str] = {}

    def add_authors(self, seqs: Collection[int]) -> None:
        missing = [seq for seq in seqs if seq not in self.authors]
        if not missing:
            return
        for seq, agent_id in salon_store.message_authors(self.salon_id, missing).items():
            self.authors[seq] = CHAIR_NAME if agent_id is None else self.names[agent_id]

    def add_salon_labels(self, changes: Collection[ChangeFacts]) -> None:
        for change in changes:
            other = change.salon_id
            if other is None or other == self.salon_id or other in self.salon_labels:
                continue
            salon = salon_store.find_salon(other)
            if salon is not None:
                self.salon_labels[other] = salon_label(salon)

    def line_context(self) -> LineContext:
        return LineContext(
            names=self.names,
            authors=self.authors,
            started_row_id=self.started_row_id,
            previous_states=self.previous_states,
            salon_id=self.salon_id,
            salon_labels=self.salon_labels,
        )


@dataclass(frozen=True)
class _Row:
    """One stored row in fetch order, and the line it makes, if any."""

    at: datetime
    row_id: int
    line: StreamLine | None


def _events_batch(
    salon_id: int, context: _Context, bound: RowBound | None, limit: int
) -> list[_Row]:
    ctx = context.line_context()
    return [
        _Row(timed.created_at, timed.row_id, event_line(timed, ctx))
        for timed in salon_store.events_beyond(salon_id, bound, limit)
    ]


def _entries_batch(
    salon_id: int, context: _Context, bound: RowBound | None, limit: int
) -> list[_Row]:
    rows = streams.entries_beyond(salon_id, ENTRY_KINDS, bound, limit)
    context.add_authors(
        {
            int(timed.entry.data["message_seq"])
            for timed in rows
            if timed.entry.kind is StreamKind.REPORT and timed.entry.data.get("moved")
        }
    )
    ctx = context.line_context()
    return [_Row(timed.entry.created_at, timed.row_id, entry_line(timed, ctx)) for timed in rows]


@dataclass(frozen=True)
class _Window:
    """The cast's changes to read: whose, from when, until when."""

    agent_ids: tuple[int, ...]
    since: datetime
    until: datetime | None


def _changes_batch(
    salon_id: int,
    window: _Window,
    context: _Context,
    bound: RowBound | None,
    limit: int,
) -> list[_Row]:
    rows = evolution_store.changes_beyond(
        window.agent_ids, window.since, window.until, bound, limit
    )
    context.add_salon_labels(rows)
    ctx = context.line_context()
    return [_Row(change.created_at, change.id, change_line(change, ctx)) for change in rows]


def _bound(source: LineSource, cursor: StreamCursor | None, older: bool) -> RowBound | None:
    """Each source's own bound from the cursor: its row when its own, MAX_ROW_ID before, 0 after."""
    if cursor is None:
        return None
    if source == cursor.source:
        row_id = cursor.row_id
    elif source < cursor.source:
        row_id = MAX_ROW_ID
    else:
        row_id = 0
    return RowBound(cursor.at, row_id, older=older)


def _collect(
    fetch: Callable[[RowBound | None, int], list[_Row]],
    start: RowBound | None,
    groups: Collection[LineGroup],
    older: bool,
) -> list[StreamLine]:
    """Read one source on until it has given a page and one more, or ends."""
    lines: list[StreamLine] = []
    bound = start
    while len(lines) <= STREAM_PAGE:
        batch = fetch(bound, STREAM_PAGE)
        for row in batch:
            if row.line is not None and row.line.group in groups:
                lines.append(row.line)
        if len(batch) < STREAM_PAGE:
            break
        last = batch[-1]
        bound = RowBound(last.at, last.row_id, older=older)
    return lines[: STREAM_PAGE + 1]


def stream_page(
    salon_id: int, groups: Collection[LineGroup], cursor: StreamCursor | None, older: bool
) -> StreamPage:
    """A page of the Salon stream in the order (at, source, row_id), newest first."""
    backward = cursor is None or older
    states = salon_states(salon_id)
    context = _Context(salon_id, states)

    def fetch_events(bound: RowBound | None, limit: int) -> list[_Row]:
        return _events_batch(salon_id, context, bound, limit)

    def fetch_entries(bound: RowBound | None, limit: int) -> list[_Row]:
        return _entries_batch(salon_id, context, bound, limit)

    collected = _collect(fetch_events, _bound(LineSource.EVENT, cursor, backward), groups, backward)
    collected.extend(
        _collect(fetch_entries, _bound(LineSource.ENTRY, cursor, backward), groups, backward)
    )
    if states.started_at is not None:
        window = _Window(
            tuple(member.agent.id for member in salon_store.cast(salon_id)),
            states.started_at,
            states.closed_at,
        )

        def fetch_changes(bound: RowBound | None, limit: int) -> list[_Row]:
            return _changes_batch(salon_id, window, context, bound, limit)

        collected.extend(
            _collect(fetch_changes, _bound(LineSource.CHANGE, cursor, backward), groups, backward)
        )
    collected.sort(key=lambda line: (line.cursor.at, line.cursor.source, line.cursor.row_id))
    more = len(collected) > STREAM_PAGE
    page = collected[-STREAM_PAGE:] if backward else collected[:STREAM_PAGE]
    page.reverse()
    return StreamPage(tuple(page), more)
