"""Opening the SQLite database: one file in the data folder, WAL mode, foreign keys on.

An existing file is backed up before it is migrated, so a failed upgrade never loses the
salon; a file the migrations refuse is left exactly as it was.
"""

import sqlite3
from pathlib import Path
from typing import cast

from peewee import SqliteDatabase

from causeurs.store.db import database
from causeurs.store.migrations import SCHEMA_VERSION, MigrationError, migrate


def init_db(path: str | Path) -> SqliteDatabase:
    """Open the database at path (":memory:" in tests) and migrate it to this app's version."""
    database.init(str(path), pragmas={"journal_mode": "wal", "foreign_keys": 1})
    database.connect(reuse_if_open=True)
    migrate(database)
    return database


def _file_version(path: Path) -> int | None:
    """The schema version in a file, without opening it through Peewee."""
    connection = sqlite3.connect(path)
    try:
        names = {
            cast(str, row[0])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "schemaversion" not in names:
            return None
        row = connection.execute("SELECT version FROM schemaversion LIMIT 1").fetchone()
        return None if row is None else cast(int, row[0])
    finally:
        connection.close()


def _backup(path: Path, version: int | None) -> None:
    """Copy the file, WAL included, next to it; an older backup of that name is replaced."""
    source = sqlite3.connect(path)
    destination = sqlite3.connect(path.parent / f"causeurs.db.backup-v{version or 0}")
    try:
        with destination:
            source.backup(destination)
    finally:
        source.close()
        destination.close()


def open_database(data_dir: Path) -> SqliteDatabase:
    """Create the data folder if needed, back up an old file, then open causeurs.db in it."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "causeurs.db"
    if path.exists():
        version = _file_version(path)
        if version is None or version < SCHEMA_VERSION:
            _backup(path, version)
    try:
        return init_db(path)
    except MigrationError as error:
        raise MigrationError(f"{path}: {error}") from error
