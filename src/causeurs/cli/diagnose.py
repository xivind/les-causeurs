"""Print how a stored salon went, for whoever tunes the app.

Run with ./causeurs.sh diagnose [<salon>], which adds the warnings from the container's log.
It costs no tokens. It works on a copy of the database, so the app may be running.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import datetime

from causeurs.cli.summary import positive
from causeurs.facts.enums import ChangeAuthor
from causeurs.facts.records import ChangeFacts, FieldValue, SalonDiagnosis, Trouble
from causeurs.services.diagnosis import DiagnosisRefused
from causeurs.texts import diagnosis as texts
from causeurs.texts.agents import EFFORT_LABELS, FIELD_LABELS
from causeurs.texts.arc import PHASE_NAMES, PROBLEM_STATES
from causeurs.texts.errors import COMMAND_FAILED
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.salon import STATE_NAMES
from causeurs.texts.toasts import salon_label
from causeurs.wiring import WiringError, salon_diagnoser

SECONDS_PER_MINUTE = 60


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=texts.PROG, description=texts.DESCRIPTION)
    parser.add_argument("salon", type=positive, nargs="?", default=None, help=texts.SALON_HELP)
    return parser.parse_args(argv)


def one_line(text: str) -> str:
    """A model's text on one line, without the characters that could steer a terminal."""
    folded = " ".join(text.split())
    return "".join(character for character in folded if character.isprintable())


def clock_time(moment: datetime) -> str:
    return moment.strftime("%H:%M:%S")


def table(columns: Sequence[str], rows: Sequence[Sequence[str | int]]) -> list[str]:
    """The rows under their headings: words to the left, numbers to the right."""
    shown = [[f"{cell:,}" if isinstance(cell, int) else cell for cell in row] for row in rows]
    widths = [max(len(line[index]) for line in (columns, *shown)) for index in range(len(columns))]
    numeric = [bool(rows) and isinstance(rows[0][index], int) for index in range(len(columns))]
    return [
        "  ".join(
            cell.rjust(width) if right else cell.ljust(width)
            for cell, width, right in zip(line, widths, numeric, strict=True)
        ).rstrip()
        for line in (columns, *shown)
    ]


def head_lines(found: SalonDiagnosis) -> list[str]:
    salon, usage = found.salon, found.usage
    names = {"mode": MODE_NAMES[salon.mode], "state": STATE_NAMES[salon.state].lower()}
    lines = [texts.TITLE.format(salon_id=salon.id, topic=one_line(salon_label(salon)))]
    if found.started_at is None:
        lines.append(texts.NOT_STARTED.format(**names))
    else:
        minutes, seconds = divmod(found.seconds, SECONDS_PER_MINUTE)
        lines.append(
            texts.HELD.format(
                **names,
                messages=found.messages,
                minutes=minutes,
                seconds=seconds,
                started=found.started_at.strftime("%Y-%m-%d %H:%M:%S"),
            )
        )
    total = usage.prompt_tokens + usage.completion_tokens
    each = round(total / max(found.messages, 1))
    lines.append(
        texts.TOKENS.format(total=total, cap=salon.token_cap, each=each, cached=usage.cached_tokens)
    )
    return [*lines, texts.TIMES]


def agent_lines(found: SalonDiagnosis) -> list[str]:
    rows = [
        (
            one.agent.name,
            one.sent,
            one.heard,
            one.unreported,
            one.moved,
            one.changed,
            one.refused,
            one.notes,
            one.tidied,
            one.agent.model,
            EFFORT_LABELS[one.agent.reasoning_effort.value],
        )
        for one in found.agents
    ]
    return table(texts.AGENT_COLUMNS, rows) if rows else []


def usage_lines(found: SalonDiagnosis) -> list[str]:
    rows = [
        (
            found.names[line.agent_id],
            texts.USAGE_KINDS[line.kind],
            line.calls,
            line.prompt_tokens,
            line.cached_tokens,
            line.completion_tokens,
            line.reasoning_tokens,
        )
        for line in found.usage_lines
    ]
    return table(texts.USAGE_COLUMNS, rows) if rows else []


def course_lines(found: SalonDiagnosis) -> list[str]:
    """The phases on one line, then the problems on another."""
    phases = [
        texts.PHASE_AT.format(seq=mark.seq, phase=PHASE_NAMES[mark.phase]) for mark in found.phases
    ]
    problems = [
        (texts.PROBLEM_BEGAN_AT if mark.began else texts.PROBLEM_ENDED_AT).format(
            seq=mark.seq, problem=PROBLEM_STATES[mark.problem]
        )
        for mark in found.problems
    ]
    return [", ".join(marks) for marks in (phases, problems) if marks]


def held_lines(value: FieldValue | None) -> list[str]:
    return [] if value is None else [one_line(line) for line in str(value).splitlines()]


def change_lines(change: ChangeFacts, name: str) -> list[str]:
    """Who changed what and what moved them, the lines that went and came, and the reason."""
    by_agent = change.author is ChangeAuthor.AGENT
    head = (texts.CHANGE_BY_AGENT if by_agent else texts.CHANGE_BY_YOU).format(
        time=clock_time(change.created_at), name=name, field=FIELD_LABELS[change.field]
    )
    if change.moved_by_seq is not None:
        head += texts.MOVED_BY.format(seq=change.moved_by_seq, mover=change.moved_by)
    before, after = held_lines(change.before), held_lines(change.after)
    return [
        head,
        *(texts.LINE_GONE.format(line=line) for line in before if line not in after),
        *(texts.LINE_NEW.format(line=line) for line in after if line not in before),
        *([texts.REASON.format(reason=one_line(change.reason))] if change.reason else []),
    ]


def trouble_lines(trouble: Trouble) -> list[str]:
    head = texts.TROUBLE.format(time=clock_time(trouble.at), line=trouble.line)
    if not trouble.written:
        return [head]
    return [head, texts.WRITTEN.format(text=one_line(trouble.written))]


def format_diagnosis(found: SalonDiagnosis) -> str:
    """The whole report, a blank line between its parts."""
    changes = [
        line
        for change in found.changes
        for line in change_lines(change, found.names[change.agent_id])
    ]
    troubles = [line for trouble in found.troubles for line in trouble_lines(trouble)]
    parts = [head_lines(found)]
    for heading, lines in (
        (texts.AGENTS, agent_lines(found)),
        (texts.USAGE, usage_lines(found)),
        (texts.COURSE, course_lines(found)),
        (texts.CHANGES, changes),
        (texts.TROUBLES, troubles),
    ):
        parts.append([heading, *(lines or [texts.NONE])])
    return "\n\n".join("\n".join(part) for part in parts) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        with salon_diagnoser(os.environ) as diagnoser:
            print(format_diagnosis(diagnoser.diagnose(args.salon)), end="")
    except (WiringError, DiagnosisRefused) as error:
        print(COMMAND_FAILED.format(command="diagnose", error=error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
