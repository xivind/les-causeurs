"""The web app's start-up: /health and a database opened and migrated."""

from pathlib import Path

from fastapi.testclient import TestClient

from causeurs.store.db import database
from causeurs.store.migrations import SCHEMA_VERSION, current_version
from causeurs.web.app import create_app


def test_health_reports_ok() -> None:
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_start_up_opens_and_migrates_the_database(tmp_path: Path) -> None:
    env = {
        "CAUSEURS_DATA_DIR": str(tmp_path),
        "CAUSEURS_MODEL_BASE_URL": "http://model.test/v1",
        "CAUSEURS_MODEL_API_KEY": "key",
        "CAUSEURS_PASSWORD": "open sesame",
        "CAUSEURS_SESSION_SECRET": "s" * 32,
    }

    with TestClient(create_app(env)) as client:
        assert client.get("/health").status_code == 200

    assert (tmp_path / "causeurs.db").exists()
    assert current_version(database) == SCHEMA_VERSION
