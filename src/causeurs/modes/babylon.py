"""Babylon: the floor rule scores everyone; bursts are wide and the penalty low.

The penalty for having just spoken is below what `DirectorSettings` asks, on purpose:
Babylon lets an agent speak two beats running.
"""

from causeurs.facts.enums import Mode
from causeurs.modes.preset import DirectorSettings, ModePreset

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
        outburst_max=3,
    ),
)
