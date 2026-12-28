"""What the salon's calls may spend: the token caps, the reservations, and what each call cost."""

import logging

from causeurs.engine.context import SalonContext
from causeurs.engine.reply import (
    RepairBudget,
    ReplyOutcome,
    TextOutcome,
    TidiedOutcome,
    UsageNumbers,
    VerdictOutcome,
    get_reply,
    get_text,
    get_tidied,
    get_verdict,
)
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import (
    RUNNING_STATES,
    AgentState,
    PauseReason,
    ReasoningEffort,
    SalonState,
    UsageKind,
)
from causeurs.facts.records import AgentFacts, SalonFacts
from causeurs.prompts.builder import effort_sent
from causeurs.store import salon as salon_store
from causeurs.texts.toasts import AGENT_SPENT, BUDGET_PAUSED, SALON_CAP, salon_label

logger = logging.getLogger(__name__)


class Budget:
    """Keeps one salon and its agents under their token caps, calls in flight included."""

    def __init__(self, context: SalonContext) -> None:
        self._context = context
        self._reserved = 0
        self._told_refused: set[tuple[str, ReasoningEffort, bool]] = set()
        self._repair_budget = RepairBudget(self.may_start, self.release)

    def should_stop(self) -> bool:
        """Whether a beat or a call must not start: stopped, or the token cap is reached."""
        salon = self._context.salon()
        if salon.state not in RUNNING_STATES:
            return True
        if salon_store.salon_tokens(self._context.salon_id) >= salon.token_cap:
            self._pause_at_cap(salon)
            return True
        return False

    def release(self, amount: int) -> None:
        """Give back a reservation once the call it paid for is over."""
        self._reserved -= amount

    def may_start(self, amount: int) -> bool:
        """Whether a call of that reservation fits under the cap with those in flight."""
        if self.should_stop():
            return False
        salon = self._context.salon()
        spent = salon_store.salon_tokens(self._context.salon_id)
        if spent + self._reserved + amount > salon.token_cap:
            self._pause_at_cap(salon)
            return False
        self._reserved += amount
        return True

    async def reply(
        self,
        agent: AgentFacts,
        kind: UsageKind,
        request: ChatRequest,
        reserved: int,
    ) -> ReplyOutcome:
        """Make an agent's call, give its reservation back, and record what it cost and said."""
        started = self._context.deps.clock.now()
        outcome = await get_reply(self._context.deps.client, request, self._repair_budget)
        seconds = (self._context.deps.clock.now() - started).total_seconds()
        self._finish(agent, kind, reserved, outcome, seconds)
        return outcome

    async def text(self, agent: AgentFacts, request: ChatRequest, reserved: int) -> TextOutcome:
        """Make a call for plain text, on the same terms as a reply."""
        started = self._context.deps.clock.now()
        outcome = await get_text(self._context.deps.client, request)
        seconds = (self._context.deps.clock.now() - started).total_seconds()
        self._finish(agent, UsageKind.SPEAKING, reserved, outcome, seconds)
        return outcome

    async def tidied(self, agent: AgentFacts, request: ChatRequest, reserved: int) -> TidiedOutcome:
        """Make an agent's tidying call, on the same terms as a reply."""
        started = self._context.deps.clock.now()
        outcome = await get_tidied(self._context.deps.client, request, self._repair_budget)
        seconds = (self._context.deps.clock.now() - started).total_seconds()
        self._finish(agent, UsageKind.SPEAKING, reserved, outcome, seconds)
        return outcome

    def _finish(
        self,
        agent: AgentFacts,
        kind: UsageKind,
        reserved: int,
        outcome: ReplyOutcome | TextOutcome | TidiedOutcome,
        seconds: float,
    ) -> None:
        """Release the reservation, record what the call cost and said, pause on a budget error.
        A refused effort is told, but not a tidying's: the user did not choose that one."""
        self.release(reserved)
        self._record_usage(agent, kind, outcome.usage, seconds)
        if outcome.reasoning_text:
            self._context.recorder.reasoning(agent, outcome.reasoning_text)
        if outcome.refused_effort is not None and not isinstance(outcome, TidiedOutcome):
            self._tell_refused(agent, effort_sent(outcome.refused_effort))
        if outcome.failure == "budget":
            self._pause_on_error(outcome.detail or "")

    def _tell_refused(self, agent: AgentFacts, effort: ReasoningEffort) -> None:
        """Say once that the model refuses that effort, which is not always the agent's own:
        listening lowers it."""
        listening = effort != agent.reasoning_effort
        refused = (agent.model, effort, listening)
        if refused not in self._told_refused:
            self._told_refused.add(refused)
            self._context.recorder.reasoning_refused(agent, effort, listening=listening)

    async def verdict(
        self, agent: AgentFacts, request: ChatRequest, reserved: int
    ) -> VerdictOutcome:
        """Make a guard call about an agent's message, on the same terms."""
        started = self._context.deps.clock.now()
        outcome = await get_verdict(self._context.deps.client, request, self._repair_budget)
        seconds = (self._context.deps.clock.now() - started).total_seconds()
        self.release(reserved)
        self._record_usage(agent, UsageKind.GUARD, outcome.usage, seconds)
        if outcome.failure == "budget":
            self._pause_on_error(outcome.detail or "")
        return outcome

    def at_cap(self, agent: AgentFacts) -> bool:
        return salon_store.agent_tokens(self._context.salon_id, agent.id) >= agent.token_cap

    def refresh_spent(self) -> None:
        """Spent follows the cap: a raised cap brings an agent back, a lowered one benches it."""
        self.bring_back()
        for member in salon_store.cast(self._context.salon_id):
            if member.state != AgentState.SPENT and self.at_cap(member.agent):
                self.make_spent(member.agent)

    def bring_back(self) -> None:
        """Every spent agent whose cap was raised takes part again."""
        for member in salon_store.cast(self._context.salon_id):
            agent = member.agent
            if member.state == AgentState.SPENT and not self.at_cap(agent):
                self._context.recorder.set_agent_state(agent, self._context.awake_state(agent.id))

    def make_spent(self, agent: AgentFacts) -> None:
        self._context.recorder.set_agent_state(agent, AgentState.SPENT)
        logger.info("Agent spent: %s in %s", agent.name, salon_label(self._context.salon()))
        self._context.recorder.toast("warning", AGENT_SPENT.format(name=agent.name))

    def _record_usage(
        self, agent: AgentFacts, kind: UsageKind, usage: UsageNumbers, seconds: float
    ) -> None:
        if usage.prompt_tokens or usage.completion_tokens or usage.reasoning_tokens:
            self._context.recorder.record_usage(agent, kind, usage, seconds)

    def _pause_at_cap(self, salon: SalonFacts) -> None:
        label = salon_label(salon)
        self._context.recorder.set_salon_state(SalonState.PAUSED, PauseReason.SALON_CAP)
        logger.info("Salon paused: %s (salon token cap reached)", label)
        self._context.recorder.toast("warning", SALON_CAP.format(label=label))

    def _pause_on_error(self, detail: str) -> None:
        """Pause a salon still running; another call may already have paused it."""
        salon = self._context.salon()
        if salon.state not in RUNNING_STATES:
            return
        label = salon_label(salon)
        self._context.recorder.set_salon_state(SalonState.PAUSED, PauseReason.BUDGET)
        logger.warning("Salon paused: %s (budget error: %s)", label, detail)
        self._context.recorder.toast("error", BUDGET_PAUSED.format(label=label))
