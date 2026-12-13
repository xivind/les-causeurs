"""The settings' service: reading every setting, saving one and resetting it."""

import logging

from causeurs.catalog.records import Tuning
from causeurs.catalog.specs import CATALOG, SettingEntry, setting_label, spec_for, text_key
from causeurs.catalog.values import SettingRefused, check_value, format_value, valid_overrides
from causeurs.clock import Clock
from causeurs.engine.orders import OrderResult
from causeurs.services.salons import SalonService
from causeurs.services.tuning import current_tuning
from causeurs.store import settings as settings_store
from causeurs.texts import toasts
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
        return [
            SettingEntry(
                spec=spec,
                label=setting_label(spec.key),
                explanation=SETTING_TEXTS[text_key(spec.key)].explanation,
                value=valid.get(spec.key, spec.default),
                overridden=spec.key in valid,
            )
            for spec in CATALOG
        ]

    def save(self, key: str, text: str) -> OrderResult:
        """Check the value, store it and say so; a refused value stores nothing."""
        try:
            value = check_value(key, text)
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        settings_store.set_override(key, value, self._clock.now())
        self._salons.retune()
        logger.info("Setting saved: %s = %s", key, format_value(value))
        return OrderResult(
            True,
            toasts.SETTING_SAVED.format(label=setting_label(key), value=format_value(value)),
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
            toasts.SETTING_RESET.format(label=setting_label(key), value=format_value(spec.default)),
        )
