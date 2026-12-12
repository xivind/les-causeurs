"""The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from causeurs.actions import SPECS, ActionContext, apply_reply
from causeurs.clock import Clock
from causeurs.engine.ceiling import CallPriority, PriorityCeiling
from causeurs.engine.orders import Order, OrderResult, apply_order
from causeurs.engine.recorder import Recorder
from causeurs.engine.reply import ReplyOutcome, get_reply
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import AgentState, Mode, SalonState, UsageKind
from causeurs.facts.records import AgentFacts, SalonFacts, Stretch
from causeurs.hub import Hub
from causeurs.llm.client import ModelClient
from causeurs.modes import PRESETS
from causeurs.modes.preset import ModePreset
from causeurs.prompts.builder import PromptInput, build_request
from causeurs.prompts.conversation import jump_start
from causeurs.prompts.settings import PromptSettings
from causeurs.prompts.tokens import estimate_tokens
from causeurs.rules.floor import Director, FloorView, candidates
from causeurs.settings import BEAT_REST_SECONDS, CALL_CEILING
from causeurs.store import salon as salon_store
from causeurs.store.agents import get_agent
from causeurs.store.salon import get_salon
from causeurs.texts.toasts import (
    AGENT_SPENT,
    BUDGET_PAUSED,
    CALL_FAILED,
    CUT_OFF,
    MESSAGE_TOO_LONG,
    REPLY_INVALID,
    SALON_CAP,
    salon_label,
)

logger = logging.getLogger(__name__)

RUNNING_STATES = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)


@dataclass(frozen=True)
class EngineDeps:
    """What the engine is given once: where to publish, the time, the model and the director."""

    hub: Hub
    clock: Clock
    client: ModelClient
    director: Director


@dataclass(frozen=True)
class EngineOptions:
    ceiling: int = CALL_CEILING
    rest_seconds: float = BEAT_REST_SECONDS
    presets: Mapping[Mode, ModePreset] = field(default_factory=lambda: dict(PRESETS))
    prompt: PromptSettings = field(default_factory=PromptSettings)


class SalonEngine:
    """Runs the beat loop of one salon."""

    def __init__(
        self,
        salon_id: int,
        deps: EngineDeps,
        options: EngineOptions | None = None,
    ) -> None:
        self.salon_id = salon_id
        self.deps = deps
        self.options = options or EngineOptions()
        self.recorder = Recorder(salon_id, deps.hub, deps.clock)
        self._ceiling = PriorityCeiling(self.options.ceiling)

    async def run(self, max_beats: int | None = None) -> None:
        """Run beats, resting between them, until the salon stops running or max_beats is hit."""
        beats = 0
        while get_salon(self.salon_id).state in RUNNING_STATES:
            if max_beats is not None and beats >= max_beats:
                return
            await self.run_beat()
            beats += 1
            if get_salon(self.salon_id).state in RUNNING_STATES:
                await self.deps.clock.sleep(self.options.rest_seconds)

    async def run_beat(self) -> list[int]:
        """One beat. Returns the ids of the agents who were given the floor."""
        self._refresh_spent()
        if self._should_stop():
            return []
        salon = get_salon(self.salon_id)
        events = salon_store.events_from(self.salon_id, salon.stretch.start_seq)
        jump = jump_start(events, self.options.prompt)
        if jump is not None and jump != salon.stretch.start_seq:
            salon_store.set_stretch(
                self.salon_id,
                Stretch(
                    jump,
                    salon.topic,
                    salon.mode,
                    salon.state is SalonState.RUNNING,
                    salon.goal,
                ),
            )
            salon = get_salon(self.salon_id)
            events = salon_store.events_from(self.salon_id, salon.stretch.start_seq)
        preset = self.options.presets[salon.mode]
        view = FloorView(
            preset,
            candidates(
                salon_store.cast(self.salon_id),
                salon_store.floor_facts(self.salon_id),
                salon.beat,
            ),
            salon.floor_agent_id,
        )
        picked = self.deps.director.pick(view)
        beat = salon_store.start_beat(self.salon_id)
        agents = [get_agent(agent_id) for agent_id in picked]
        for agent in agents:
            self.recorder.mark_picked(agent, beat)
        members = [member for member in salon_store.cast(self.salon_id) if not member.snoozed]
        cast = tuple(member.agent for member in members)
        hands = {member.agent.id: member.hand_raised_at is not None for member in members}
        salon = get_salon(self.salon_id)
        turns = [
            (
                build_request(
                    PromptInput(
                        agent,
                        salon,
                        others=tuple(other for other in cast if other.id != agent.id),
                        events=tuple(events),
                        hand_raised=hands[agent.id],
                    ),
                    SPECS,
                    self.options.prompt,
                ),
                ActionContext(self.recorder, salon, preset.mention_raises_hand, cast, agent, beat),
            )
            for agent in agents
        ]
        await asyncio.gather(*(self._turn(request, ctx) for request, ctx in turns))
        return picked

    def refresh_stretch(self) -> None:
        """Bring the salon section up to date, keeping the conversation's start."""
        salon = get_salon(self.salon_id)
        salon_store.set_stretch(
            self.salon_id,
            Stretch(
                salon.stretch.start_seq,
                salon.topic,
                salon.mode,
                salon.state is SalonState.RUNNING,
                salon.goal,
            ),
        )

    async def _turn(self, request: ChatRequest, ctx: ActionContext) -> None:
        agent = ctx.agent
        self.recorder.set_agent_state(agent, AgentState.COMPOSING)
        async with self._ceiling.slot(CallPriority.SPEAKING):
            if self._should_stop():
                self.recorder.set_agent_state(agent, AgentState.LISTENING)
                return
            outcome = await get_reply(self.deps.client, request)
        self._after_call(agent, UsageKind.SPEAKING, outcome)
        text = outcome.reply.message if outcome.reply is not None else None
        if text is not None and estimate_tokens(text) > agent.max_tokens:
            tokens = estimate_tokens(text)
            self.recorder.message_too_long(agent, text, tokens)
            logger.info(
                "Message too long from %s: %d tokens, limit %d",
                agent.name,
                tokens,
                agent.max_tokens,
            )
            self.recorder.toast(
                "warning",
                MESSAGE_TOO_LONG.format(name=agent.name, tokens=tokens, limit=agent.max_tokens),
            )
        elif outcome.reply is not None:
            apply_reply(ctx, outcome.reply)
        elif outcome.failure == "cut_off":
            tokens = outcome.usage.completion_tokens
            reasoning = outcome.usage.reasoning_tokens
            logger.warning(
                "Reply cut off for %s: %d tokens, %d of them reasoning",
                agent.name,
                tokens,
                reasoning,
            )
            self.recorder.toast(
                "warning",
                CUT_OFF.format(name=agent.name, tokens=tokens, reasoning=reasoning),
            )
        elif outcome.failure == "call":
            logger.warning("Model call failed for %s: %s", agent.name, outcome.detail)
            self.recorder.toast("error", CALL_FAILED.format(name=agent.name))
        elif outcome.failure == "invalid":
            logger.warning(
                "Invalid reply from %s after one repair attempt: %s", agent.name, outcome.detail
            )
            self.recorder.toast("error", REPLY_INVALID.format(name=agent.name))
        if salon_store.agent_tokens(self.salon_id, agent.id) >= agent.token_cap:
            self._make_spent(agent)
        else:
            self.recorder.set_agent_state(agent, AgentState.LISTENING)

    def _after_call(self, agent: AgentFacts, kind: UsageKind, outcome: ReplyOutcome) -> None:
        """Record what a call cost and said, then pause the salon if the budget is spent."""
        usage = outcome.usage
        if usage.prompt_tokens or usage.completion_tokens or usage.reasoning_tokens:
            self.recorder.record_usage(agent, kind, usage)
        if outcome.reasoning_text:
            self.recorder.reasoning(agent, outcome.reasoning_text)
        if outcome.reasoning_dropped:
            self.recorder.reasoning_refused(agent)
        if outcome.failure == "budget":
            self._pause_on_budget(outcome.detail or "")

    def _pause_on_budget(self, detail: str) -> None:
        """Pause a salon still running; another call may already have paused it."""
        salon = get_salon(self.salon_id)
        if salon.state not in RUNNING_STATES:
            return
        label = salon_label(salon)
        self.recorder.set_salon_state(SalonState.PAUSED)
        logger.warning("Salon paused: %s (budget error: %s)", label, detail)
        self.recorder.toast("error", BUDGET_PAUSED.format(label=label))

    def _should_stop(self) -> bool:
        """Whether a beat or a call must not start: stopped, or the token cap is reached."""
        salon = get_salon(self.salon_id)
        if salon.state not in RUNNING_STATES:
            return True
        if salon_store.salon_tokens(self.salon_id) >= salon.token_cap:
            self._pause_at_cap(salon)
            return True
        return False

    def _refresh_spent(self) -> None:
        """Spent follows the cap: a raised cap brings an agent back, a lowered one benches it."""
        for member in salon_store.cast(self.salon_id):
            agent = member.agent
            at_cap = salon_store.agent_tokens(self.salon_id, agent.id) >= agent.token_cap
            if at_cap and member.state != AgentState.SPENT:
                self._make_spent(agent)
            elif not at_cap and member.state == AgentState.SPENT:
                self.recorder.set_agent_state(agent, AgentState.LISTENING)

    def _make_spent(self, agent: AgentFacts) -> None:
        self.recorder.set_agent_state(agent, AgentState.SPENT)
        logger.info("Agent spent: %s in %s", agent.name, salon_label(get_salon(self.salon_id)))
        self.recorder.toast("warning", AGENT_SPENT.format(name=agent.name))

    def _pause_at_cap(self, salon: SalonFacts) -> None:
        label = salon_label(salon)
        self.recorder.set_salon_state(SalonState.PAUSED)
        logger.info("Salon paused: %s (salon token cap reached)", label)
        self.recorder.toast("warning", SALON_CAP.format(label=label))

    def apply(self, order: Order) -> OrderResult:
        """Apply the Chair's order between the engine's awaits; it never races a beat."""
        return apply_order(self.recorder, order, self.options.presets)
