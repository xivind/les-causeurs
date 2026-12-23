"""Try the Rapporteur on a stored conversation, and print each summary with its cost.

Run with ./causeurs.sh summary <salon> [--model <name>] [--length <tokens>] [--parts <n>].
It costs tokens. It works on a copy of the database, so the app may be running.
"""

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from typing import TextIO

from causeurs.services.summary_trial import SummaryTrial, TrialPart, TrialRefused, TrialSummary
from causeurs.texts import summary_trial as texts
from causeurs.texts.errors import COMMAND_FAILED
from causeurs.wiring import WiringError, summary_trial

DEFAULT_PARTS = 2


def positive(value: str) -> int:
    """A whole number above 0, for argparse."""
    if not value.isdecimal() or int(value) == 0:
        raise argparse.ArgumentTypeError(texts.NOT_POSITIVE)
    return int(value)


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=texts.PROG, description=texts.DESCRIPTION)
    parser.add_argument("salon", type=positive, help=texts.SALON_HELP)
    parser.add_argument("--model", default=None, help=texts.MODEL_HELP)
    parser.add_argument("--length", type=positive, default=None, help=texts.LENGTH_HELP)
    parser.add_argument("--parts", type=positive, default=DEFAULT_PARTS, help=texts.PARTS_HELP)
    return parser.parse_args(argv)


def format_summary(summary: TrialSummary) -> str:
    """The text as the model wrote it, why it would be lost, and the figures."""
    lines = [summary.text, ""] if summary.text else []
    if summary.lost:
        line = texts.LOST_DETAIL if summary.detail else texts.LOST
        lines.append(line.format(why=summary.lost, detail=summary.detail))
    lines.append(
        texts.FIGURES.format(
            prompt_tokens=summary.usage.prompt_tokens,
            completion_tokens=summary.usage.completion_tokens,
            reasoning_tokens=summary.usage.reasoning_tokens,
            seconds=summary.seconds,
        )
    )
    return "\n".join(lines) + "\n"


async def run(args: argparse.Namespace, trial: SummaryTrial, out: TextIO) -> None:
    number = 0
    async for item in trial.run(args.salon, args.parts, args.model, args.length):
        if isinstance(item, TrialPart):
            number += 1
            heading = texts.HEADING.format(
                number=number, first=item.first_seq, last=item.last_seq, model=item.model
            )
            print(f"{heading}\n", file=out, flush=True)
        else:
            print(format_summary(item), file=out, flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        with summary_trial(os.environ) as trial:
            asyncio.run(run(args, trial, sys.stdout))
    except (WiringError, TrialRefused) as error:
        print(COMMAND_FAILED.format(command="summary", error=error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
