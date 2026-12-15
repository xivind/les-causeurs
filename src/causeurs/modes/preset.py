"""A mode is a preset: how the floor is shared, and what the Director weighs."""

from dataclasses import dataclass, field
from typing import Literal

from causeurs.facts.enums import Mode

FloorRule = Literal["score", "queue", "chair"]


@dataclass(frozen=True)
class DirectorSettings:
    """The numbers that shape the group's dynamics. Phase 2 stores them in global settings.

    The defaults were checked by simulation (./causeurs.sh simulate). They depend on each
    other: the penalty for having just spoken must stay larger than what intensity, a raised
    hand and jitter can add together, or one agent can hold the floor.
    """

    wait_weight: float = 1.0
    intensity_weight: float = 2.0
    hand_bonus: float = 1.5
    mention_bonus: float = 20.0
    just_spoke_penalty: float = 10.0
    jitter: float = 1.0
    burst_margin: float = 0.25
    burst_max: int = 3
    engagement_weight: float = 2.0
    challenge_bonus: float = 3.0
    minority_bonus: float = 2.0
    interjection_max: int = 0
    interject_politeness_max: int = 3
    interject_contrarianism_min: int = 7
    interjection_cooldown: int = 5
    outburst_max: int = 0
    outburst_relevance_min: int = 8
    outburst_intensity_min: int = 5
    outburst_cooldown: int = 5
    early_agreement_factor: float = 2.0


@dataclass(frozen=True)
class ModeArc:
    """What a mode does with the arc: its Glasl ceiling, its patience, and what it acts on."""

    glasl_ceiling: int = 2
    patience: int = 3
    heat_challenge: float = 0.05
    acts_on_early_agreement: bool = True
    acts_on_circling: bool = True
    acts_on_scattering: bool = True
    acts_on_ceiling: bool = True
    midpoint_remark: bool = True


@dataclass(frozen=True)
class ModePreset:
    mode: Mode
    floor_rule: FloorRule
    mention_raises_hand: bool
    director: DirectorSettings
    arc: ModeArc = field(default_factory=ModeArc)
