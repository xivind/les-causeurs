"""Montaigne: one voice at a time, and a challenge carries a heavy right of reply."""

from causeurs.facts.enums import Mode
from causeurs.modes.preset import DirectorSettings, ModeArc, ModePreset

MONTAIGNE = ModePreset(
    Mode.MONTAIGNE,
    "score",
    False,
    DirectorSettings(
        hand_bonus=0.5,
        mention_bonus=4.0,
        burst_max=1,
        challenge_bonus=6.0,
        outburst_max=1,
    ),
    ModeArc(heat_challenge=0.02),
)
