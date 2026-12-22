"""Shared fixtures."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from factories import T0
from fakes import FakeClock, FakeModelClient
from fastapi.testclient import TestClient
from peewee import SqliteDatabase
from web_rigs import parts_over_a_file, sign_in

from causeurs.store import init_db
from causeurs.web.app import create_app
from causeurs.wiring import Parts


@pytest.fixture
def db() -> Iterator[SqliteDatabase]:
    """A fresh in-memory database for one test."""
    database = init_db(":memory:", T0)
    yield database
    database.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def parts(tmp_path: Path, clock: FakeClock) -> Parts:
    """The web app's parts, over an endpoint with two models."""
    client = FakeModelClient(model_list=("model-a", "model-b"))
    return parts_over_a_file(tmp_path, client, clock)


@pytest.fixture
def web(parts: Parts) -> Iterator[TestClient]:
    """A client that is not signed in."""
    with TestClient(create_app(parts=parts), follow_redirects=False) as client:
        yield client


@pytest.fixture
def chair(web: TestClient) -> TestClient:
    """A client signed in."""
    sign_in(web)
    return web
