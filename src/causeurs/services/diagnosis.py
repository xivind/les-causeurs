"""How a salon went, read from what is stored: for whoever tunes the app, never for the agents."""

from collections import Counter
from collections.abc import Sequence
from datetime import datetime

from causeurs.clock import Clock
from causeurs.facts.enums import (
    ChangeAuthor,
    ChangeKind,
    LineGroup,
    LineKey,
    LineSource,
    Phase,
    Problem,
    SalonState,
    StreamKind,
)
from causeurs.facts.records import (
    AgentDiagnosis,
    ChangeFacts,
    PhaseMark,
    ProblemMark,
    SalonDiagnosis,
    SalonFacts,
    StreamCursor,
    StreamEntryFacts,
    Trouble,
)
from causeurs.services.salon_stream import stream_page
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.store.agents import agent_names
from causeurs.store.evolution import changes_in_salon
from causeurs.texts.diagnosis import NO_SALONS
from causeurs.texts.errors import NO_SUCH_SALON

RUNNING = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)
TROUBLE_KEYS = frozenset(
    {
        LineKey.WITHHELD,
        LineKey.GUARD_FAILED,
        LineKey.TOO_LONG,
        LineKey.OUTBURST_TOO_LONG,
        LineKey.CALL_FAILED,
        LineKey.CUT_OFF,
        LineKey.REPLY_INVALID,
        LineKey.OUTBURST_CALL_FAILED,
        LineKey.OUTBURST_CUT_OFF,
        LineKey.OUTBURST_REPLY_INVALID,
        LineKey.CAP_REACHED,
        LineKey.PAUSED_BECAUSE,
        LineKey.SUMMARY_WITHHELD,
        LineKey.SUMMARY_LOST,
    }
)
KEPT_TEXTS = (StreamKind.WITHHELD, StreamKind.TOO_LONG)


class DiagnosisRefused(Exception):
    """There is no such salon, or none at all."""


class SalonDiagnoser:
    """Reads how a salon went; it stores nothing and calls no model."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def diagnose(self, salon_id: int | None = None) -> SalonDiagnosis:
        """That salon, or the newest one when none is named."""
        salon = _salon(salon_id)
        changes = changes_in_salon(salon.id)
        states = streams.entries_of_kind(salon.id, StreamKind.SALON_STATE)
        started_at, seconds = _time_run(states, self._clock.now())
        return SalonDiagnosis(
            salon=salon,
            started_at=started_at,
            seconds=seconds,
            messages=salon_store.message_count(salon.id),
            usage=salon_store.usage_totals(salon.id),
            usage_lines=tuple(salon_store.usage_lines(salon.id)),
            names=agent_names(),
            agents=_agents(salon.id, changes),
            phases=tuple(
                PhaseMark(int(entry.data["message_seq"]), Phase(entry.data["phase"]))
                for entry in streams.entries_of_kind(salon.id, StreamKind.PHASE)
            ),
            problems=tuple(
                ProblemMark(
                    int(entry.data["message_seq"]),
                    Problem(entry.data["problem"]),
                    bool(entry.data["began"]),
                )
                for entry in streams.entries_of_kind(salon.id, StreamKind.PROBLEM)
            ),
            changes=tuple(change for change in changes if change.kind is ChangeKind.CHANGED),
            troubles=_troubles(salon.id),
        )


def _salon(salon_id: int | None) -> SalonFacts:
    if salon_id is None:
        salons = salon_store.all_salons()
        if not salons:
            raise DiagnosisRefused(NO_SALONS)
        return salons[-1]
    salon = salon_store.find_salon(salon_id)
    if salon is None:
        raise DiagnosisRefused(NO_SUCH_SALON.format(salon_id=salon_id))
    return salon


def _time_run(states: Sequence[StreamEntryFacts], now: datetime) -> tuple[datetime | None, int]:
    """When the salon first started, and the seconds it ran: its pauses are left out."""
    started: datetime | None = None
    since: datetime | None = None
    seconds = 0.0
    for entry in states:
        running = SalonState(entry.data["state"]) in RUNNING
        if running and since is None:
            since = entry.created_at
            started = started or since
        elif not running and since is not None:
            seconds += (entry.created_at - since).total_seconds()
            since = None
    if since is not None:
        seconds += (now - since).total_seconds()
    return started, round(seconds)


def _agents(salon_id: int, changes: Sequence[ChangeFacts]) -> tuple[AgentDiagnosis, ...]:
    """What each guest did, counted; the user's own edits are not the agent's changes."""
    messages = salon_store.messages(salon_id)
    reports = salon_store.reports(salon_id, [message.seq for message in messages])
    sent = Counter(message.author_id for message in messages)
    heard = Counter(report.agent_id for report in reports)
    moved = Counter(report.agent_id for report in reports if report.moved)
    refused = Counter(
        entry.agent_id for entry in streams.entries_of_kind(salon_id, StreamKind.CHANGE_REFUSED)
    )
    unreported: Counter[int | None] = Counter()
    for entry in streams.entries_of_kind(salon_id, StreamKind.NO_REPORT):
        unreported[entry.agent_id] += len(entry.data["message_seqs"])
    own = [change for change in changes if change.author is ChangeAuthor.AGENT]
    changed = Counter(change.agent_id for change in own if change.kind is ChangeKind.CHANGED)
    notes = Counter(change.agent_id for change in own if change.kind is ChangeKind.NOTED)
    tidyings = {
        (change.agent_id, change.created_at) for change in own if change.kind is ChangeKind.TIDIED
    }
    tidied = Counter(agent_id for agent_id, _ in tidyings)
    return tuple(
        AgentDiagnosis(
            agent=member.agent,
            sent=sent[member.agent.id],
            heard=heard[member.agent.id],
            unreported=unreported[member.agent.id],
            moved=moved[member.agent.id],
            changed=changed[member.agent.id],
            refused=refused[member.agent.id],
            notes=notes[member.agent.id],
            tidied=tidied[member.agent.id],
        )
        for member in salon_store.cast(salon_id)
    )


def _troubles(salon_id: int) -> tuple[Trouble, ...]:
    """The Salon stream's lines that tell of something lost or stopped, oldest first, each with
    the text that was kept out of the salon, where there is one."""
    kept = {
        timed.row_id: str(timed.entry.data["text"])
        for kind in KEPT_TEXTS
        for timed in streams.timed_entries_of_kind(salon_id, kind)
    }
    found: list[Trouble] = []
    cursor: StreamCursor | None = None
    more = True
    while more:
        page = stream_page(salon_id, tuple(LineGroup), cursor, older=True)
        for line in page.lines:
            if line.key in TROUBLE_KEYS:
                is_entry = line.cursor.source is LineSource.ENTRY
                written = kept.get(line.cursor.row_id, "") if is_entry else ""
                found.append(Trouble(line.cursor.at, line.text, written))
        more = page.more
        cursor = page.lines[-1].cursor if page.lines else None
    return tuple(reversed(found))
