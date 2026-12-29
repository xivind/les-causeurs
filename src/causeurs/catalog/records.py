"""The records that hold the settings, and the code's defaults."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from causeurs.facts.enums import Mode, ReasoningEffort
from causeurs.modes import PRESETS
from causeurs.modes.preset import ModePreset
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.rules.arc import ArcSettings
from causeurs.rules.engagement import EngagementSettings
from causeurs.rules.evolution import EvolutionSettings

CALL_CEILING = 3
BEAT_REST_SECONDS = 2.0
MODEL_TIMEOUT_SECONDS = 90.0
REACTION_REST = 4
MODEL_LIST_TIMEOUT_SECONDS = 10.0
AGENT_MAX_TOKENS = 300
AGENT_TEMPERATURE = 0.8
AGENT_TOKEN_CAP = 100_000
SALON_TOKEN_CAP = 500_000
SALON_MAX_AGENTS = 6
SALON_MIN_AGENTS = 2
SALON_CONVERSATION_MAX_TOKENS = 3000
SALON_SUMMARY_MAX_TOKENS = 600


@dataclass(frozen=True)
class RunSettings:
    """How the engine runs: calls at once, rest between beats, the model timeout, and how
    many messages an agent lets pass between its reactions."""

    call_ceiling: int = CALL_CEILING
    beat_rest_seconds: float = BEAT_REST_SECONDS
    model_timeout_seconds: float = MODEL_TIMEOUT_SECONDS
    reaction_rest: int = REACTION_REST


RAPPORTEUR_TEMPERATURE = 0.3


@dataclass(frozen=True)
class AgentTech:
    """The defaults for a new agent, and what a new agent gets."""

    model: str = ""
    max_tokens: int = AGENT_MAX_TOKENS
    temperature: float = AGENT_TEMPERATURE
    reasoning_effort: ReasoningEffort = ReasoningEffort.MODEL_DEFAULT
    token_cap: int = AGENT_TOKEN_CAP
    takes_notes: bool = True
    changes_itself: bool = True


@dataclass(frozen=True)
class SalonSettings:
    """The defaults for a new salon, and what a new salon gets."""

    token_cap: int = SALON_TOKEN_CAP
    max_agents: int = SALON_MAX_AGENTS
    conversation_max_tokens: int = SALON_CONVERSATION_MAX_TOKENS
    summary_max_tokens: int = SALON_SUMMARY_MAX_TOKENS


@dataclass(frozen=True)
class Tuning:
    """Every effective setting: the overrides applied to the code's defaults."""

    run: RunSettings = field(default_factory=RunSettings)
    prompt: PromptSettings = field(default_factory=PromptSettings)
    engagement: EngagementSettings = field(default_factory=EngagementSettings)
    evolution: EvolutionSettings = field(default_factory=EvolutionSettings)
    presets: Mapping[Mode, ModePreset] = field(default_factory=lambda: dict(PRESETS))
    agent: AgentTech = field(default_factory=AgentTech)
    salon: SalonSettings = field(default_factory=SalonSettings)
    guard: GuardSettings = field(default_factory=GuardSettings)
    arc: ArcSettings = field(default_factory=ArcSettings)
