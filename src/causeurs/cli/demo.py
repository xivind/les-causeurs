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

DEFAULT_TOPIC = "The practical implications of Ogden and Richards's triangle of meaning"
DEFAULT_CAP = 30_000
DEFAULT_BEATS = 12

PERSONAS: tuple[dict[str, str | int], ...] = (
    {
        "role": "semiotician",
        "politeness": 6, "intensity": 7, "verbosity": 5, "curiosity": 6, "contrarianism": 7,
        "positions": "Meaning lives in the relation between word, thought and thing, "
        "never in the word alone.",
        "motivation": "To show that meaning is never fixed in words alone.",
        "assumptions": "Every reader brings a different thought to the same word.",
        "knowledge": "Ogden and Richards, The Meaning of Meaning (1923): the triangle of "
        "symbol, thought (reference) and referent, with only an indirect, dotted link "
        "between symbol and referent.",
    },
    {
        "role": "software architect",
        "politeness": 2, "intensity": 6, "verbosity": 4, "curiosity": 5, "contrarianism": 8,
        "positions": "A word means what the team agrees it means. The triangle of meaning "
        "is a philosopher's toy that changes nothing in practice.",
        "motivation": "To show that agreed definitions beat theories of meaning.",
        "assumptions": "A word can be pinned down by agreement, and should be.",
        "knowledge": "Domain-driven design: a ubiquitous language agreed within each bounded "
        "context.",
    },
    {
        "role": "primary school teacher",
        "politeness": 8, "intensity": 4, "verbosity": 6, "curiosity": 7, "contrarianism": 3,
        "positions": "A word is learned through use, not through definitions.",
        "motivation": "To find out what makes a new word stick for a child.",
        "assumptions": "Children learn more from their mistakes than from definitions.",
        "knowledge": "How children learn words: by pointing, naming and getting it wrong.",
    },
)  # fmt: skip


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="causeurs.sh demo", description="Run a small salon and print it."
    )
    parser.add_argument("--model", required=True, help="model name, as the endpoint lists it")
    parser.add_argument(
        "--guard-model", default=None, help="model for the guard; each agent's own when left out"
    )
    parser.add_argument("--topic", default=DEFAULT_TOPIC)
    parser.add_argument("--cap", type=int, default=DEFAULT_CAP, help="salon token cap")
    parser.add_argument("--beats", type=int, default=DEFAULT_BEATS, help="at most this many")
    parser.add_argument("--mode", choices=list(Mode), default=Mode.FREE_FLOOR)
    return parser.parse_args(argv)


def create_personas(parts: Parts, model: str, rng: random.Random) -> list[AgentFacts]:
    """Three agents with generated names, each with its persona."""
    names: list[str] = []
    members: list[AgentFacts] = []
    for persona in PERSONAS:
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
            f" (quoting #{payload['quote_seq']})" if payload.get("quote_seq") is not None else ""
        )
        return f"#{payload['seq']} {payload['author_name']}{quoted}: {payload['text']}"
    if item.kind == "reaction":
        return (
            f"    {payload['author_name']} reacted {payload['emoji']} to #{payload['message_seq']}"
        )
    return None


def _format_status(item: StatusUpdate) -> str | None:  # noqa: PLR0911  # one branch per kind
    payload = item.payload
    if item.kind == "hand":
        return f"    {payload['agent_name']} raised a hand" if payload["raised"] else None
    if item.kind == "interjected":
        return f"    {payload['agent_name']} cuts in on #{payload['message_seq']}"
    if item.kind == "burst_out":
        return f"    {payload['agent_name']} is provoked by #{payload['message_seq']}"
    if item.kind == "salon_state":
        return f"Salon {payload['state']}."
    if item.kind == "phase":
        return PHASE_LINE.format(phase=PHASE_NAMES[Phase(payload["phase"])])
    if item.kind == "problem":
        line = PROBLEM_BEGAN if payload["began"] else PROBLEM_ENDED
        return line.format(problem=PROBLEM_STATES[Problem(payload["problem"])])
    if item.kind == "tokens":
        return (
            f"    tokens: {payload['agent_name']} {payload['kind']}: "
            f"{payload['prompt_tokens']} in ({payload['cached_tokens']} cached), "
            f"{payload['completion_tokens']} out ({payload['reasoning_tokens']} reasoning)"
            f", {payload['seconds']:.1f} s"
        )
    if item.kind == "no_report":
        line = f"    {payload['agent_name']} gave no report on {seqs_text(payload['message_seqs'])}"
        if payload["reported_on"]:
            line += f" (reported on {seqs_text(payload['reported_on'])})"
        return line
    if item.kind == "report":
        return _format_report(payload)
    if item.kind == "agent_state":
        return _format_agent_state(payload)
    return None


def _format_report(payload: dict[str, Any]) -> str:
    line = (
        f"    {payload['agent_name']} heard #{payload['message_seq']}: "
        f"relevance {payload['relevance']}, {payload['stance']}, {payload['thread']}, "
        f"{payload['tone']}"
    )
    if payload["challenged"]:
        line += ", challenged"
    if payload["moved"]:
        line += ", moved"
    return line


def _format_agent_state(payload: dict[str, Any]) -> str | None:
    if payload["state"] == AgentState.DOZING.value:
        return f"    {payload['agent_name']} dozed off"
    if payload["state"] == AgentState.SHARPENING_EARS.value:
        return f"    {payload['agent_name']} is sharpening ears"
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
    print(f"Salon: {args.topic}", file=out)
    print(
        "Cast: " + ", ".join(f"{agent.name} ({agent.profile.role})" for agent in members),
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
    print(f"Tokens used: {parts.salons.salon_tokens(salon.id)} of {args.cap}", file=out)
    for agent in members:
        counts = parts.salons.agent_tokens_by_kind(salon.id, agent.id)
        print(
            f"    {agent.name}: {sum(counts.values())} "
            f"(speaking {counts[UsageKind.SPEAKING]}, listening {counts[UsageKind.LISTENING]}, "
            f"guard {counts[UsageKind.GUARD]})",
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
        print("Stopped.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
