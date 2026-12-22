"""The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish."""

import asyncio
import logging
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from causeurs.actions import SPECS, ActionContext, apply_reply
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.context import EngineDeps, EngineOptions, SalonContext
from causeurs.engine.orders import Order, OrderResult, apply_order
from causeurs.engine.reply import RepairBudget, ReplyOutcome, get_reply, get_verdict
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import (
    RUNNING_STATES,
    AgentKind,
    AgentState,
    GuardCategory,
    PauseReason,
    Problem,
    SalonState,
    StreamKind,
    UsageKind,
)
from causeurs.facts.records import AgentFacts, CastMember, SalonFacts, Stretch
from causeurs.modes.preset import ModePreset
from causeurs.prompts.builder import build_listen_request, build_outburst_request, build_request
from causeurs.prompts.conversation import jump_start
from causeurs.prompts.guard import build_guard_request, guard_reservation
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.rules.arc import Heard, RemarkCheck, change, due_remark, measure, opening_over
from causeurs.rules.engagement import (
    Engagement,
    WakeCheck,
    after_hearing,
    awake_state,
    should_doze,
    wakes,
)
from causeurs.rules.floor import FloorView, candidates
from causeurs.rules.interruptions import (
    CutInHistory,
    OutburstHistory,
    interjectors,
    outburst_target,
)
from causeurs.store import salon as salon_store
from causeurs.store.agents import built_in, get_agent
from causeurs.store.streams import entries_of_kind
from causeurs.texts.arc import MIDPOINT_REMARK, REMARKS
from causeurs.texts.guard import GUARD_RULE_NAMES
from causeurs.texts.prompt import INTERJECT_TURN, YOUR_TURN
from causeurs.texts.toasts import (
    AGENT_SPENT,
    BUDGET_PAUSED,
    GUARD_FAILED,
    LISTEN_CALL_FAILED,
    LISTEN_CUT_OFF,
    LISTEN_REPLY_INVALID,
    MESSAGE_WITHHELD,
    OUTBURST_TEXTS,
    SALON_CAP,
    TURN_TEXTS,
    salon_label,
    seqs_text,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Withheld:
    """A message the guard keeps out of the salon: its text, and the rule or the failure."""

    text: str
    category: GuardCategory | None = None
    detail: str | None = None
    budget: bool = False


class SalonEngine:
    """Runs the beat loop of one salon."""

    def __init__(
        self,
        salon_id: int,
        deps: EngineDeps,
        options: EngineOptions | None = None,
    ) -> None:
        self.salon_id = salon_id
        self.context = SalonContext(salon_id, deps, options or EngineOptions())
        self._listeners: dict[int, asyncio.Task[None]] = {}
        self._reserved = 0
        self._repair_budget = RepairBudget(self._may_start, self._release)

    def use_options(self, options: EngineOptions) -> None:
        """Use the new settings from the next beat, keeping this engine's ceiling."""
        self.context.options = replace(options, ceiling=self.context.options.ceiling)

    async def run(self, max_beats: int | None = None) -> None:
        """Run beats, resting between them, until the salon stops running or max_beats is hit."""
        try:
            beats = 0
            while self.context.running():
                if max_beats is not None and beats >= max_beats:
                    break
                await self.run_beat()
                beats += 1
                if self.context.running():
                    await self.context.deps.clock.sleep(self.context.options.rest_seconds)
            if self.context.running():
                await self._wait_for_listeners()
            if self.context.running():
                self._measure()
        finally:
            if self._listeners:
                await asyncio.gather(*list(self._listeners.values()), return_exceptions=True)

    async def run_beat(self) -> list[int]:
        """One beat. Returns the ids of the agents who were given the floor."""
        self._refresh_spent()
        if self._should_stop():
            return []
        await self._wait_for_listeners()
        if self._should_stop():
            return []
        if self._take_stock():
            await self._wait_for_listeners()
            if self._should_stop():
                return []
        salon = self.context.salon()
        events = salon_store.events_from(self.salon_id, salon.stretch.start_seq)
        jump = jump_start(events, self.context.options.prompt)
        if jump is not None and jump != salon.stretch.start_seq:
            salon_store.set_stretch(self.salon_id, self._stretch(salon, jump))
            salon = self.context.salon()
            events = salon_store.events_from(self.salon_id, salon.stretch.start_seq)
        preset = self.context.preset(salon)
        view = FloorView(
            preset,
            candidates(
                salon_store.cast(self.salon_id),
                salon_store.floor_facts(self.salon_id, salon.beat),
                salon.beat,
            ),
            salon.floor_agent_id,
        )
        picked = self.context.deps.director.pick(view)
        cutting_in = interjectors(view, picked, self._cut_ins())
        beat = salon_store.start_beat(self.salon_id)
        before = salon_store.last_seq(self.salon_id)
        for agent_id in picked + cutting_in:
            self.context.busy.add(agent_id)
        speakers = [get_agent(agent_id) for agent_id in picked]
        for agent in speakers:
            self.context.recorder.mark_picked(agent, beat)
        await self._speak_all([self._speak(agent, beat, preset, ()) for agent in speakers])
        landed = [
            message.seq
            for message in salon_store.messages_after(self.salon_id, before)
            if message.author_id in picked
        ]
        interjecting: list[AgentFacts] = []
        for agent_id in cutting_in:
            member = self.context.member(agent_id)
            if member is None or member.snoozed:
                self.context.busy.discard(agent_id)
                continue
            interjecting.append(member.agent)
        if not landed:
            for agent in interjecting:
                self.context.busy.discard(agent.id)
            self._kick()
            return picked
        for agent in interjecting:
            self.context.recorder.mark_picked(agent, beat)
            self.context.recorder.interjected(agent, max(landed), beat)
        await self._speak_all([self._speak(agent, beat, preset, landed) for agent in interjecting])
        return picked + [agent.id for agent in interjecting]

    async def _speak_all(self, turns: Sequence[Awaitable[None]]) -> None:
        """Wait for every speaking call, then raise the first error, if any."""
        outcomes = await asyncio.gather(*turns, return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, BaseException):
                raise outcome

    def _cut_ins(self) -> CutInHistory:
        """The newest message each agent last cut in on, and the salon's newest message."""
        last_seqs: dict[int, int] = {}
        for entry in entries_of_kind(self.salon_id, StreamKind.INTERJECTED):
            if entry.agent_id is not None and "message_seq" in entry.data:
                last_seqs[entry.agent_id] = int(entry.data["message_seq"])
        return CutInHistory(last_seqs, salon_store.last_seq(self.salon_id))

    def _measure(self) -> int | None:
        """Store the state after each measured message that has none; the first new crossing."""
        salon = self.context.salon()
        mode_arc = self.context.preset(salon).arc
        arc = self.context.options.arc
        previous = salon_store.last_state(self.salon_id)
        measured = salon_store.measured_authors(self.salon_id)
        members = self.context.awake_members()
        crossed: int | None = None
        for index, (seq, _) in enumerate(measured):
            if previous is not None and seq <= previous.message_seq:
                continue
            upto = measured[: index + 1]
            window = [m for m, _ in upto[-arc.window :]]
            reports = salon_store.reports(self.salon_id, window)
            own = tuple(report for report in reports if report.message_seq == seq)
            spoken = {author for _, author in upto}
            silent = sum(1 for member in members if member.agent.id not in spoken)
            heard = Heard(seq, own, tuple(reports), opening_over(len(upto), silent, arc))
            state = measure(previous, heard, arc, mode_arc)
            self.context.recorder.add_state(state, change(previous, state))
            if crossed is None and any(
                episode.problem is Problem.OVER_CEILING and episode.held == 1
                for episode in state.episodes
            ):
                crossed = state.message_seq
            previous = state
        return crossed

    def _take_stock(self) -> bool:
        """Measure the new messages, then make the remark that is due; True if one was made."""
        crossed = self._measure()
        state = salon_store.last_state(self.salon_id)
        if state is None:
            return False
        salon = self.context.salon()
        mode_arc = self.context.preset(salon).arc
        remarks = entries_of_kind(self.salon_id, StreamKind.REMARK)
        remarked = frozenset(
            (Problem(entry.data["problem"]), int(entry.data["episode_start"]))
            for entry in remarks
            if entry.data["problem"] is not None
        )
        since = None
        if remarks:
            last = int(remarks[-1].data["message_seq"])
            since = sum(1 for seq, _ in salon_store.measured_authors(self.salon_id) if seq > last)
        spent = salon_store.salon_tokens(self.salon_id)
        midpoint_due = 2 * spent >= salon.token_cap and not any(
            entry.data["problem"] is None for entry in remarks
        )
        remark = due_remark(
            RemarkCheck(state, crossed, remarked, since, midpoint_due),
            self.context.options.arc,
            mode_arc,
        )
        if remark is None:
            return False
        if remark.problem is None:
            text = MIDPOINT_REMARK
        else:
            variants = REMARKS[remark.problem]
            made = sum(1 for entry in remarks if entry.data["problem"] == remark.problem.value)
            text = variants[made % len(variants)]
        self.context.recorder.remark(built_in(AgentKind.RAPPORTEUR), remark, text, salon.beat)
        return True

    async def _speak(
        self, agent: AgentFacts, beat: int, preset: ModePreset, cut_in_on: Sequence[int]
    ) -> None:
        """One speaking turn: the salon as it is now, ended by the turn it is given."""
        request = build_request(
            self.context.prompt_input(agent, self._withheld_note(agent)),
            SPECS,
            self.context.options.prompt,
            turn=INTERJECT_TURN if cut_in_on else YOUR_TURN,
            cut_in_on=cut_in_on,
        )
        ctx = self.context.action_context(agent, beat, preset)
        await self._turn(request, ctx, salon_store.last_seq(self.salon_id))

    def _withheld_note(self, agent: AgentFacts) -> GuardCategory | None:
        """The rule the agent's last message broke, until the agent has spoken since."""
        own = [
            entry
            for entry in entries_of_kind(self.salon_id, StreamKind.WITHHELD)
            if entry.agent_id == agent.id
        ]
        if not own:
            return None
        category = own[-1].data.get("category")
        if category is None:
            return None
        after_seq = int(own[-1].data["after_seq"])
        spoken = salon_store.messages_after(self.salon_id, after_seq)
        if any(message.author_id == agent.id for message in spoken):
            return None
        return GuardCategory(category)

    def _stretch(self, salon: SalonFacts, start_seq: int) -> Stretch:
        """The stretch as the salon is now, with the ids of the cast awake when it began."""
        awake = tuple(member.agent.id for member in self.context.awake_members())
        return Stretch(
            start_seq,
            salon.topic,
            salon.mode,
            salon.state is SalonState.RUNNING,
            salon.goal,
            awake,
        )

    def refresh_stretch(self) -> None:
        """Bring the salon section up to date, keeping the conversation's start."""
        salon = self.context.salon()
        salon_store.set_stretch(self.salon_id, self._stretch(salon, salon.stretch.start_seq))

    async def _turn(self, request: ChatRequest, ctx: ActionContext, read_seq: int) -> None:
        """Make the speaking call and store its reply; the request holds messages to read_seq."""
        agent = ctx.agent
        try:
            self.context.recorder.set_agent_state(agent, AgentState.COMPOSING)
            async with self.context.ceiling.slot(CallPriority.SPEAKING):
                member = self.context.member(agent.id)
                if member is not None and member.snoozed:
                    self.context.recorder.set_agent_state(agent, self.context.awake_state(agent.id))
                    return
                speaking = reservation(request)
                guard = self._guard_part(agent.max_tokens)
                if not self._may_start(speaking + guard):
                    self.context.recorder.set_agent_state(agent, self.context.awake_state(agent.id))
                    return
                started = self.context.deps.clock.now()
                outcome = await get_reply(self.context.deps.client, request, self._repair_budget)
                seconds = (self.context.deps.clock.now() - started).total_seconds()
                self._reserved -= speaking
                self._after_call(agent, UsageKind.SPEAKING, outcome, seconds)
                salon_store.set_turn(self.salon_id, agent.id, read_seq)
                withheld = await self._check(agent, outcome, agent.max_tokens, guard)
            self._land(ctx, outcome, agent.max_tokens, withheld, outburst=False)
        finally:
            self.context.busy.discard(agent.id)
            self._kick()

    def _guard_part(self, limit: int) -> int:
        """Rough tokens a guard call for a message of that limit may spend."""
        return guard_reservation(
            self.context.length_limit(limit),
            self.context.options.guard,
            self.context.options.prompt,
        )

    async def _check(
        self, agent: AgentFacts, outcome: ReplyOutcome, limit: int, reserved: int
    ) -> _Withheld | None:
        """Ask the guard about a message that would otherwise be shown; None when it may show."""
        text = outcome.reply.message if outcome.reply is not None else None
        if text is None or estimate_tokens(text) > self.context.length_limit(limit):
            self._reserved -= reserved
            return None
        categories = self.context.options.guard.categories()
        if not categories:
            self._reserved -= reserved
            return None
        request = build_guard_request(
            text, agent, self.context.options.guard, self.context.options.prompt
        )
        started = self.context.deps.clock.now()
        verdict = await get_verdict(self.context.deps.client, request, self._repair_budget)
        seconds = (self.context.deps.clock.now() - started).total_seconds()
        self._reserved -= reserved
        usage = verdict.usage
        if usage.prompt_tokens or usage.completion_tokens or usage.reasoning_tokens:
            self.context.recorder.record_usage(agent, UsageKind.GUARD, usage, seconds)
        if verdict.failure == "budget":
            self._pause_on_budget(verdict.detail or "")
        if verdict.verdict is not None:
            if verdict.verdict.verdict == "pass":
                return None
            category = verdict.verdict.category
            if category is None or category not in categories:
                return None
            return _Withheld(text, category)
        return _Withheld(text, detail=verdict.detail, budget=verdict.failure == "budget")

    def _withhold(self, agent: AgentFacts, withheld: _Withheld) -> None:
        """Keep a message out of the salon: its stream entry, then a toast and a log line."""
        self.context.recorder.withheld(
            agent, withheld.text, withheld.category, salon_store.last_seq(self.salon_id)
        )
        if withheld.category is None:
            logger.warning("Guard check failed for %s: %s", agent.name, withheld.detail)
            if not withheld.budget:
                self.context.recorder.toast("error", GUARD_FAILED.format(name=agent.name))
            return
        logger.info(
            "Message withheld: %s in %s (guardrail: %s)",
            agent.name,
            salon_label(self.context.salon()),
            withheld.category.value,
        )
        self.context.recorder.toast(
            "warning",
            MESSAGE_WITHHELD.format(name=agent.name, rule=GUARD_RULE_NAMES[withheld.category]),
        )

    def _land(
        self,
        ctx: ActionContext,
        outcome: ReplyOutcome,
        limit: int,
        withheld: _Withheld | None,
        *,
        outburst: bool,
    ) -> None:
        """Store a reply or say why it was lost, then spend the agent or set it awake."""
        agent = ctx.agent
        texts = OUTBURST_TEXTS if outburst else TURN_TEXTS
        text = outcome.reply.message if outcome.reply is not None else None
        limit = self.context.length_limit(limit)
        if text is not None and estimate_tokens(text) > limit:
            tokens = estimate_tokens(text)
            self.context.recorder.message_too_long(agent, text, tokens, limit, outburst=outburst)
            logger.info("Message too long from %s: %d tokens, limit %d", agent.name, tokens, limit)
            self.context.recorder.toast(
                "warning", texts.too_long.format(name=agent.name, tokens=tokens, limit=limit)
            )
        elif withheld is not None:
            self._withhold(agent, withheld)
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
            self._turn_failed(agent, "cut_off", outcome, outburst=outburst)
            self.context.recorder.toast(
                "warning",
                texts.cut_off.format(name=agent.name, tokens=tokens, reasoning=reasoning),
            )
        elif outcome.failure == "call":
            logger.warning("Model call failed for %s: %s", agent.name, outcome.detail)
            self._turn_failed(agent, "call", outcome, outburst=outburst)
            self.context.recorder.toast("error", texts.call_failed.format(name=agent.name))
        elif outcome.failure == "invalid":
            logger.warning(
                "Invalid reply from %s: %s",
                agent.name,
                outcome.detail,
            )
            self._turn_failed(agent, "invalid", outcome, outburst=outburst)
            self.context.recorder.toast("error", texts.reply_invalid.format(name=agent.name))
        if salon_store.agent_tokens(self.salon_id, agent.id) >= agent.token_cap:
            self._make_spent(agent)
        else:
            self.context.recorder.set_agent_state(agent, self.context.awake_state(agent.id))

    def _turn_failed(
        self,
        agent: AgentFacts,
        failure: Literal["call", "invalid", "cut_off"],
        outcome: ReplyOutcome,
        *,
        outburst: bool,
    ) -> None:
        usage = outcome.usage
        self.context.recorder.turn_failed(
            agent,
            failure,
            outburst=outburst,
            tokens=usage.completion_tokens,
            reasoning=usage.reasoning_tokens,
        )

    def _kick(self) -> None:
        """Start a listener for every member who has something new to hear."""
        if not self.context.running():
            return
        for member in salon_store.cast(self.salon_id):
            if member.snoozed or member.agent.id in self.context.busy:
                continue
            current: CastMember | None = member
            if member.state == AgentState.DOZING:
                self._wake_or_skip(member)
                current = self.context.member(member.agent.id)
            if current is None or not self._should_listen(current):
                continue
            self.context.busy.add(current.agent.id)
            self._listeners[current.agent.id] = asyncio.create_task(
                self._listen_loop(current.agent)
            )

    def _wake_or_skip(self, member: CastMember) -> None:
        """Wake a dozing member on a message that reaches it, or mark its messages heard."""
        agent = member.agent
        unseen = [
            message
            for message in salon_store.messages_after(self.salon_id, member.heard_seq)
            if message.author_id != agent.id
        ]
        if not unseen:
            return
        for message in unseen:
            quoted = (
                salon_store.find_message(self.salon_id, message.quote_seq)
                if message.quote_seq is not None
                else None
            )
            check = WakeCheck(
                message.text,
                agent.id in message.mention_ids,
                quoted is not None and quoted.author_id == agent.id,
            )
            if not wakes(check, agent, self.context.options.engagement):
                continue
            engagement = self.context.options.engagement.wake_engagement
            salon_store.set_engagement(self.salon_id, agent.id, engagement, 0)
            salon_store.set_heard(self.salon_id, agent.id, message.seq - 1)
            self.context.recorder.woke(agent, message.seq)
            logger.info(
                "Agent woke: %s in %s (#%d)",
                agent.name,
                salon_label(self.context.salon()),
                message.seq,
            )
            return
        salon_store.set_heard(self.salon_id, agent.id, unseen[-1].seq)

    async def _listen_loop(self, agent: AgentFacts) -> None:
        """Listen to the unheard messages, one call at a time, until there are none left."""
        try:
            while True:
                async with self.context.ceiling.slot(CallPriority.LISTENING):
                    member = self.context.member(agent.id)
                    if member is None or not self._should_listen(member):
                        return
                    seqs = self._unheard(member)
                    if not seqs:
                        return
                    request = self._listen_request(member, seqs)
                    reserved = reservation(request)
                    if not self._may_start(reserved):
                        return
                    started = self.context.deps.clock.now()
                    outcome = await get_reply(
                        self.context.deps.client, request, self._repair_budget
                    )
                    seconds = (self.context.deps.clock.now() - started).total_seconds()
                    self._reserved -= reserved
                target = self._heard(agent, seqs, outcome, seconds)
                if target is not None:
                    await self._burst_out(agent, target)
        finally:
            self.context.busy.discard(agent.id)
            self._listeners.pop(agent.id, None)

    def _heard(
        self, agent: AgentFacts, seqs: Sequence[int], outcome: ReplyOutcome, seconds: float
    ) -> int | None:
        """Record what the listen call cost and said; return the message to burst out at, if any."""
        self._after_call(agent, UsageKind.LISTENING, outcome, seconds)
        if outcome.reply is not None:
            salon = self.context.salon()
            ctx = self.context.action_context(
                agent, salon.beat, self.context.preset(salon), heard=seqs
            )
            apply_reply(ctx, outcome.reply, UsageKind.LISTENING)
            reported = {
                report.message_seq
                for report in salon_store.reports(self.salon_id, seqs)
                if report.agent_id == agent.id
            }
            missing = [seq for seq in seqs if seq not in reported]
            if missing:
                logger.info("No report from %s on %s", agent.name, seqs_text(missing))
                reported_on = sorted(
                    {item.message for item in outcome.reply.reports if item.message not in seqs}
                )
                self.context.recorder.no_report(agent, missing, reported_on)
        elif outcome.failure == "call":
            logger.warning("Listen call failed for %s: %s", agent.name, outcome.detail)
            self.context.recorder.toast(
                "warning",
                LISTEN_CALL_FAILED.format(name=agent.name, seqs=seqs_text(seqs)),
            )
        elif outcome.failure == "invalid":
            logger.warning(
                "Invalid listen reply from %s: %s",
                agent.name,
                outcome.detail,
            )
            self.context.recorder.toast(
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
            self.context.recorder.toast(
                "warning",
                LISTEN_CUT_OFF.format(
                    name=agent.name,
                    seqs=seqs_text(seqs),
                    tokens=tokens,
                    reasoning=reasoning,
                ),
            )
        if outcome.failure != "budget":
            salon_store.set_heard(self.salon_id, agent.id, max(seqs))
        if salon_store.agent_tokens(self.salon_id, agent.id) >= agent.token_cap:
            self._make_spent(agent)
        member = self.context.member(agent.id)
        if outcome.reply is None or member is None or member.state == AgentState.SPENT:
            return None
        self._engage(member, seqs)
        member = self.context.member(agent.id)
        if (
            member is None
            or member.snoozed
            or member.state in (AgentState.SPENT, AgentState.DOZING)
        ):
            return None
        return self._outburst_target(member, seqs)

    def _outburst_target(self, member: CastMember, seqs: Sequence[int]) -> int | None:
        """The message this member bursts out at, given its history and the mode's settings."""
        salon = self.context.salon()
        burst_outs = entries_of_kind(self.salon_id, StreamKind.BURST_OUT)
        own = [entry for entry in burst_outs if entry.agent_id == member.agent.id]
        last_seq = int(own[-1].data["message_seq"]) if own else None
        this_beat = sum(1 for entry in burst_outs if entry.data["beat"] == salon.beat)
        remarks = salon_store.remark_seqs(self.salon_id)
        reports = [
            report
            for report in salon_store.reports(self.salon_id, seqs)
            if report.agent_id == member.agent.id and report.message_seq not in remarks
        ]
        return outburst_target(
            reports,
            member.agent.profile.intensity,
            OutburstHistory(last_seq, this_beat),
            self.context.preset(salon).director,
        )

    async def _burst_out(self, agent: AgentFacts, seq: int) -> None:
        """Burst out of turn at the message that provoked the agent, unless the salon stops."""
        self.context.recorder.burst_out(agent, seq, self.context.salon().beat)
        self.context.recorder.set_agent_state(agent, AgentState.COMPOSING)
        try:
            async with self.context.ceiling.slot(CallPriority.SPEAKING):
                member = self.context.member(agent.id)
                if member is not None and member.snoozed:
                    self.context.recorder.set_agent_state(agent, self.context.awake_state(agent.id))
                    return
                request = self._outburst_request(agent, seq)
                read_seq = salon_store.last_seq(self.salon_id)
                speaking = reservation(request)
                guard = self._guard_part(self.context.options.prompt.outburst_max_tokens)
                if not self._may_start(speaking + guard):
                    self.context.recorder.set_agent_state(agent, self.context.awake_state(agent.id))
                    return
                started = self.context.deps.clock.now()
                outcome = await get_reply(self.context.deps.client, request, self._repair_budget)
                seconds = (self.context.deps.clock.now() - started).total_seconds()
                self._reserved -= speaking
                self._after_call(agent, UsageKind.SPEAKING, outcome, seconds)
                salon_store.set_turn(self.salon_id, agent.id, read_seq)
                withheld = await self._check(
                    agent, outcome, self.context.options.prompt.outburst_max_tokens, guard
                )
            salon = self.context.salon()
            ctx = self.context.action_context(agent, salon.beat, self.context.preset(salon))
            self._land(
                ctx,
                outcome,
                self.context.options.prompt.outburst_max_tokens,
                withheld,
                outburst=True,
            )
        finally:
            self._kick()

    def _outburst_request(self, agent: AgentFacts, seq: int) -> ChatRequest:
        """The outburst prompt: the salon as it is now, ending with the provoking message."""
        return build_outburst_request(
            self.context.prompt_input(agent, self._withheld_note(agent)),
            seq,
            SPECS,
            self.context.options.prompt,
        )

    def _engage(self, member: CastMember, seqs: Sequence[int]) -> None:
        """Move the member's engagement by what it heard, then doze or sharpen its ears."""
        agent = member.agent
        settings = self.context.options.engagement
        remarks = salon_store.remark_seqs(self.salon_id)
        relevances = [
            report.relevance
            for report in salon_store.reports(self.salon_id, seqs)
            if report.agent_id == agent.id and report.message_seq not in remarks
        ]
        state = after_hearing(
            Engagement(member.engagement, member.low_streak), relevances, settings
        )
        salon_store.set_engagement(self.salon_id, agent.id, state.level, state.low_streak)
        awake_others = sum(
            1
            for other in salon_store.cast(self.salon_id)
            if other.agent.id != agent.id
            and not other.snoozed
            and other.state not in (AgentState.SPENT, AgentState.DOZING)
        )
        if (
            should_doze(state, agent.profile.curiosity, awake_others, settings)
            and agent.id != self.context.salon().floor_agent_id
        ):
            self.context.recorder.dozed(agent)
            logger.info("Agent dozing: %s in %s", agent.name, salon_label(self.context.salon()))
        else:
            self.context.recorder.set_agent_state(agent, awake_state(state.level, settings))

    def _listen_request(self, member: CastMember, seqs: Sequence[int]) -> ChatRequest:
        """The listening prompt: the salon as it is now, ending with the messages heard."""
        heard = [
            message
            for message in salon_store.messages_after(self.salon_id, member.heard_seq)
            if message.seq in seqs
        ]
        return build_listen_request(
            self.context.prompt_input(member.agent),
            heard,
            SPECS,
            self.context.options.prompt,
        )

    def _unheard(self, member: CastMember) -> list[int]:
        """The newest unheard message numbers, in order; an agent never hears itself."""
        seqs = [
            message.seq
            for message in salon_store.messages_after(self.salon_id, member.heard_seq)
            if message.author_id != member.agent.id
        ]
        return seqs[-self.context.options.prompt.listen_max_messages :]

    def _should_listen(self, member: CastMember) -> bool:
        """Whether the member has something new to hear; being busy is checked apart."""
        if member.snoozed or member.state in (AgentState.SPENT, AgentState.DOZING):
            return False
        return bool(self._unheard(member))

    async def _wait_for_listeners(self) -> None:
        """Let every listener finish, including ones that new messages start."""
        while self.context.running():
            self._kick()
            if not self._listeners:
                return
            await asyncio.gather(*list(self._listeners.values()))

    def _after_call(
        self, agent: AgentFacts, kind: UsageKind, outcome: ReplyOutcome, seconds: float
    ) -> None:
        """Record what a call cost and said, then pause the salon if the budget is spent."""
        usage = outcome.usage
        if usage.prompt_tokens or usage.completion_tokens or usage.reasoning_tokens:
            self.context.recorder.record_usage(agent, kind, usage, seconds)
        if outcome.reasoning_text:
            self.context.recorder.reasoning(agent, outcome.reasoning_text)
        if outcome.reasoning_dropped:
            self.context.recorder.reasoning_refused(agent)
        if outcome.failure == "budget":
            self._pause_on_budget(outcome.detail or "")

    def _pause_on_budget(self, detail: str) -> None:
        """Pause a salon still running; another call may already have paused it."""
        salon = self.context.salon()
        if salon.state not in RUNNING_STATES:
            return
        label = salon_label(salon)
        self.context.recorder.set_salon_state(SalonState.PAUSED, PauseReason.BUDGET)
        logger.warning("Salon paused: %s (budget error: %s)", label, detail)
        self.context.recorder.toast("error", BUDGET_PAUSED.format(label=label))

    def _should_stop(self) -> bool:
        """Whether a beat or a call must not start: stopped, or the token cap is reached."""
        salon = self.context.salon()
        if salon.state not in RUNNING_STATES:
            return True
        if salon_store.salon_tokens(self.salon_id) >= salon.token_cap:
            self._pause_at_cap(salon)
            return True
        return False

    def _release(self, amount: int) -> None:
        """Give back a reservation once the call it paid for is over."""
        self._reserved -= amount

    def _may_start(self, amount: int) -> bool:
        """Whether a call of that reservation fits under the cap with those in flight."""
        if self._should_stop():
            return False
        salon = self.context.salon()
        spent = salon_store.salon_tokens(self.salon_id)
        if spent + self._reserved + amount > salon.token_cap:
            self._pause_at_cap(salon)
            return False
        self._reserved += amount
        return True

    def _refresh_spent(self) -> None:
        """Spent follows the cap: a raised cap brings an agent back, a lowered one benches it."""
        for member in salon_store.cast(self.salon_id):
            agent = member.agent
            at_cap = salon_store.agent_tokens(self.salon_id, agent.id) >= agent.token_cap
            if at_cap and member.state != AgentState.SPENT:
                self._make_spent(agent)
            elif not at_cap and member.state == AgentState.SPENT:
                self.context.recorder.set_agent_state(agent, self.context.awake_state(agent.id))

    def _make_spent(self, agent: AgentFacts) -> None:
        self.context.recorder.set_agent_state(agent, AgentState.SPENT)
        logger.info("Agent spent: %s in %s", agent.name, salon_label(self.context.salon()))
        self.context.recorder.toast("warning", AGENT_SPENT.format(name=agent.name))

    def _pause_at_cap(self, salon: SalonFacts) -> None:
        label = salon_label(salon)
        self.context.recorder.set_salon_state(SalonState.PAUSED, PauseReason.SALON_CAP)
        logger.info("Salon paused: %s (salon token cap reached)", label)
        self.context.recorder.toast("warning", SALON_CAP.format(label=label))

    def apply(self, order: Order) -> OrderResult:
        """Apply the Chair's order between the engine's awaits; it never races a beat."""
        result = apply_order(self.context.recorder, order, self.context.options.presets)
        self._kick()
        return result
