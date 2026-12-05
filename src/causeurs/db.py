"""Opening the SQLite database: one file in the data folder, WAL mode, foreign keys on."""

from pathlib import Path

from peewee import SqliteDatabase

from causeurs.models import MODELS, database
from causeurs.settings import Settings


def init_db(path: str | Path) -> SqliteDatabase:
    """Open the database at path (":memory:" in tests) and create any missing tables."""
    database.init(str(path), pragmas={"journal_mode": "wal", "foreign_keys": 1})
    database.connect(reuse_if_open=True)
    database.create_tables(MODELS)
    return database


def open_database(settings: Settings) -> SqliteDatabase:
    """Create the data folder if needed and open causeurs.db in it."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return init_db(settings.data_dir / "causeurs.db")
