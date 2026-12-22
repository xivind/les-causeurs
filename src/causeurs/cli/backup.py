"""python -m causeurs.cli.backup: write a consistent copy of the database to stdout."""

import os
import sys
from collections.abc import Mapping, Sequence
from typing import BinaryIO

from causeurs.services.backup import BackupError, write_backup
from causeurs.texts.errors import COMMAND_FAILED
from causeurs.wiring import data_dir


def main(
    argv: Sequence[str] | None = None,
    out: BinaryIO | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Copy the database to out; return 0, or 1 and a message on stderr when it is missing."""
    if out is None:
        out = sys.stdout.buffer
    if env is None:
        env = os.environ
    try:
        write_backup(data_dir(env), out)
    except BackupError as error:
        print(COMMAND_FAILED.format(command="backup", error=error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
