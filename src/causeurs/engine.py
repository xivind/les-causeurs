"""The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from causeurs.actions import apply_reply
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import AgentState, Mode, SalonState, UsageKind
from causeurs.hub import Toast
from causeurs.llm.client import ModelClient
from causeurs.modes import PRESETS
from causeurs.modes.preset import ModePreset
from causeurs.prompts.builder import build_request
from causeurs.reply import get_reply
from causeurs.room import Room, salon_label
from causeurs.rules.floor import Director, FloorView, candidates
from causeurs.settings import BEAT_REST_SECONDS, CALL_CEILING, RECENT_MESSAGES
from causeurs.store import salon as salon_store
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import Salon, get_salon

logger = logging.getLogger(__name__)

RUNNING_STATES = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)


@dataclass(frozen=True)
class EngineOptions:
    ceiling: int = CALL_CEILING
    rest_seconds: float = BEAT_REST_SECONDS
    recent_messages: int = RECENT_MESSAGES
    presets: Mapping[Mode, ModePreset] = field(default_factory=lambda: dict(PRESETS))


class SalonEngine:
    """Runs the beat loop of one salon."""

    def __init__(
        self,
        room: Room,
        client: ModelClient,
        director: Director,
        options: EngineOptions | None = None,
    ) -> None:
        self.room = room
        self.client = client
        self.director = director
        self.options = options or EngineOptions()
        self._ceiling = asyncio.Semaphore(self.options.ceiling)

    async def run(self, max_beats: int | None = None) -> None:
        """Run beats, resting between them, until the salon stops running or max_beats is hit."""
        beats = 0
        while self.room.salon.state in RUNNING_STATES:
            if max_beats is not None and beats >= max_beats:
                return
            await self.run_beat()
            beats += 1
            if self.room.salon.state in RUNNING_STATES:
                await self.room.clock.sleep(self.options.rest_seconds)

    async def run_beat(self) -> list[int]:
        """One beat. Returns the ids of the agents who were given the floor."""
        self._refresh_spent()
        salon = self.room.salon
        if self.room.room_tokens() >= salon.token_cap:
            self._pause_at_cap(salon)
            return []
        preset = self.options.presets[Mode(salon.mode)]
        view = FloorView(
            preset,
            candidates(
                salon_store.cast(salon.id),
                salon_store.floor_facts(salon.id),
                salon.beat,
            ),
            salon.floor_agent_id,  # type: ignore[attr-defined]  # Peewee adds the FK id accessor
        )
        picked = self.director.pick(view)
        beat = self.room.start_beat()
        agents = [Agent.get_by_id(agent_id) for agent_id in picked]
        for agent in agents:
            self.room.mark_picked(agent, beat)
        cast = self.room.cast()
        transcript = salon_store.transcript(salon.id, self.options.recent_messages)
        cast_facts = [get_agent(member.id) for member in cast]
        requests = [
            (
                agent,
                build_request(get_agent(agent.id), get_salon(salon.id), cast_facts, transcript),
            )
            for agent in agents
        ]
        await asyncio.gather(
            *(
                self._turn(agent, request, beat, preset.mention_raises_hand)
                for agent, request in requests
            )
        )
        return picked

    async def _turn(
        self, agent: Agent, request: ChatRequest, beat: int, mention_raises_hand: bool
    ) -> None:
        self.room.set_agent_state(agent, AgentState.COMPOSING)
        async with self._ceiling:
            outcome = await get_reply(self.client, request)
        if outcome.prompt_tokens or outcome.completion_tokens:
            self.room.record_usage(
                agent, UsageKind.SPEAKING, outcome.prompt_tokens, outcome.completion_tokens
            )
        if outcome.reply is not None:
            apply_reply(self.room, agent, outcome.reply, beat, mention_raises_hand)
        elif outcome.failure == "call":
            logger.warning("Model call failed for %s: %s", agent.name, outcome.detail)
            self.room.hub.publish(
                Toast("error", f"{agent.name} skipped a turn: the model call failed.")
            )
        elif outcome.failure == "invalid":
            logger.warning(
                "Invalid reply from %s after one repair attempt: %s", agent.name, outcome.detail
            )
            self.room.hub.publish(
                Toast("error", f"{agent.name} skipped a turn: the reply was not valid.")
            )
        if self.room.agent_tokens(agent) >= agent.token_cap:
            self._make_spent(agent)
        else:
            self.room.set_agent_state(agent, AgentState.LISTENING)

    def _refresh_spent(self) -> None:
        """Spent follows the cap: a raised cap brings an agent back, a lowered one benches it."""
        for invitation in self.room.invitations():
            agent = invitation.agent
            at_cap = self.room.agent_tokens(agent) >= agent.token_cap
            if at_cap and invitation.state != AgentState.SPENT.value:
                self._make_spent(agent)
            elif not at_cap and invitation.state == AgentState.SPENT.value:
                self.room.set_agent_state(agent, AgentState.LISTENING)

    def _make_spent(self, agent: Agent) -> None:
        self.room.set_agent_state(agent, AgentState.SPENT)
        logger.info("Agent spent: %s in %s", agent.name, salon_label(self.room.salon))
        self.room.hub.publish(Toast("warning", f"{agent.name} is spent: its token cap is reached."))

    def _pause_at_cap(self, salon: Salon) -> None:
        label = salon_label(salon)
        self.room.set_salon_state(SalonState.PAUSED)
        logger.info("Salon paused: %s (room token cap reached)", label)
        self.room.hub.publish(Toast("warning", f"{label} paused: the room's token cap is reached."))

    def give_floor(self, agent_id: int) -> None:
        """The Chair calls on an agent: it speaks next, alone, in any mode."""
        self.room.set_floor(Agent.get_by_id(agent_id))
