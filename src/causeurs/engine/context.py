"""What the engine's parts share about one salon: its facts as they are now, and who is busy."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from causeurs.actions import ActionContext
from causeurs.catalog.records import BEAT_REST_SECONDS, CALL_CEILING, REACTION_REST, Tuning
from causeurs.clock import Clock
from causeurs.engine.ceiling import PriorityCeiling
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import RUNNING_STATES, AgentState, GuardCategory, Mode
from causeurs.facts.records import START_ENGAGEMENT, AgentFacts, CastMember, SalonFacts
from causeurs.hub import Hub
from causeurs.llm.client import ModelClient
from causeurs.modes import PRESETS
from causeurs.modes.preset import ModePreset
from causeurs.prompts.builder import PromptInput
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.rules.arc import ArcSettings
from causeurs.rules.engagement import EngagementSettings, awake_state
from causeurs.rules.evolution import EvolutionSettings
from causeurs.rules.floor import Director
from causeurs.store import salon as salon_store
from causeurs.store.salon import get_salon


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
    engagement: EngagementSettings = field(default_factory=EngagementSettings)
    guard: GuardSettings = field(default_factory=GuardSettings)
    arc: ArcSettings = field(default_factory=ArcSettings)
    reaction_rest: int = REACTION_REST
    evolution: EvolutionSettings = field(default_factory=EvolutionSettings)

    @classmethod
    def from_tuning(cls, tuning: Tuning) -> "EngineOptions":
        """The engine's options from the stored settings."""
        return cls(
            ceiling=tuning.run.call_ceiling,
            rest_seconds=tuning.run.beat_rest_seconds,
            presets=tuning.presets,
            prompt=tuning.prompt,
            engagement=tuning.engagement,
            guard=tuning.guard,
            arc=tuning.arc,
            reaction_rest=tuning.run.reaction_rest,
            evolution=tuning.evolution,
        )


class SalonContext:
    """One salon as the engine's parts see it. Its options may be replaced while it runs, so no part
    keeps a copy."""

    def __init__(self, salon_id: int, deps: EngineDeps, options: EngineOptions) -> None:
        self.salon_id = salon_id
        self.deps = deps
        self.options = options
        self.recorder = Recorder(salon_id, deps.hub, deps.clock)
        self.ceiling = PriorityCeiling(options.ceiling)
        self.busy: set[int] = set()

    def salon(self) -> SalonFacts:
        return get_salon(self.salon_id)

    def running(self) -> bool:
        return self.salon().state in RUNNING_STATES

    def member(self, agent_id: int) -> CastMember | None:
        for member in salon_store.cast(self.salon_id):
            if member.agent.id == agent_id:
                return member
        return None

    def awake_members(self) -> list[CastMember]:
        return [member for member in salon_store.cast(self.salon_id) if not member.snoozed]

    def preset(self, salon: SalonFacts) -> ModePreset:
        return self.options.presets[salon.mode]

    def awake_state(self, agent_id: int) -> AgentState:
        """The state an awake agent takes: sharpening its ears at a high engagement."""
        member = self.member(agent_id)
        level = member.engagement if member is not None else START_ENGAGEMENT
        return awake_state(level, self.options.engagement)

    def length_limit(self, limit: int) -> int:
        """The most tokens a message may run to, slack included."""
        return self.options.prompt.length_limit(limit)

    def prompt_input(self, agent: AgentFacts, withheld: GuardCategory | None = None) -> PromptInput:
        """What a prompt for the agent is built from: the salon as it is now. The rest of
        the cast is as the stretch began: later changes are in the conversation."""
        salon = self.salon()
        events = salon_store.events_from(self.salon_id, salon.stretch.start_seq)
        member = self.member(agent.id)
        return PromptInput(
            agent,
            salon,
            others=self._others(salon, agent),
            events=tuple(events),
            hand_raised=member is not None and member.hand_raised_at is not None,
            glasl_ceiling=self.preset(salon).arc.glasl_ceiling,
            trait_step=self.options.evolution.trait_step,
            guardrails=self.options.guard.categories(),
            withheld=withheld,
        )

    def action_context(
        self,
        agent: AgentFacts,
        beat: int,
        preset: ModePreset,
        heard: Sequence[int] = (),
    ) -> ActionContext:
        """What the agent's actions are applied to: the salon and its awake cast as they are now."""
        salon = self.salon()
        members = self.awake_members()
        return ActionContext(
            self.recorder,
            salon,
            preset.mention_raises_hand,
            tuple(member.agent for member in members),
            agent,
            beat,
            self.options.reaction_rest,
            heard=tuple(heard),
        )

    def _others(self, salon: SalonFacts, agent: AgentFacts) -> tuple[AgentFacts, ...]:
        """The rest of the cast as the stretch began: later changes are in the conversation."""
        return tuple(
            member.agent
            for member in salon_store.cast(self.salon_id)
            if member.agent.id in salon.stretch.cast_ids and member.agent.id != agent.id
        )
