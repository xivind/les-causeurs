"""Speaking: a turn, an interjection or an outburst, from the prompt to the stored message."""

import logging
from collections.abc import Callable, Sequence
from typing import Literal

from causeurs.actions import ActionContext, apply_reply, specs_for
from causeurs.engine.budget import Budget
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.context import SalonContext
from causeurs.engine.guarding import Guard, Withheld
from causeurs.engine.reply import ReplyOutcome
from causeurs.engine.tidying import Tidying
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import AgentState, UsageKind
from causeurs.facts.records import AgentFacts
from causeurs.modes.preset import ModePreset
from causeurs.prompts.builder import build_outburst_request, build_request
from causeurs.prompts.reply import Reply
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.store import salon as salon_store
from causeurs.texts.prompt import INTERJECT_TURN, YOUR_TURN
from causeurs.texts.toasts import OUTBURST_TEXTS, TURN_TEXTS

logger = logging.getLogger(__name__)


class Speaking:
    """Makes one salon's speaking calls. Whoever may have something new to hear is woken after."""

    def __init__(
        self,
        context: SalonContext,
        budget: Budget,
        guard: Guard,
        wake_listeners: Callable[[], None],
        tidying: Tidying,
    ) -> None:
        self._context = context
        self._budget = budget
        self._guard = guard
        self._wake_listeners = wake_listeners
        self._tidying = tidying

    async def turn(
        self,
        agent: AgentFacts,
        beat: int,
        preset: ModePreset,
        cut_in_on: Sequence[int] = (),
    ) -> None:
        """One speaking turn: the salon as it is now, ended by the turn it is given."""
        request = build_request(
            self._context.prompt_input(agent, self._guard.note(agent)),
            specs_for(agent),
            self._context.options.prompt,
            turn=INTERJECT_TURN if cut_in_on else YOUR_TURN,
            cut_in_on=cut_in_on,
        )
        ctx = self._context.action_context(agent, beat, preset)
        read_seq = salon_store.last_seq(self._context.salon_id)
        try:
            self._context.recorder.set_agent_state(agent, AgentState.COMPOSING)
            async with self._context.ceiling.slot(CallPriority.SPEAKING):
                composed = await self._compose(agent, request, read_seq, agent.max_tokens)
                if composed is None:
                    return
            applied = self._land(ctx, composed, agent.max_tokens, outburst=False)
            await self._tidying.after(agent, applied)
        finally:
            self._context.busy.discard(agent.id)
            self._wake_listeners()

    async def burst_out(self, agent: AgentFacts, seq: int) -> Reply | None:
        """Burst out of turn at the message that provoked the agent, unless the salon stops.
        Returns the reply it applied, or None when it was lost."""
        self._context.recorder.burst_out(agent, seq, self._context.salon().beat)
        self._context.recorder.set_agent_state(agent, AgentState.COMPOSING)
        try:
            async with self._context.ceiling.slot(CallPriority.SPEAKING):
                request = self._outburst_request(agent, seq)
                read_seq = salon_store.last_seq(self._context.salon_id)
                limit = self._context.options.prompt.outburst_max_tokens
                composed = await self._compose(agent, request, read_seq, limit)
                if composed is None:
                    return None
            salon = self._context.salon()
            ctx = self._context.action_context(agent, salon.beat, self._context.preset(salon))
            return self._land(ctx, composed, limit, outburst=True)
        finally:
            self._wake_listeners()

    async def _compose(
        self, agent: AgentFacts, request: ChatRequest, read_seq: int, limit: int
    ) -> tuple[ReplyOutcome, Withheld | None] | None:
        """Make the call and ask the guard about its message; None when the call must not start.
        The request holds messages to read_seq."""
        member = self._context.member(agent.id)
        if member is not None and member.snoozed:
            self._context.recorder.set_agent_state(agent, self._context.awake_state(agent.id))
            return None
        speaking = reservation(request)
        guard = self._guard.part(limit)
        if agent.changes_itself and self._context.options.guard.categories():
            guard += 2 * self._context.options.evolution.view_max_tokens
        if not self._budget.may_start(speaking + guard):
            self._context.recorder.set_agent_state(agent, self._context.awake_state(agent.id))
            return None
        outcome = await self._budget.reply(agent, UsageKind.SPEAKING, request, speaking)
        salon_store.set_turn(self._context.salon_id, agent.id, read_seq)
        withheld = await self._guard.check(agent, outcome, limit, guard)
        return outcome, withheld

    def _land(
        self,
        ctx: ActionContext,
        composed: tuple[ReplyOutcome, Withheld | None],
        limit: int,
        *,
        outburst: bool,
    ) -> Reply | None:
        """Store a reply or say why it was lost, then spend the agent or set it awake. Returns
        the reply it applied, or None when it was lost."""
        outcome, withheld = composed
        agent = ctx.agent
        texts = OUTBURST_TEXTS if outburst else TURN_TEXTS
        text = outcome.reply.message if outcome.reply is not None else None
        limit = self._context.length_limit(limit)
        applied: Reply | None = None
        if text is not None and estimate_tokens(text) > limit:
            tokens = estimate_tokens(text)
            self._context.recorder.message_too_long(agent, text, tokens, limit, outburst=outburst)
            logger.info("Message too long from %s: %d tokens, limit %d", agent.name, tokens, limit)
            self._context.recorder.toast(
                "warning", texts.too_long.format(name=agent.name, tokens=tokens, limit=limit)
            )
        elif withheld is not None:
            self._guard.withhold(agent, withheld)
        elif outcome.reply is not None:
            apply_reply(ctx, outcome.reply)
            applied = outcome.reply
        elif outcome.failure == "cut_off":
            tokens = outcome.usage.completion_tokens
            reasoning = outcome.usage.reasoning_tokens
            logger.warning(
                "Reply cut off for %s: %d tokens, %d of them reasoning",
                agent.name,
                tokens,
                reasoning,
            )
            self._turn_failed(agent, "cut_off", outcome, outburst=outburst)
            self._context.recorder.toast(
                "warning",
                texts.cut_off.format(name=agent.name, tokens=tokens, reasoning=reasoning),
            )
        elif outcome.failure == "call":
            logger.warning("Model call failed for %s: %s", agent.name, outcome.detail)
            self._turn_failed(agent, "call", outcome, outburst=outburst)
            self._context.recorder.toast("error", texts.call_failed.format(name=agent.name))
        elif outcome.failure == "invalid":
            logger.warning(
                "Invalid reply from %s: %s",
                agent.name,
                outcome.detail,
            )
            self._turn_failed(agent, "invalid", outcome, outburst=outburst)
            self._context.recorder.toast("error", texts.reply_invalid.format(name=agent.name))
        if self._budget.at_cap(agent):
            self._budget.make_spent(agent)
        else:
            self._context.recorder.set_agent_state(agent, self._context.awake_state(agent.id))
        return applied

    def _turn_failed(
        self,
        agent: AgentFacts,
        failure: Literal["call", "invalid", "cut_off"],
        outcome: ReplyOutcome,
        *,
        outburst: bool,
    ) -> None:
        usage = outcome.usage
        self._context.recorder.turn_failed(
            agent,
            failure,
            outburst=outburst,
            tokens=usage.completion_tokens,
            reasoning=usage.reasoning_tokens,
        )

    def _outburst_request(self, agent: AgentFacts, seq: int) -> ChatRequest:
        """The outburst prompt: the salon as it is now, ending with the provoking message."""
        prompt = self._context.prompt_input(agent, self._guard.note(agent))
        return build_outburst_request(
            prompt,
            seq,
            specs_for(prompt.agent),
            self._context.options.prompt,
        )
