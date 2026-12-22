"""The web app over in-memory parts, for the tests that ask it for pages. Import with
`from web_rigs import ...`; the fixtures over it are in `conftest.py`."""

import json
import random
from collections.abc import Sequence
from pathlib import Path

from factories import T0
from fakes import FakeClock, FakeModelClient
from fastapi.testclient import TestClient
from httpx2 import Response

from causeurs.engine.recorder import Recorder
from causeurs.store import init_db
from causeurs.wiring import Parts, build_in_memory

PASSWORD = "open sesame"
HTMX = {"HX-Request": "true"}


def parts_over_a_file(folder: Path, client: FakeModelClient, clock: FakeClock) -> Parts:
    """In-memory parts moved onto a file: the app serves each request on a worker thread,
    and an in-memory database is one per thread."""
    parts = build_in_memory(client, clock, random.Random(7), password=PASSWORD)
    init_db(folder / "web.db", T0)
    return parts


def sign_in(web: TestClient) -> None:
    assert web.post("/session", data={"password": PASSWORD}).status_code == 303


def add_agents(parts: Parts, names: Sequence[str]) -> list[int]:
    """An agent of each name, in that order: their ids."""
    made = [
        parts.agents.add({"name": name, "role": "Architect", "model": "model-a"}).agent
        for name in names
    ]
    return [agent.id for agent in made if agent is not None]


def recorder(parts: Parts, salon_id: int) -> Recorder:
    return Recorder(salon_id, parts.hub, FakeClock())


def toast(response: Response) -> dict[str, str]:
    """The toast a response carries."""
    found: dict[str, str] = json.loads(response.headers["HX-Trigger"])["toast"]
    return found
