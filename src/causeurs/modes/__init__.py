"""The modes, each a preset of floor rule, mention behaviour and Director settings."""

from collections.abc import Mapping

from causeurs.facts.enums import Mode
from causeurs.modes.babylon import BABYLON
from causeurs.modes.chair_led import CHAIR_LED
from causeurs.modes.free_floor import FREE_FLOOR
from causeurs.modes.montaigne import MONTAIGNE
from causeurs.modes.preset import ModePreset
from causeurs.modes.town_hall import TOWN_HALL

PRESETS: Mapping[Mode, ModePreset] = {
    Mode.BABYLON: BABYLON,
    Mode.FREE_FLOOR: FREE_FLOOR,
    Mode.TOWN_HALL: TOWN_HALL,
    Mode.MONTAIGNE: MONTAIGNE,
    Mode.CHAIR_LED: CHAIR_LED,
}
