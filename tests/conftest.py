"""Shared fixtures."""

from collections.abc import Iterator

import pytest
from peewee import SqliteDatabase

from causeurs.store import init_db


@pytest.fixture
def db() -> Iterator[SqliteDatabase]:
    """A fresh in-memory database for one test."""
    database = init_db(":memory:")
    yield database
    database.close()
