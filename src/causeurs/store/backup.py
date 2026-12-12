"""The online copy of the database: read-only, into memory, then out."""

import sqlite3
from pathlib import Path
from typing import BinaryIO


def copy_database(path: Path, out: BinaryIO) -> None:
    """Write a consistent copy of the database at path to out, changing nothing in it."""
    if not path.exists():
        raise FileNotFoundError(str(path))
    source = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    copy = sqlite3.connect(":memory:")
    try:
        source.backup(copy)
        out.write(copy.serialize())
    finally:
        source.close()
        copy.close()
