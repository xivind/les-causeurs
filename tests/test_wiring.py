"""The composition root: settings, the database and the parts, built once at start-up."""

from pathlib import Path

import pytest
from factories import make_agent, make_salon

from causeurs.facts.enums import SalonState
from causeurs.store import init_db
from causeurs.store.db import database
from causeurs.store.salon import get_salon
from causeurs.wiring import WiringError, build


def test_build_reports_a_missing_setting() -> None:
    with pytest.raises(WiringError, match="CAUSEURS_MODEL_BASE_URL is not set"):
        build({"CAUSEURS_MODEL_API_KEY": "key"})


def test_build_pauses_salons_left_running(tmp_path: Path) -> None:
    init_db(tmp_path / "causeurs.db")
    salon = make_salon(make_agent(), state=SalonState.RUNNING.value)
    database.close()

    parts = build(
        {
            "CAUSEURS_DATA_DIR": str(tmp_path),
            "CAUSEURS_MODEL_BASE_URL": "http://model.test/v1",
            "CAUSEURS_MODEL_API_KEY": "key",
        }
    )

    assert get_salon(salon.id).state is SalonState.PAUSED
    assert parts.salons.running_salon_id() is None
