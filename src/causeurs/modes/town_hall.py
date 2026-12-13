"""Town hall: one speaker at a time, a mention first, then the hands in the order raised."""

from causeurs.facts.enums import Mode
from causeurs.modes.preset import DirectorSettings, ModePreset

TOWN_HALL = ModePreset(Mode.TOWN_HALL, "queue", False, DirectorSettings(outburst_max=1))
