"""The effective settings: the code's defaults with the stored overrides applied."""

from causeurs.catalog.records import Tuning
from causeurs.catalog.values import tuning_from
from causeurs.store import settings as settings_store


def current_tuning() -> Tuning:
    """The settings every service runs on."""
    return tuning_from(settings_store.overrides())
