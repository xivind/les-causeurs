"""A terminal demo: a small salon against the real model endpoint, printed as it happens.

Run with ./causeurs.sh demo --model <name>. It costs tokens, bounded by --cap.
The database is in memory: nothing is written to the data folder.
"""

import argparse
import asyncio
import contextlib
import logging
import os
import random
import sys
from collections.abc import Sequence
from typing import Any, TextIO

from causeurs.catalog.records import SalonSettings
from causeurs.facts.enums import AgentState, Mode, Phase, Problem, UsageKind
from causeurs.facts.records import AgentFacts, AgentProfile
from causeurs.hub import HubItem, SalonUpdate, StatusUpdate, Toast
from causeurs.names import generate_name
from causeurs.texts import demo as texts
from causeurs.texts.arc import (
    PHASE_LINE,
    PHASE_NAMES,
    PROBLEM_BEGAN,
    PROBLEM_ENDED,
    PROBLEM_STATES,
)
from causeurs.texts.errors import COMMAND_FAILED
from causeurs.texts.toasts import seqs_text
from causeurs.wiring import Parts, WiringError, build

DEFAULT_CAP = 30_000
DEFAULT_BEATS = 12


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=texts.PROG, description=texts.DESCRIPTION)
    parser.add_argument("--model", required=True, help=texts.MODEL_HELP)
    parser.add_argument("--guard-model", default=None, help=texts.GUARD_MODEL_HELP)
    parser.add_argument("--topic", default=texts.DEFAULT_TOPIC)
    parser.add_argument("--cap", type=int, default=DEFAULT_CAP, help=texts.CAP_HELP)
    parser.add_argument("--beats", type=int, default=DEFAULT_BEATS, help=texts.BEATS_HELP)
    parser.add_argument("--mode", choices=list(Mode), default=Mode.FREE_FLOOR)
    return parser.parse_args(argv)


def create_personas(parts: Parts, model: str, rng: random.Random) -> list[AgentFacts]:
    """Three agents with generated names, each with its persona."""
    names: list[str] = []
    members: list[AgentFacts] = []
    for persona in texts.PERSONAS:
        name = generate_name(rng, avoid=names)
        names.append(name)
        members.append(
            parts.agents.create(
                name,
                model=model,
                profile=AgentProfile(
                    role=str(persona["role"]),
                    politeness=int(persona["politeness"]),
                    intensity=int(persona["intensity"]),
                    verbosity=int(persona["verbosity"]),
                    curiosity=int(persona["curiosity"]),
                    contrarianism=int(persona["contrarianism"]),
                    positions=str(persona["positions"]),
                    motivation=str(persona["motivation"]),
                    assumptions=str(persona["assumptions"]),
                    knowledge=str(persona["knowledge"]),
                ),
            )
        )
    return members


def format_update(item: HubItem) -> str | None:
    """One printed line for what matters to a reader; None for the rest."""
    if isinstance(item, Toast):
        return f"[{item.level}] {item.text}"
    if isinstance(item, SalonUpdate):
        return _format_salon_update(item)
    return _format_status(item)


def _format_salon_update(item: SalonUpdate) -> str | None:
    payload = item.payload
    if item.kind == "message":
        quoted = (
            texts.QUOTING.format(seq=payload["quote_seq"])
            if payload.get("quote_seq") is not None
            else ""
        )
        return texts.MESSAGE_LINE.format(
            seq=payload["seq"],
            author=payload["author_name"],
            quoted=quoted,
            text=payload["text"],
        )
    if item.kind == "reaction":
        return texts.REACTION_LINE.format(
            author=payload["author_name"],
            emoji=payload["emoji"],
            message_seq=payload["message_seq"],
        )
    return None


