"""The settings' service: reading every setting, saving one and resetting it."""

import logging

from causeurs.catalog.confirm import Confirmation, confirmation_for
from causeurs.catalog.records import Tuning
from causeurs.catalog.specs import CATALOG, SettingEntry, setting_label, spec_for, text_key
from causeurs.catalog.values import (
    SettingRefused,
    check_value,
    format_value,
    valid_overrides,
    value_text,
)
from causeurs.clock import Clock
from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import Mode
from causeurs.services.salons import SalonService
from causeurs.services.tuning import current_tuning
from causeurs.store import settings as settings_store
from causeurs.texts import toasts
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.settings import SETTING_TEXTS

logger = logging.getLogger(__name__)


class SettingsService:
    """The settings screen's service: list, save and reset."""

    def __init__(self, clock: Clock, salons: SalonService) -> None:
        self._clock = clock
        self._salons = salons

    def tuning(self) -> Tuning:
        """The effective settings."""
        return current_tuning()

    def entries(self) -> list[SettingEntry]:
        """One line per setting, in the catalogue's order."""
        valid = valid_overrides(settings_store.overrides())
        entries: list[SettingEntry] = []
        for spec in CATALOG:
            value = valid.get(spec.key, spec.default)
            entries.append(
                SettingEntry(
                    spec=spec,
                    label=setting_label(spec.key),
                    explanation=SETTING_TEXTS[text_key(spec.key)].explanation,
                    value=value,
                    overridden=value != spec.default,
                )
            )
        return entries

    def confirmation(self, key: str, text: str) -> Confirmation | None:
        """What to ask before saving that text, or None: nothing to ask, refused, or no change."""
        try:
            value = check_value(key, text)
        except SettingRefused:
            return None
        spec = spec_for(key)
        assert spec is not None
        effective = valid_overrides(settings_store.overrides()).get(key, spec.default)
        if value == effective:
            return None
        return confirmation_for(key, value)

    def save(self, key: str, text: str, confirmed: bool = False) -> OrderResult:
        """Check the value, store it and say so; a refused value stores nothing."""
        try:
            value = check_value(key, text)
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        if not confirmed and self.confirmation(key, text) is not None:
            return OrderResult(False, toasts.SETTING_NOT_CONFIRMED.format(label=setting_label(key)))
        spec = spec_for(key)
        assert spec is not None
        if value == spec.default:
            return self.reset(key)
        settings_store.set_override(key, value, self._clock.now())
        self._salons.retune()
        logger.info("Setting saved: %s = %s", key, format_value(value))
        return OrderResult(
            True,
            toasts.SETTING_SAVED.format(label=setting_label(key), value=value_text(key, value)),
        )

    def reset(self, key: str) -> OrderResult:
        """Remove the override of that key, or say why it cannot be removed."""
        spec = spec_for(key)
        if spec is None:
            return OrderResult(False, toasts.SETTING_UNKNOWN.format(key=key))
        if not spec.editable:
            return OrderResult(False, toasts.SETTING_READ_ONLY.format(label=setting_label(key)))
        settings_store.delete_override(key)
        self._salons.retune()
        logger.info("Setting reset: %s", key)
        return OrderResult(
            True,
            toasts.SETTING_RESET.format(
                label=setting_label(key), value=value_text(key, spec.default)
            ),
        )

    def reset_mode(self, mode: Mode) -> OrderResult:
        """Remove every override of that mode, or say there is none."""
        prefix = f"mode.{mode.value}."
        keys = [spec.key for spec in CATALOG if spec.editable and spec.key.startswith(prefix)]
        count = settings_store.delete_overrides(keys)
        name = MODE_NAMES[mode]
        if count == 0:
            return OrderResult(False, toasts.MODE_ALREADY_DEFAULT.format(mode=name))
        self._salons.retune()
        logger.info("Mode reset: %s (%d settings)", name, count)
        return OrderResult(True, toasts.MODE_RESET.format(mode=name))
