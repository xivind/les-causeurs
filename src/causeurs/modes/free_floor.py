"""Free floor: the Director scores everyone and may give the floor to a small burst."""

from causeurs.facts.enums import Mode
from causeurs.modes.preset import DirectorSettings, ModeArc, ModePreset

FREE_FLOOR = ModePreset(
    Mode.FREE_FLOOR,
    "score",
    False,
    DirectorSettings(mention_bonus=6.0, interjection_max=1, outburst_max=1),
    ModeArc(glasl_ceiling=4, acts_on_scattering=False, midpoint_remark=False),
)
