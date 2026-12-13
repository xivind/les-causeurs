"""The settings service: save, reset and list every setting."""

import random

from fakes import FakeClock, FakeModelClient

from causeurs.catalog.specs import CATALOG
from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import Mode
from causeurs.store.settings import overrides
from causeurs.wiring import Parts, build_in_memory


def the_parts() -> Parts:
    return build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))


def test_save_stores_an_override() -> None:
    parts = the_parts()

    assert parts.settings.save("mode.free_floor.mention_bonus", "8") == OrderResult(
        True, "Free floor: Mention is now 8."
    )
    assert parts.settings.tuning().presets[Mode.FREE_FLOOR].director.mention_bonus == 8.0
    assert overrides() == {"mode.free_floor.mention_bonus": 8.0}


def test_a_refused_value_stores_nothing() -> None:
    parts = the_parts()

    assert parts.settings.save("mode.free_floor.mention_bonus", "51") == OrderResult(
        False, "Free floor: Mention must be from 0 to 50."
    )
    assert overrides() == {}


def test_read_only_is_refused() -> None:
    parts = the_parts()

    assert parts.settings.save("engagement.smoothing", "0.9") == OrderResult(
        False, "Smoothing is read-only."
    )
    assert parts.settings.reset("engagement.smoothing") == OrderResult(
        False, "Smoothing is read-only."
    )


def test_reset_goes_back_to_the_default() -> None:
    parts = the_parts()
    parts.settings.save("mode.free_floor.mention_bonus", "8")

    assert parts.settings.reset("mode.free_floor.mention_bonus") == OrderResult(
        True, "Free floor: Mention is back to its default, 6."
    )
    assert overrides() == {}


def test_entries() -> None:
    parts = the_parts()
    parts.settings.save("mode.babylon.burst_max", "5")

    entries = parts.settings.entries()

    assert [entry.spec for entry in entries] == list(CATALOG)
    burst = next(entry for entry in entries if entry.spec.key == "mode.babylon.burst_max")
    assert burst.value == 5
    assert burst.overridden is True
    assert burst.label == "Babylon: Most in a burst"
    assert burst.explanation == "The most agents who speak in one beat."
    smoothing = next(entry for entry in entries if entry.spec.key == "engagement.smoothing")
    assert smoothing.spec.editable is False
    assert smoothing.value == 0.3
    assert smoothing.overridden is False
