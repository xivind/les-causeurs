"""Listening: each awake member hears every message, and may doze, wake or burst out over it."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence

from causeurs.actions import apply_reply, specs_for
from causeurs.engine.budget import Budget
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.context import SalonContext
from causeurs.engine.reply import ReplyOutcome
from causeurs.engine.tidying import Tidying
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import AgentState, StreamKind, UsageKind
from causeurs.facts.records import AgentFacts, CastMember
from causeurs.prompts.builder import build_listen_request
from causeurs.prompts.reply import Reply
from causeurs.prompts.tokens import reservation
from causeurs.rules.engagement import (
    Engagement,
    WakeCheck,
    after_hearing,
    awake_state,
    should_doze,
    wakes,
)
from causeurs.rules.interruptions import OutburstHistory, outburst_target
from causeurs.store import salon as salon_store
from causeurs.store.streams import entries_of_kind
from causeurs.texts.toasts import (
    LISTEN_CALL_FAILED,
    LISTEN_CUT_OFF,
    LISTEN_REPLY_INVALID,
    salon_label,
    seqs_text,
)

logger = logging.getLogger(__name__)


class Listening:
    """Runs one salon's listeners, one task per member with something new to hear."""

    def __init__(
        self,
        context: SalonContext,
        budget: Budget,
        burst_out: Callable[[AgentFacts, int], Awaitable[Reply | None]],
        tidying: Tidying,
    ) -> None:
        self._context = context
        self._budget = budget
        self._burst_out = burst_out
        self._tidying = tidying
        self.tasks: dict[int, asyncio.Task[None]] = {}

    def start(self) -> None:
        """Start a listener for every member who has something new to hear."""
        if not self._context.running():
            return
        for member in salon_store.cast(self._context.salon_id):
            if member.snoozed or member.agent.id in self._context.busy:
                continue
            current: CastMember | None = member
            if member.state == AgentState.DOZING:
                self._wake_or_skip(member)
                current = self._context.member(member.agent.id)
            if current is None or not self._should_listen(current):
                continue
            self._context.busy.add(current.agent.id)
            self.tasks[current.agent.id] = asyncio.create_task(self._loop(current.agent))

    async def wait(self) -> None:
        """Let every listener finish, including ones that new messages start."""
        while self._context.running():
            self.start()
            if not self.tasks:
                return
            await asyncio.gather(*list(self.tasks.values()))

    async def finish(self) -> None:
        """Let the calls in flight end, whatever becomes of them."""
        if self.tasks:
            await asyncio.gather(*list(self.tasks.values()), return_exceptions=True)

    def _wake_or_skip(self, member: CastMember) -> None:
        """Wake a dozing member on a message that reaches it, or mark its messages heard."""
        agent = member.agent
        unseen = [
            message
            for message in salon_store.messages_after(self._context.salon_id, member.heard_seq)
            if message.author_id != agent.id
        ]
        if not unseen:
            return
        for message in unseen:
            quoted = (
                salon_store.find_message(self._context.salon_id, message.quote_seq)
                if message.quote_seq is not None
                else None
            )
            check = WakeCheck(
                message.text,
                agent.id in message.mention_ids,
                quoted is not None and quoted.author_id == agent.id,
            )
            if not wakes(check, agent, self._context.options.engagement):
                continue
            engagement = self._context.options.engagement.wake_engagement
            salon_store.set_engagement(self._context.salon_id, agent.id, engagement, 0)
            salon_store.set_heard(self._context.salon_id, agent.id, message.seq - 1)
            self._context.recorder.woke(agent, message.seq)
            logger.info(
                "Agent woke: %s in %s (#%d)",
                agent.name,
                salon_label(self._context.salon()),
                message.seq,
            )
            return
        salon_store.set_heard(self._context.salon_id, agent.id, unseen[-1].seq)

    async def _loop(self, agent: AgentFacts) -> None:
        """Listen to the unheard messages, one call at a time, until there are none left."""
        try:
            while True:
                async with self._context.ceiling.slot(CallPriority.LISTENING):
                    member = self._context.member(agent.id)
                    if member is None or not self._should_listen(member):
                        return
                    seqs = self._unheard(member)
                    if not seqs:
                        return
                    request = self._request(member, seqs)
                    reserved = reservation(request)
                    if not self._budget.may_start(reserved):
                        return
                    outcome = await self._budget.reply(
                        agent, UsageKind.LISTENING, request, reserved
                    )
                target = self._heard(agent, seqs, outcome)
                burst: Reply | None = None
                if target is not None:
                    burst = await self._burst_out(agent, target)
                await self._tidying.after(agent, outcome.reply, burst)
        finally:
            self._context.busy.discard(agent.id)
            self.tasks.pop(agent.id, None)

    def _heard(self, agent: AgentFacts, seqs: Sequence[int], outcome: ReplyOutcome) -> int | None:
        """Take in what the listen call said; return the message to burst out at, if any."""
        if outcome.reply is not None:
            salon = self._context.salon()
            ctx = self._context.action_context(
                agent, salon.beat, self._context.preset(salon), heard=seqs
            )
            apply_reply(ctx, outcome.reply, UsageKind.LISTENING)
            reported = {
                report.message_seq
                for report in salon_store.reports(self._context.salon_id, seqs)
                if report.agent_id == agent.id
            }
            missing = [seq for seq in seqs if seq not in reported]
            if missing:
                logger.info("No report from %s on %s", agent.name, seqs_text(missing))
                reported_on = sorted(
                    {item.message for item in outcome.reply.reports if item.message not in seqs}
                )
                self._context.recorder.no_report(agent, missing, reported_on)
        elif outcome.failure == "call":
            logger.warning("Listen call failed for %s: %s", agent.name, outcome.detail)
            self._context.recorder.toast(
                "warning",
                LISTEN_CALL_FAILED.format(name=agent.name, seqs=seqs_text(seqs)),
            )
        elif outcome.failure == "invalid":
            logger.warning(
                "Invalid listen reply from %s: %s",
                agent.name,
                outcome.detail,
            )
            self._context.recorder.toast(
                "warning",
                LISTEN_REPLY_INVALID.format(name=agent.name, seqs=seqs_text(seqs)),
            )
        elif outcome.failure == "cut_off":
            tokens = outcome.usage.completion_tokens
            reasoning = outcome.usage.reasoning_tokens
            logger.warning(
                "Listen reply cut off for %s: %d tokens, %d of them reasoning",
                agent.name,
                tokens,
                reasoning,
            )
            self._context.recorder.toast(
                "warning",
                LISTEN_CUT_OFF.format(
                    name=agent.name,
                    seqs=seqs_text(seqs),
                    tokens=tokens,
                    reasoning=reasoning,
                ),
            )
        if outcome.failure != "budget":
            salon_store.set_heard(self._context.salon_id, agent.id, max(seqs))
        if self._budget.at_cap(agent):
            self._budget.make_spent(agent)
        member = self._context.member(agent.id)
        if outcome.reply is None or member is None or member.state == AgentState.SPENT:
            return None
        self._engage(member, seqs)
        member = self._context.member(agent.id)
        if (
            member is None
            or member.snoozed
            or member.state in (AgentState.SPENT, AgentState.DOZING)
        ):
            return None
        return self._outburst_target(member, seqs)

    def _outburst_target(self, member: CastMember, seqs: Sequence[int]) -> int | None:
        """The message this member bursts out at, given its history and the mode's settings."""
        salon = self._context.salon()
        burst_outs = entries_of_kind(self._context.salon_id, StreamKind.BURST_OUT)
        own = [entry for entry in burst_outs if entry.agent_id == member.agent.id]
        last_seq = int(own[-1].data["message_seq"]) if own else None
        this_beat = sum(1 for entry in burst_outs if entry.data["beat"] == salon.beat)
        remarks = salon_store.remark_seqs(self._context.salon_id)
        reports = [
            report
            for report in salon_store.reports(self._context.salon_id, seqs)
            if report.agent_id == member.agent.id and report.message_seq not in remarks
        ]
        return outburst_target(
            reports,
            member.agent.profile.intensity,
            OutburstHistory(last_seq, this_beat),
            self._context.preset(salon).director,
        )

    def _engage(self, member: CastMember, seqs: Sequence[int]) -> None:
        """Move the member's engagement by what it heard, then doze or sharpen its ears."""
        agent = member.agent
        settings = self._context.options.engagement
        remarks = salon_store.remark_seqs(self._context.salon_id)
        relevances = [
            report.relevance
            for report in salon_store.reports(self._context.salon_id, seqs)
            if report.agent_id == agent.id and report.message_seq not in remarks
        ]
        state = after_hearing(
            Engagement(member.engagement, member.low_streak), relevances, settings
        )
        salon_store.set_engagement(self._context.salon_id, agent.id, state.level, state.low_streak)
        awake_others = sum(
            1
            for other in salon_store.cast(self._context.salon_id)
            if other.agent.id != agent.id
            and not other.snoozed
            and other.state not in (AgentState.SPENT, AgentState.DOZING)
        )
        if (
            should_doze(state, agent.profile.curiosity, awake_others, settings)
            and agent.id != self._context.salon().floor_agent_id
        ):
            self._context.recorder.dozed(agent)
            logger.info("Agent dozing: %s in %s", agent.name, salon_label(self._context.salon()))
        else:
            self._context.recorder.set_agent_state(agent, awake_state(state.level, settings))

    def _request(self, member: CastMember, seqs: Sequence[int]) -> ChatRequest:
        """The listening prompt: the salon as it is now, ending with the messages heard."""
        heard = [
            message
            for message in salon_store.messages_after(self._context.salon_id, member.heard_seq)
            if message.seq in seqs
        ]
        return build_listen_request(
            self._context.prompt_input(member.agent),
            heard,
            specs_for(member.agent),
            self._context.options.prompt,
        )

    def _unheard(self, member: CastMember) -> list[int]:
        """The newest unheard message numbers, in order; an agent never hears itself."""
        seqs = [
            message.seq
            for message in salon_store.messages_after(self._context.salon_id, member.heard_seq)
            if message.author_id != member.agent.id
        ]
        return seqs[-self._context.options.prompt.listen_max_messages :]

    def _should_listen(self, member: CastMember) -> bool:
        """Whether the member has something new to hear; being busy is checked apart."""
        if member.snoozed or member.state in (AgentState.SPENT, AgentState.DOZING):
            return False
        return bool(self._unheard(member))