def _format_status(item: StatusUpdate) -> str | None:  # noqa: PLR0911  # one branch per kind
    payload = item.payload
    if item.kind == "hand":
        return texts.HAND_RAISED.format(agent=payload["agent_name"]) if payload["raised"] else None
    if item.kind == "interjected":
        return texts.INTERJECTED_LINE.format(
            agent=payload["agent_name"], message_seq=payload["message_seq"]
        )
    if item.kind == "burst_out":
        return texts.BURST_OUT_LINE.format(
            agent=payload["agent_name"], message_seq=payload["message_seq"]
        )
    if item.kind == "salon_state":
        return texts.SALON_STATE.format(state=payload["state"])
    if item.kind == "phase":
        return PHASE_LINE.format(phase=PHASE_NAMES[Phase(payload["phase"])])
    if item.kind == "problem":
        line = PROBLEM_BEGAN if payload["began"] else PROBLEM_ENDED
        return line.format(problem=PROBLEM_STATES[Problem(payload["problem"])])
    if item.kind == "tokens":
        return texts.TOKENS_LINE.format(
            agent=payload["agent_name"],
            kind=payload["kind"],
            prompt_tokens=payload["prompt_tokens"],
            cached_tokens=payload["cached_tokens"],
            completion_tokens=payload["completion_tokens"],
            reasoning_tokens=payload["reasoning_tokens"],
            seconds=payload["seconds"],
        )
    if item.kind == "no_report":
        line = texts.NO_REPORT_LINE.format(
            agent=payload["agent_name"], seqs=seqs_text(payload["message_seqs"])
        )
        if payload["reported_on"]:
            line += texts.REPORTED_ON.format(seqs=seqs_text(payload["reported_on"]))
        return line
    if item.kind == "report":
        return _format_report(payload)
    if item.kind == "agent_state":
        return _format_agent_state(payload)
    return None


def _format_report(payload: dict[str, Any]) -> str:
    line = texts.REPORT_LINE.format(
        agent=payload["agent_name"],
        seq=payload["message_seq"],
        relevance=payload["relevance"],
        stance=payload["stance"],
        thread=payload["thread"],
        tone=payload["tone"],
    )
    if payload["challenged"]:
        line += texts.CHALLENGED
    if payload["moved"]:
        line += texts.MOVED
    return line


def _format_agent_state(payload: dict[str, Any]) -> str | None:
    if payload["state"] == AgentState.DOZING.value:
        return texts.DOZED_OFF.format(agent=payload["agent_name"])
    if payload["state"] == AgentState.SHARPENING_EARS.value:
        return texts.SHARPENING_EARS.format(agent=payload["agent_name"])
    return None


async def run_demo(
    args: argparse.Namespace,
    parts: Parts,
    rng: random.Random,
    out: TextIO,
) -> None:
    if args.guard_model is not None:
        parts.settings.save("guard.model", args.guard_model)
    members = create_personas(parts, args.model, rng)
    salon = parts.salons.create_salon(
        args.topic,
        Mode(args.mode),
        [agent.id for agent in members],
        settings=SalonSettings(token_cap=args.cap, max_agents=len(members)),
    )
    queue = parts.hub.subscribe()
    print(texts.SALON_HEADING.format(topic=args.topic), file=out)
    print(
        texts.CAST_HEADING
        + ", ".join(
            texts.CAST_MEMBER.format(name=agent.name, role=agent.profile.role) for agent in members
        ),
        file=out,
    )
    print(file=out)

    async def printer() -> None:
        while True:
            line = format_update(await queue.get())
            if line is not None:
                print(line, file=out, flush=True)

    task = asyncio.create_task(printer())
    try:
        await parts.salons.start(salon.id, attended=False, max_beats=args.beats)
        await parts.salons.wait()
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        while not queue.empty():
            line = format_update(queue.get_nowait())
            if line is not None:
                print(line, file=out, flush=True)
    print(file=out)
    print(
        texts.TOKENS_USED.format(used=parts.salons.salon_tokens(salon.id), cap=args.cap),
        file=out,
    )
    for agent in members:
        counts = parts.salons.agent_tokens_by_kind(salon.id, agent.id)
        print(
            texts.AGENT_TOKENS_LINE.format(
                name=agent.name,
                total=sum(counts.values()),
                speaking=counts[UsageKind.SPEAKING],
                listening=counts[UsageKind.LISTENING],
                guard=counts[UsageKind.GUARD],
            ),
            file=out,
        )


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("causeurs").setLevel(logging.INFO)
    try:
        parts = build(os.environ, in_memory=True)
    except WiringError as error:
        print(COMMAND_FAILED.format(command="demo", error=error), file=sys.stderr)
        return 2
    try:
        asyncio.run(run_demo(args, parts, random.Random(), sys.stdout))
    except KeyboardInterrupt:
        print(texts.STOPPED, file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
