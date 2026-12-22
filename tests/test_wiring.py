"""The composition root: settings, the database and the parts, built once at start-up."""

import random
from pathlib import Path

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient

from causeurs.catalog.records import Tuning
from causeurs.facts.enums import SalonState
from causeurs.store import init_db
from causeurs.store.db import database
from causeurs.store.salon import get_salon
from causeurs.wiring import WiringError, build, build_in_memory


def test_build_reports_a_missing_setting() -> None:
    with pytest.raises(WiringError, match="CAUSEURS_MODEL_BASE_URL is not set"):
        build({"CAUSEURS_MODEL_API_KEY": "key"})


async def test_build_pauses_salons_left_running(tmp_path: Path) -> None:
    init_db(tmp_path / "causeurs.db", T0)
    salon = make_salon(make_agent(), state=SalonState.RUNNING.value)
    database.close()

    parts = build(
        {
            "CAUSEURS_DATA_DIR": str(tmp_path),
            "CAUSEURS_MODEL_BASE_URL": "http://model.test/v1",
            "CAUSEURS_MODEL_API_KEY": "key",
            "CAUSEURS_PASSWORD": "open sesame",
            "CAUSEURS_SESSION_SECRET": "s" * 32,
        }
    )

    assert get_salon(salon.id).state is SalonState.PAUSED
    assert (await parts.salons.start(salon.id, max_beats=0)).ok
    await parts.salons.wait()


def test_the_parts_hold_the_gate() -> None:
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))

    assert parts.gate.admits("password") is True


def test_the_parts_hold_the_settings() -> None:
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))

    assert parts.settings.tuning() == Tuning()
