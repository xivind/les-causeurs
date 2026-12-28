"""Tidying: the extra call that shortens an agent's notes when they outgrow their size."""

import logging
from collections.abc import Callable, Sequence

from causeurs.engine.budget import Budget
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.context import SalonContext
from causeurs.engine.reply import TidiedOutcome, too_long
from causeurs.facts.enums import AgentState
from causeurs.facts.records import AgentFacts, FieldChange
from causeurs.prompts.reply import Reply
from causeurs.prompts.tidying import build_tidy_request
from causeurs.prompts.tokens import notes_tokens, reservation
from causeurs.store.agents import get_agent
from causeurs.texts import failures as failure_texts
from causeurs.texts.toasts import TIDY_FAILED

logger = logging.getLogger(__name__)


class Tidying:
    """Makes one salon's tidying calls: one agent's notes, shortened when they have outgrown
    their size."""

    def __init__(
        self, context: SalonContext, budget: Budget, wake_listeners: Callable[[], None]
    ) -> None:
        self._context = context
        self._budget = budget
        self._wake_listeners = wake_listeners

    async def after(self, agent: AgentFacts, *replies: Reply | None) -> None:
        """Tidy the agent's notes when a note in those replies took them past their size."""
        if not self._needs_tidying(agent, replies):
            return
        member = self._context.member(agent.id)
        if member is None or member.snoozed or self._budget.at_cap(get_agent(agent.id)):
            return
        self._wake_listeners()
        async with self._context.ceiling.slot(CallPriority.SPEAKING):
            member = self._context.member(agent.id)
            if member is None or member.snoozed:
                return
            current = get_agent(agent.id)
            evolution = self._context.options.evolution
            request = build_tidy_request(current, evolution, self._context.options.prompt)
            reserved = reservation(request)
            if not self._budget.may_start(reserved):
                return
            if member.state is not AgentState.DOZING:
                self._context.recorder.set_agent_state(current, AgentState.UPDATING_MEMORY)
            outcome = await self._budget.tidied(current, request, reserved)
        why = self._apply(current, outcome)
        if why is not None:
            logger.warning("Notes not tidied for %s: %s", current.name, why)
            if self._context.running():
                self._context.recorder.toast(
                    "warning", TIDY_FAILED.format(name=current.name, why=why)
                )
        self._finish(agent)

    def _needs_tidying(self, agent: AgentFacts, replies: Sequence[Reply | None]) -> bool:
        """Whether a reply holds a note and the agent's notes are now past their size."""
        if not any(
            reply is not None and (reply.memory_note or reply.knowledge_note) for reply in replies
        ):
            return False
        current = get_agent(agent.id)
        if not current.takes_notes:
            return False
        return (
            notes_tokens(current.memory_notes, current.knowledge_notes)
            > self._context.options.evolution.memory_max_tokens
        )

    def _apply(self, agent: AgentFacts, outcome: TidiedOutcome) -> str | None:
        """Store the tidied notes when they are usable, and say why not otherwise. Notes that are
        shorter than before are, even when they still miss the size."""
        if outcome.tidied is None:
            return outcome.why
        memory, knowledge = outcome.tidied.memory, outcome.tidied.knowledge
        tokens = notes_tokens(memory, knowledge)
        if tokens == 0:
            return failure_texts.NOTHING_WRITTEN
        limit = self._context.options.evolution.memory_max_tokens
        if tokens > limit and tokens >= notes_tokens(agent.memory_notes, agent.knowledge_notes):
            return too_long("\n".join(part for part in (memory, knowledge) if part), limit)
        self._context.recorder.tidied(
            agent,
            [
                FieldChange("memory_notes", agent.memory_notes, memory),
                FieldChange("knowledge_notes", agent.knowledge_notes, knowledge),
            ],
        )
        return None

    def _finish(self, agent: AgentFacts) -> None:
        """Spend an agent now at its cap, else put back the state tidying set, if it is still
        that."""
        fresh = get_agent(agent.id)
        if self._budget.at_cap(fresh):
            self._budget.make_spent(fresh)
            return
        member = self._context.member(agent.id)
        if member is not None and member.state is AgentState.UPDATING_MEMORY:
            self._context.recorder.set_agent_state(fresh, self._context.awake_state(agent.id))
