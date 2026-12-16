"""Babylon: the floor rule scores everyone; bursts are wide and the penalty low.

The penalty for having just spoken is below what `DirectorSettings` asks, on purpose:
Babylon lets an agent speak two beats running.
"""

from causeurs.facts.enums import Mode
from causeurs.modes.preset import DirectorSettings, ModeArc, ModePreset

BABYLON = ModePreset(
    Mode.BABYLON,
    "score",
    False,
    DirectorSettings(
        hand_bonus=0.3,
        mention_bonus=1.0,
        just_spoke_penalty=1.0,
        burst_margin=2.0,
        burst_max=4,
        challenge_bonus=0.0,
        interjection_max=3,
        interjection_cooldown=0,
        outburst_max=3,
        early_agreement_factor=1.0,
    ),
    ModeArc(
        glasl_ceiling=5,
        heat_challenge=0.1,
        acts_on_early_agreement=False,
        acts_on_circling=False,
        acts_on_scattering=False,
        midpoint_remark=False,
    ),
)
