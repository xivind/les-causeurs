"""Summarizing: the Rapporteur sums up the part of the conversation about to leave."""

import logging
from collections.abc import Sequence

from causeurs.engine.budget import Budget
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.context import SalonContext
from causeurs.engine.guarding import Guard
from causeurs.facts.enums import AgentKind, SummaryStep
from causeurs.facts.records import AgentFacts, SalonEventFacts, SalonFacts
from causeurs.prompts.conversation import oldest_within
from causeurs.prompts.summary import build_summary_request
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.store import salon as salon_store
from causeurs.store.agents import built_in
from causeurs.texts.toasts import (
    SUMMARY_BROKE_A_RULE,
    SUMMARY_CALL_FAILED,
    SUMMARY_CUT_OFF,
    SUMMARY_FAILED,
    SUMMARY_GUARD_FAILED,
    SUMMARY_LET_GO,
    SUMMARY_TOO_LONG,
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
        while True:
            salon = self._context.salon()
            events = [
                event
                for event in salon_store.events_from(
                    self._context.salon_id, salon.stretch.summary_seq + 1
                )
                if event.seq < start_seq
            ]
            if not events:
                return True
            window = oldest_within(
                events, salon.conversation_max_tokens, self._context.options.prompt
            )
            written = await self._write(rapporteur, salon, window, window[-1].seq)
            if not written:
                return self._context.running()

    async def _write(
        self,
        rapporteur: AgentFacts,
        salon: SalonFacts,
        window: Sequence[SalonEventFacts],
        upto_seq: int,
    ) -> bool:
        """Write one summary of that window; True when it was stored."""
        cast = [member.agent for member in salon_store.cast(self._context.salon_id)]
        request = build_summary_request(
            rapporteur, salon, cast, window, self._context.options.prompt
        )
        call_share = reservation(request)
        guard_share = self._guard.part(salon.summary_max_tokens)
        async with self._context.ceiling.slot(CallPriority.SPEAKING):
            if not self._budget.may_start(call_share + guard_share):
                return False
            self._context.recorder.summary(SummaryStep.BEGAN, upto_seq)
            outcome = await self._budget.text(rapporteur, request, call_share)
            text = outcome.text
            limit = self._context.length_limit(salon.summary_max_tokens)
            if text is None or estimate_tokens(text) > limit:
                self._budget.release(guard_share)
                if text is not None:
                    why = SUMMARY_TOO_LONG.format(tokens=estimate_tokens(text), limit=limit)
                elif outcome.failure == "cut_off":
                    why = SUMMARY_CUT_OFF.format(
                        tokens=outcome.usage.completion_tokens,
                        reasoning=outcome.usage.reasoning_tokens,
                    )
                else:
                    why = SUMMARY_CALL_FAILED
                self._lose(salon, SummaryStep.FAILED, upto_seq, why, outcome.detail)
                return False
            withheld = await self._guard.check_text(rapporteur, text, guard_share)
            if withheld is not None:
                if withheld.category is None:
                    why, detail = SUMMARY_GUARD_FAILED, withheld.detail
                    self._lose(salon, SummaryStep.FAILED, upto_seq, why, detail)
                else:
                    rule = withheld.category.value
                    self._lose(salon, SummaryStep.WITHHELD, upto_seq, SUMMARY_BROKE_A_RULE, rule)
                return False
            salon_store.set_summary(self._context.salon_id, text, upto_seq)
            self._context.recorder.summary(SummaryStep.WRITTEN, upto_seq)
            return True

    def _lose(
        self,
        salon: SalonFacts,
        step: SummaryStep,
        upto_seq: int,
        why: str,
        detail: str | None,
    ) -> None:
        """Note a summary that was not written, and let the part go if it was lost twice."""
        reason = f"{why} ({detail})" if detail else why
        logger.warning("Summary lost in %s: %s", salon_label(salon), reason)
        running = self._context.running()
        let_go = running and self._last_loss_seq == salon.stretch.summary_seq
        if let_go:
            salon_store.set_summary(self._context.salon_id, salon.stretch.summary, upto_seq)
        self._context.recorder.summary(step, upto_seq)
        if running:
            toast = SUMMARY_WITHHELD if step is SummaryStep.WITHHELD else SUMMARY_FAILED
            text = SUMMARY_LET_GO if let_go else toast
            self._context.recorder.toast("warning", text.format(why=why))
            self._last_loss_seq = salon.stretch.summary_seq
