"""Writing a backup of the database, for the commands."""

from pathlib import Path
from typing import BinaryIO

from causeurs.store.backup import copy_database
from causeurs.texts.errors import NO_DATABASE


class BackupError(Exception):
    """The database could not be copied."""


def write_backup(data_dir: Path, out: BinaryIO) -> None:
    """Write a copy of the database in data_dir to out; a missing file is a BackupError."""
    path = data_dir / "causeurs.db"
    try:
        copy_database(path, out)
    except FileNotFoundError as error:
        raise BackupError(NO_DATABASE.format(path=path)) from error
