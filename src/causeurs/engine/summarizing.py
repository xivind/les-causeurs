"""Summarizing: the Rapporteur sums up the part of the conversation about to leave."""

import logging
from collections.abc import Sequence

from causeurs.engine.budget import Budget
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.context import SalonContext
from causeurs.engine.guarding import Guard
from causeurs.engine.reply import TextOutcome, too_long
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import AgentKind, SummaryStep
from causeurs.facts.records import AgentFacts, SalonEventFacts, SalonFacts
from causeurs.prompts.summary import build_shorter_request, next_summary
from causeurs.prompts.tokens import reservation
from causeurs.store import salon as salon_store
from causeurs.store.agents import built_in
from causeurs.texts.failures import GUARD_CHECK_FAILED, GUARDRAIL
from causeurs.texts.toasts import (
    GUARDED_TITLE,
    SUMMARY_FAILED,
    SUMMARY_LET_GO,
    SUMMARY_PUBLISHED,
    SUMMARY_WITHHELD,
    salon_label,
)

logger = logging.getLogger(__name__)


class Summarizing:
    """Writes one salon's running summary, a window at a time, as the conversation is cut."""

    def __init__(self, context: SalonContext, budget: Budget, guard: Guard) -> None:
        self._context = context
        self._budget = budget
        self._guard = guard
        self._last_loss_seq: int | None = None

    async def catch_up(self, start_seq: int) -> bool:
        """Sum up everything before that event, a window at a time, oldest first; False when the
        salon stopped before it was done. A lost summary leaves the rest to the next cut."""
        rapporteur = built_in(AgentKind.RAPPORTEUR)
        if not rapporteur.model:
            return True
        written = lost = False
        while not lost and (events := self._left(start_seq)):
            lost = not await self._write(rapporteur, events)
            written = written or not lost
        if written:
            self._context.recorder.toast("success", SUMMARY_PUBLISHED)
        return not lost or self._context.running()

    def _left(self, start_seq: int) -> list[SalonEventFacts]:
        """What is not summed up yet of everything before that event."""
        summary_seq = self._context.salon().stretch.summary_seq
        events = salon_store.events_from(self._context.salon_id, summary_seq + 1)
        return [event for event in events if event.seq < start_seq]

    async def _write(self, rapporteur: AgentFacts, events: Sequence[SalonEventFacts]) -> bool:
        """Write one summary of the oldest of those events; True when it was stored."""
        salon = self._context.salon()
        cast = [member.agent for member in salon_store.cast(self._context.salon_id)]
        part, request = next_summary(rapporteur, salon, cast, events, self._context.options.prompt)
        upto_seq = part[-1].seq
        call_share = reservation(request)
        guard_share = self._guard.part(salon.summary_max_tokens)
        async with self._context.ceiling.slot(CallPriority.SPEAKING):
            if not self._budget.may_start(call_share + guard_share):
                return False
            self._context.recorder.summary(SummaryStep.BEGAN, upto_seq)
            outcome = await self._budget.text(rapporteur, request, call_share)
            limit = self._context.length_limit(salon.summary_max_tokens)
            if too_long(outcome.text or "", limit):
                outcome = await self._shorter(rapporteur, salon, request, outcome)
            text = outcome.text
            why = outcome.why or too_long(text or "", limit)
            if text is None or why:
                self._budget.release(guard_share)
                self._lose(salon, SummaryStep.FAILED, upto_seq, why, counts=outcome.answered)
                return False
            withheld = await self._guard.check_text(rapporteur, text, guard_share)
            if withheld is None:
                self._context.recorder.summary(SummaryStep.WRITTEN, upto_seq, text)
                return True
            failed = withheld.failed
            if failed is None:
                self._lose(salon, SummaryStep.WITHHELD, upto_seq, GUARDRAIL)
            else:
                why = GUARD_CHECK_FAILED.format(why=failed.why)
                self._lose(salon, SummaryStep.FAILED, upto_seq, why, counts=failed.answered)
            return False

    async def _shorter(
        self, rapporteur: AgentFacts, salon: SalonFacts, request: ChatRequest, long: TextOutcome
    ) -> TextOutcome:
        """Send a summary that is too long back once, to be shortened, if that fits the cap."""
        again = build_shorter_request(request, long.text or "", salon)
        share = reservation(again)
        if not self._budget.may_start(share):
            return long
        return await self._budget.text(rapporteur, again, share)

    def _lose(
        self,
        salon: SalonFacts,
        step: SummaryStep,
        upto_seq: int,
        why: str,
        *,
        counts: bool = True,
    ) -> None:
        """Note a summary that was not written, and let the part go if it was lost twice. A call
        that got no answer does not count: it says nothing about the part, which is tried again."""
        logger.warning("Summary lost in %s: %s", salon_label(salon), why)
        running = self._context.running()
        counts = counts and running
        let_go = counts and self._last_loss_seq == salon.stretch.summary_seq
        self._context.recorder.summary(step, upto_seq, salon.stretch.summary if let_go else None)
        if running:
            toast = SUMMARY_WITHHELD if step is SummaryStep.WITHHELD else SUMMARY_FAILED
            text = SUMMARY_LET_GO if let_go else toast
            title = GUARDED_TITLE if step is SummaryStep.WITHHELD else ""
            self._context.recorder.toast("warning", text.format(why=why), title)
        if counts:
            self._last_loss_seq = salon.stretch.summary_seq
