"""The online backup of the database."""

import sqlite3
from io import BytesIO
from pathlib import Path

import pytest
from factories import T0

from causeurs.cli.backup import main
from causeurs.facts.records import AgentProfile
from causeurs.store import init_db
from causeurs.store.agents import create_agent
from causeurs.store.backup import copy_database
from causeurs.store.db import database


def a_database(tmp_path: Path) -> Path:
    """A file database holding one agent, with its connection left open."""
    path = tmp_path / "causeurs.db"
    init_db(path)
    create_agent("Sally Fisher", "test-model", AgentProfile(role="semiotician"), T0)
    return path


def test_the_copy_holds_what_was_written_and_passes_the_integrity_check(
    tmp_path: Path,
) -> None:
    path = a_database(tmp_path)
    try:
        out = BytesIO()
        copy_database(path, out)
        copy = tmp_path / "copy.db"
        copy.write_bytes(out.getvalue())
        connection = sqlite3.connect(copy)
        try:
            assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert connection.execute("SELECT name FROM agent").fetchall() == [("Sally Fisher",)]
        finally:
            connection.close()
    finally:
        database.close()


def test_the_live_file_is_unchanged(tmp_path: Path) -> None:
    path = a_database(tmp_path)
    try:
        before = (path.stat().st_size, path.stat().st_mtime_ns)
        copy_database(path, BytesIO())
        after = (path.stat().st_size, path.stat().st_mtime_ns)

        assert after == before
        assert sorted(entry.name for entry in tmp_path.iterdir()) == [
            "causeurs.db",
            "causeurs.db-shm",
            "causeurs.db-wal",
        ]
    finally:
        database.close()


def test_a_missing_database_fails_and_is_not_created(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = main([], out=BytesIO(), env={"CAUSEURS_DATA_DIR": str(tmp_path)})

    assert result == 1
    assert capsys.readouterr().err == f"causeurs backup: no database at {tmp_path}/causeurs.db\n"
    assert not (tmp_path / "causeurs.db").exists()


def test_main_writes_the_copy_to_out(tmp_path: Path) -> None:
    a_database(tmp_path)
    try:
        out = BytesIO()
        result = main([], out=out, env={"CAUSEURS_DATA_DIR": str(tmp_path)})

        assert result == 0
        assert out.getvalue().startswith(b"SQLite format 3\x00")
    finally:
        database.close()
