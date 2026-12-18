"""Which changes to the settings the user must confirm, and what the dialog says."""

from collections.abc import Mapping
from dataclasses import dataclass

from causeurs.catalog.specs import SettingValue
from causeurs.catalog.values import format_value
from causeurs.facts.enums import GuardCategory
from causeurs.texts.guard import GUARD_RULE_NAMES
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.settings import (
    CEILING_ACTION,
    CEILING_TEXT,
    CEILING_TITLE,
    GUARDRAIL_OFF_ACTION,
    GUARDRAIL_OFF_TEXT,
    GUARDRAIL_OFF_TITLE,
)

CEILING_CONFIRM_ABOVE = 5

_GUARDRAIL_KEYS: Mapping[str, str] = {
    f"guard.{category.value}": GUARD_RULE_NAMES[category] for category in GuardCategory
}
_CEILING_KEYS: Mapping[str, str] = {
    f"mode.{mode.value}.glasl_ceiling": name for mode, name in MODE_NAMES.items()
}


@dataclass(frozen=True)
class Confirmation:
    """What the confirm dialog says: its title, its text and its button."""

    title: str
    text: str
    action: str


def confirmation_for(key: str, value: SettingValue) -> Confirmation | None:
    """What to ask before that setting takes that value, or None when nothing needs asking."""
    rule = _GUARDRAIL_KEYS.get(key)
    if rule is not None and value is False:
        return Confirmation(
            title=GUARDRAIL_OFF_TITLE.format(rule=rule),
            text=GUARDRAIL_OFF_TEXT,
            action=GUARDRAIL_OFF_ACTION,
        )
    mode_name = _CEILING_KEYS.get(key)
    if mode_name is not None and isinstance(value, int | float) and value > CEILING_CONFIRM_ABOVE:
        return Confirmation(
            title=CEILING_TITLE.format(mode=mode_name, value=format_value(value)),
            text=CEILING_TEXT,
            action=CEILING_ACTION,
        )
    return None
