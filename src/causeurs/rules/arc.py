"""The arc's settings: how the salon is measured, the same in every mode."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ArcSettings:
    """How the salon is measured: the same in every mode."""

    window: int = 6
    sides_min: float = 0.5
    disagreement_high: float = 0.4
    agreement_high: float = 0.75
    opening_max: int = 6
    heat_decay: float = 0.8
    heat_sharp: float = 0.1
    heat_personal: float = 0.3
    heat_humiliating: float = 0.5
    heat_threatening: float = 0.8
    servile_min: int = 2
    repeats_high: float = 0.4
    scatter_high: float = 0.5
    remark_cooldown: int = 4
