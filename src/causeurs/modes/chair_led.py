"""Chair-led: the Director never picks; the Chair gives the floor, and a mention raises a hand."""

from causeurs.facts.enums import Mode
from causeurs.modes.preset import DirectorSettings, ModePreset

CHAIR_LED = ModePreset(Mode.CHAIR_LED, "chair", True, DirectorSettings())
