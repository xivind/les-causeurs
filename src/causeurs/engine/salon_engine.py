"""The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish."""

import asyncio
from collections.abc import Awaitable, Sequence
from dataclasses import replace

from causeurs.engine.budget import Budget
from causeurs.engine.context import EngineDeps, EngineOptions, SalonContext
from causeurs.engine.guarding import Guard
from causeurs.engine.listening import Listening
from causeurs.engine.measuring import Measuring
from causeurs.engine.orders import Invite, Order, OrderResult, Wake, apply_order
from causeurs.engine.speaking import Speaking
from causeurs.engine.summarizing import Summarizing
from causeurs.engine.tidying import Tidying
from causeurs.facts.enums import SalonState, StreamKind
from causeurs.facts.records import AgentFacts, SalonFacts, Stretch
from causeurs.prompts.conversation import jump_start
from causeurs.rules.floor import FloorView, candidates
from causeurs.rules.interruptions import CutInHistory, interjectors
from causeurs.store import salon as salon_store
from causeurs.store.agents import get_agent
from causeurs.store.streams import entries_of_kind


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
        self._budget = Budget(self.context)
        guard = Guard(self.context, self._budget)
        self._measuring = Measuring(self.context)
        self._summarizing = Summarizing(self.context, self._budget, guard)
        tidying = Tidying(self.context, self._budget, self._wake_listeners)
        self._speaking = Speaking(self.context, self._budget, guard, self._wake_listeners, tidying)
        self.listening = Listening(self.context, self._budget, self._speaking.burst_out, tidying)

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
                await self.listening.wait()
            if self.context.running():
                self._measuring.measure()
        finally:
            await self.listening.finish()

    async def run_beat(self) -> list[int]:
        """One beat. Returns the ids of the agents who were given the floor."""
        self._budget.refresh_spent()
        if self._budget.should_stop():
            return []
        await self.listening.wait()
        if self._budget.should_stop():
            return []
        if self._measuring.take_stock():
            await self.listening.wait()
            if self._budget.should_stop():
                return []
        if not await self._cut_if_due():
            return []
        salon = self.context.salon()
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
        await self._speak_all([self._speaking.turn(agent, beat, preset, ()) for agent in speakers])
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
            self.listening.start()
            return picked
        for agent in interjecting:
            self.context.recorder.mark_picked(agent, beat)
            self.context.recorder.interjected(agent, max(landed), beat)
        await self._speak_all(
            [self._speaking.turn(agent, beat, preset, landed) for agent in interjecting]
        )
        return picked + [agent.id for agent in interjecting]

    async def _cut_if_due(self) -> bool:
        """Cut a conversation grown too long, its older part summed up first; False when the beat
        must not go on, because the salon stopped meanwhile."""
        salon = self.context.salon()
        events = salon_store.events_from(self.salon_id, salon.stretch.start_seq)
        jump = jump_start(events, salon.conversation_max_tokens, self.context.options.prompt)
        if jump is None or jump == salon.stretch.start_seq:
            return True
        if not await self._summarizing.catch_up(jump):
            return False
        salon = self.context.salon()
        salon_store.set_stretch(self.salon_id, self._stretch(salon, jump))
        self.context.bring_up_to_date()
        await self.listening.wait()
        return not self._budget.should_stop()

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
            salon.stretch.summary,
            salon.stretch.summary_seq,
        )

    def refresh_stretch(self) -> None:
        """Bring the salon section up to date, keeping the conversation's start."""
        salon = self.context.salon()
        salon_store.set_stretch(self.salon_id, self._stretch(salon, salon.stretch.start_seq))

    def caps_changed(self) -> None:
        """An agent whose cap was raised hears the salon again at once; a cap lowered below what
        is used benches the agent at the next beat, so that no turn under way is cut short."""
        self._budget.bring_back()
        self.listening.start()

    def _wake_listeners(self) -> None:
        self.listening.start()

    def apply(self, order: Order) -> OrderResult:
        """Apply the Chair's order between the engine's awaits; it never races a beat."""
        result = apply_order(self.context.recorder, order, self.context.options.presets)
        if result.ok and isinstance(order, (Invite, Wake)):
            self.context.woke(order.agent_id)
        self.listening.start()
        return result
