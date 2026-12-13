"""A mode is a preset: how the floor is shared, and what the Director weighs."""

from dataclasses import dataclass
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
    outburst_max: int = 0
    outburst_relevance_min: int = 8
    outburst_intensity_min: int = 5
    outburst_cooldown: int = 5


@dataclass(frozen=True)
class ModePreset:
    mode: Mode
    floor_rule: FloorRule
    mention_raises_hand: bool
    director: DirectorSettings
