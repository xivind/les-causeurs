"""Every write the engine makes: stored first, then published; salon events and status apart."""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from causeurs.clock import Clock
from causeurs.engine.reply import UsageNumbers
from causeurs.facts.enums import (
    AgentState,
    ChangeAuthor,
    ChangeRefusal,
    GuardCategory,
    Limit,
    PauseReason,
    Problem,
    ReasoningEffort,
    SalonChange,
    SalonState,
    StreamKind,
    SummaryStep,
    UsageKind,
)
from causeurs.facts.records import (
    AgentFacts,
    Cause,
    FieldChange,
    MessageFacts,
    ReportFacts,
    SalonStateFacts,
    Stamp,
)
from causeurs.hub import Hub, SalonUpdate, StatusUpdate, Toast
from causeurs.prompts.tokens import notes_tokens
from causeurs.rules.arc import ArcChange, Remark
from causeurs.rules.evolution import with_note
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.store.agents import get_agent
from causeurs.store.evolution import add_note, change_agent, tidy_notes
from causeurs.texts.agents import EFFORT_LABELS
from causeurs.texts.toasts import LISTEN_REASONING_REFUSED, NOTE_NOT_KEPT, REASONING_REFUSED

logger = logging.getLogger(__name__)


class Recorder:
    """The writes of one salon: each is stored, then published as a salon or status update."""

    def __init__(self, salon_id: int, hub: Hub, clock: Clock) -> None:
        self.salon_id = salon_id
        self.hub = hub
        self.clock = clock

    def post_message(
        self,
        author: AgentFacts | None,
        text: str,
        quote_seq: int | None,
        mention_ids: Sequence[int],
        beat: int,
    ) -> MessageFacts:
        message, event = salon_store.add_message(
            self.salon_id,
            salon_store.NewMessage(
                author=author,
                text=text,
                quote_seq=quote_seq,
                mention_ids=tuple(mention_ids),
                beat=beat,
                now=self.clock.now(),
            ),
        )
        self.hub.publish(SalonUpdate(self.salon_id, event.seq, event.kind.value, dict(event.data)))
        return message

    def add_reaction(self, message_seq: int, author: AgentFacts | None, emoji: str) -> bool:
        event = salon_store.add_reaction(
            self.salon_id, message_seq, author, emoji, self.clock.now()
        )
        if event is None:
            return False
        self.hub.publish(SalonUpdate(self.salon_id, event.seq, event.kind.value, dict(event.data)))
        return True

    def salon_change(self, change: SalonChange, value: str) -> None:
        event = salon_store.add_salon_change(self.salon_id, change, value, self.clock.now())
        self.hub.publish(SalonUpdate(self.salon_id, event.seq, event.kind.value, dict(event.data)))

    def limit_changed(self, limit: Limit, before: int, after: int) -> None:
        """A limit the Chair changed: an entry of the salon's own, then the screens are told."""
        streams.add_entry(
            self.salon_id,
            None,
            StreamKind.LIMIT,
            {"limit": limit.value, "before": before, "after": after},
            self.clock.now(),
        )
        self.settings_changed()

    def settings_changed(self) -> None:
        """Tell the screens that the salon's topic, goal, mode or limits are new."""
        self.hub.publish(StatusUpdate(self.salon_id, "settings", {}))

    def invite(self, agent: AgentFacts) -> None:
        """The agent joins the cast; it has heard everything already said."""
        salon_store.invite(self.salon_id, agent.id)
        self._cast_changed(agent, SalonChange.INVITED)

    def set_snoozed(self, agent: AgentFacts, snoozed: bool) -> None:
        """Bench the agent in this salon, or bring it back."""
        salon_store.set_snoozed(self.salon_id, agent.id, snoozed)
        change = SalonChange.SNOOZED if snoozed else SalonChange.WOKEN
        self._cast_changed(agent, change)

    def _cast_changed(self, agent: AgentFacts, change: SalonChange) -> None:
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "cast",
                {"agent_id": agent.id, "agent_name": agent.name, "change": change.value},
            )
        )

    def set_hand(self, agent: AgentFacts, raised: bool) -> None:
        now = self.clock.now()
        if not salon_store.set_hand(self.salon_id, agent.id, now if raised else None):
            return
        streams.add_entry(self.salon_id, agent.id, StreamKind.HAND, {"raised": raised}, now)
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "hand",
                {"agent_id": agent.id, "agent_name": agent.name, "raised": raised},
            )
        )

    def set_agent_state(self, agent: AgentFacts, state: AgentState) -> None:
        now = self.clock.now()
        if not salon_store.set_agent_state(self.salon_id, agent.id, state):
            return
        streams.add_entry(self.salon_id, agent.id, StreamKind.STATE, {"state": state.value}, now)
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "agent_state",
                {"agent_id": agent.id, "agent_name": agent.name, "state": state.value},
            )
        )

    def note(self, agent: AgentFacts, field: str, note: str, limit: int) -> None:
        """Store one more note, or say why it was not kept; then tell the screens."""
        current = get_agent(agent.id)
        memory_notes = current.memory_notes
        knowledge_notes = current.knowledge_notes
        if field == "memory_notes":
            memory_notes = with_note(memory_notes, note)
        elif field == "knowledge_notes":
            knowledge_notes = with_note(knowledge_notes, note)
        tokens = notes_tokens(memory_notes, knowledge_notes)
        if tokens > limit:
            logger.warning(
                "Note not kept for %s: %s tokens, over the limit of %s", agent.name, tokens, limit
            )
            self.toast("warning", NOTE_NOT_KEPT.format(name=agent.name, tokens=tokens, limit=limit))
            return
        add_note(agent.id, field, note, Stamp(ChangeAuthor.AGENT, self.clock.now(), self.salon_id))
        self._agent_changed(agent)

    def tidied(self, agent: AgentFacts, changes: Sequence[FieldChange]) -> None:
        """Store the tidied notes, when they still hold what the agent read, then tell the
        screens."""
        stamp = Stamp(ChangeAuthor.AGENT, self.clock.now(), self.salon_id)
        if tidy_notes(agent.id, changes, stamp):
            self._agent_changed(agent)

    def changed_itself(self, agent: AgentFacts, change: FieldChange, cause: Cause) -> None:
        """Store the change the agent made to itself, then tell the screens."""
        change_agent(
            agent.id,
            [change],
            Stamp(ChangeAuthor.AGENT, self.clock.now(), self.salon_id),
            cause,
        )
        self._agent_changed(agent)

    def change_refused(self, agent: AgentFacts, why: ChangeRefusal) -> None:
        """Note in the agent's own stream why its change was refused; nothing is published."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.CHANGE_REFUSED,
            {"why": why.value, "after_seq": salon_store.last_seq(self.salon_id)},
            self.clock.now(),
        )

    def _agent_changed(self, agent: AgentFacts) -> None:
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "agent_changed",
                {"agent_id": agent.id, "agent_name": agent.name},
            )
        )

    def record_usage(
        self, agent: AgentFacts, kind: UsageKind, result: UsageNumbers, seconds: float
    ) -> None:
        salon_store.record_usage(
            self.salon_id,
            salon_store.NewUsage(
                agent_id=agent.id,
                kind=kind,
                prompt_tokens=result.prompt_tokens,
                cached_tokens=result.cached_tokens,
                completion_tokens=result.completion_tokens,
                reasoning_tokens=result.reasoning_tokens,
                now=self.clock.now(),
            ),
        )
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "tokens",
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "kind": kind.value,
                    "prompt_tokens": result.prompt_tokens,
                    "cached_tokens": result.cached_tokens,
                    "completion_tokens": result.completion_tokens,
                    "reasoning_tokens": result.reasoning_tokens,
                    "seconds": seconds,
                    "agent_tokens": salon_store.agent_tokens(self.salon_id, agent.id),
                    "salon_tokens": salon_store.salon_tokens(self.salon_id),
                },
            )
        )

    def add_report(self, agent: AgentFacts, report: ReportFacts) -> None:
        """Store a private report; it goes to the agent's stream and the screen, not the salon."""
        now = self.clock.now()
        if not salon_store.add_report(self.salon_id, report, now):
            return
        data = {
            "message_seq": report.message_seq,
            "relevance": report.relevance,
            "challenged": report.challenged,
            "stance": report.stance.value,
            "thread": report.thread.value,
            "moved": report.moved,
            "tone": report.tone.value,
        }
        streams.add_entry(self.salon_id, agent.id, StreamKind.REPORT, data, now)
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "report",
                {"agent_id": agent.id, "agent_name": agent.name, **data},
            )
        )

    def dozed(self, agent: AgentFacts) -> None:
        """The agent dozes: its state, and a note of its own."""
        self.set_agent_state(agent, AgentState.DOZING)
        streams.add_entry(self.salon_id, agent.id, StreamKind.DOZED, {}, self.clock.now())

    def woke(self, agent: AgentFacts, message_seq: int) -> None:
        """The agent wakes on that message and goes back to listening."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.WOKE,
            {"message_seq": message_seq},
            self.clock.now(),
        )
        self.set_agent_state(agent, AgentState.LISTENING)

    def reasoning_refused(
        self, agent: AgentFacts, effort: ReasoningEffort, *, listening: bool
    ) -> None:
        """The model refused that reasoning effort: note it, and say so once."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.REASONING_REFUSED,
            {"model": agent.model, "effort": effort.value},
            self.clock.now(),
        )
        text = LISTEN_REASONING_REFUSED if listening else REASONING_REFUSED
        self.toast(
            "warning",
            text.format(name=agent.name, model=agent.model, effort=EFFORT_LABELS[effort.value]),
        )

    def add_state(self, state: SalonStateFacts, change: ArcChange) -> None:
        """Store the state after a message, then note its new phase and problems."""
        now = self.clock.now()
        salon_store.add_state(self.salon_id, state, now)
        if change.phase is not None:
            data = {"phase": change.phase.value, "message_seq": state.message_seq}
            streams.add_entry(self.salon_id, None, StreamKind.PHASE, data, now)
            self.hub.publish(StatusUpdate(self.salon_id, "phase", data))
        for problem in change.began:
            self._note_problem(problem, True, state.message_seq, now)
        for problem in change.ended:
            self._note_problem(problem, False, state.message_seq, now)

    def remark(self, rapporteur: AgentFacts, remark: Remark, text: str, beat: int) -> MessageFacts:
        """Post the Rapporteur's remark, then note it in the salon's stream."""
        message = self.post_message(rapporteur, text, None, (), beat)
        streams.add_entry(
            self.salon_id,
            None,
            StreamKind.REMARK,
            {
                "problem": remark.problem.value if remark.problem is not None else None,
                "episode_start": remark.episode_start,
                "message_seq": message.seq,
            },
            self.clock.now(),
        )
        return message

    def _note_problem(self, problem: Problem, began: bool, message_seq: int, now: datetime) -> None:
        """Note that a problem began or ended, for the screen."""
        data = {"problem": problem.value, "began": began, "message_seq": message_seq}
        streams.add_entry(self.salon_id, None, StreamKind.PROBLEM, data, now)
        self.hub.publish(StatusUpdate(self.salon_id, "problem", data))

    def set_salon_state(self, state: SalonState, reason: PauseReason | None = None) -> None:
        """Store the salon's state, and why it paused when that is known."""
        now = self.clock.now()
        salon_store.set_state(self.salon_id, state)
        data = {"state": state.value}
        if reason is not None:
            data["reason"] = reason.value
        streams.add_entry(self.salon_id, None, StreamKind.SALON_STATE, data, now)
        self.hub.publish(StatusUpdate(self.salon_id, "salon_state", data))

    def summary(self, step: SummaryStep, upto_seq: int, running: str | None = None) -> None:
        """Note what became of a summary: an entry of the salon's own, then the screen. A running
        summary given with it is stored in the same step, as reaching that event."""
        streams.add_summary(self.salon_id, step, upto_seq, running, self.clock.now())
        data = {"step": step.value, "upto_seq": upto_seq}
        self.hub.publish(StatusUpdate(self.salon_id, "summary", data))

    def settle(self) -> None:
        """End what was left under way, its call gone: agents composing or tidying, and a
        summary."""
        for member in salon_store.cast(self.salon_id):
            if member.state in (AgentState.COMPOSING, AgentState.UPDATING_MEMORY):
                self.set_agent_state(member.agent, AgentState.LISTENING)
        upto_seq = streams.summary_under_way(self.salon_id)
        if upto_seq is not None:
            self.summary(SummaryStep.FAILED, upto_seq)

    def set_floor(self, agent_id: int | None) -> None:
        now = self.clock.now()
        salon_store.set_floor(self.salon_id, agent_id)
        streams.add_entry(self.salon_id, None, StreamKind.FLOOR, {"agent_id": agent_id}, now)
        self.hub.publish(StatusUpdate(self.salon_id, "floor", {"agent_id": agent_id}))

    def mark_picked(self, agent: AgentFacts, beat: int) -> None:
        """The agent has the floor: note the beat, lower its hand, and use up a floor given."""
        salon_store.set_last_picked(self.salon_id, agent.id, beat)
        self.set_hand(agent, raised=False)
        if salon_store.get_salon(self.salon_id).floor_agent_id == agent.id:
            self.set_floor(None)

    def message_too_long(
        self, agent: AgentFacts, text: str, tokens: int, limit: int, *, outburst: bool
    ) -> None:
        """Keep an overlong message in the agent's own stream; it never reaches the salon."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.TOO_LONG,
            {"text": text, "tokens": tokens, "limit": limit, "outburst": outburst},
            self.clock.now(),
        )

    def turn_failed(
        self,
        agent: AgentFacts,
        failure: Literal["call", "invalid", "cut_off"],
        *,
        outburst: bool,
        tokens: int,
        reasoning: int,
    ) -> None:
        """Note in the agent's own stream a turn or outburst lost to its call."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.FAILED,
            {"failure": failure, "outburst": outburst, "tokens": tokens, "reasoning": reasoning},
            self.clock.now(),
        )

    def withheld(
        self,
        agent: AgentFacts,
        text: str,
        category: GuardCategory | None,
        after_seq: int,
        why: str = "",
    ) -> None:
        """Keep a withheld message in the agent's own stream; the salon never sees it. why says
        what failed when no rule was broken."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.WITHHELD,
            {
                "text": text,
                "category": category.value if category is not None else None,
                "after_seq": after_seq,
                **({"why": why} if why else {}),
            },
            self.clock.now(),
        )

    def no_report(
        self, agent: AgentFacts, message_seqs: Sequence[int], reported_on: Sequence[int]
    ) -> None:
        """Note the heard messages the agent reported nothing on, in its own stream."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.NO_REPORT,
            {"message_seqs": list(message_seqs), "reported_on": list(reported_on)},
            self.clock.now(),
        )
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "no_report",
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "message_seqs": list(message_seqs),
                    "reported_on": list(reported_on),
                },
            )
        )

    def interjected(self, agent: AgentFacts, message_seq: int, beat: int) -> None:
        """The agent cuts in on that message: a note of its own, then the screen."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.INTERJECTED,
            {"beat": beat, "message_seq": message_seq},
            self.clock.now(),
        )
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "interjected",
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "beat": beat,
                    "message_seq": message_seq,
                },
            )
        )

    def burst_out(self, agent: AgentFacts, message_seq: int, beat: int) -> None:
        """The agent is granted an outburst at that message: note it now, so it counts."""
        streams.add_entry(
            self.salon_id,
            agent.id,
            StreamKind.BURST_OUT,
            {"message_seq": message_seq, "beat": beat},
            self.clock.now(),
        )
        self.hub.publish(
            StatusUpdate(
                self.salon_id,
                "burst_out",
                {"agent_id": agent.id, "agent_name": agent.name, "message_seq": message_seq},
            )
        )

    def reasoning(self, agent: AgentFacts, text: str) -> None:
        """The model's reasoning stays in the agent's own stream, never in a salon event."""
        streams.add_entry(
            self.salon_id, agent.id, StreamKind.REASONING, {"text": text}, self.clock.now()
        )

    def toast(
        self, level: Literal["success", "warning", "error"], text: str, title: str = ""
    ) -> None:
        self.hub.publish(Toast(level, text, title))
