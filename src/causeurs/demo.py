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
from typing import TextIO

from causeurs.clock import Clock, SystemClock
from causeurs.engine import EngineDeps, SalonEngine
from causeurs.facts.enums import Mode, SalonState
from causeurs.facts.records import SalonFacts
from causeurs.hub import Hub, HubItem, Toast
from causeurs.llm.client import ModelClient, OpenAIModelClient
from causeurs.names import generate_name
from causeurs.rules.floor import RulesDirector
from causeurs.settings import SettingsError, load_settings
from causeurs.store import init_db
from causeurs.store.agents import Agent
from causeurs.store.salon import (
    Invitation,
    agent_tokens,
    cast,
    create_salon,
    salon_tokens,
)

DEFAULT_TOPIC = "The practical implications of Ogden and Richards's triangle of meaning"
DEFAULT_CAP = 30_000
DEFAULT_BEATS = 12

PERSONAS: tuple[dict[str, str | int], ...] = (
    {
        "role": "semiotician",
        "politeness": 6, "intensity": 7, "verbosity": 5, "curiosity": 6, "contrarianism": 7,
        "positions": "Meaning lives in the relation between word, thought and thing, "
        "never in the word alone.",
        "knowledge": "Ogden and Richards, The Meaning of Meaning (1923): the triangle of "
        "symbol, thought (reference) and referent, with only an indirect, dotted link "
        "between symbol and referent.",
    },
    {
        "role": "software architect",
        "politeness": 4, "intensity": 6, "verbosity": 4, "curiosity": 8, "contrarianism": 5,
        "positions": "Most failures in large systems are failures of shared vocabulary.",
        "knowledge": "Domain-driven design: a ubiquitous language agreed within each bounded "
        "context.",
    },
    {
        "role": "primary school teacher",
        "politeness": 8, "intensity": 4, "verbosity": 6, "curiosity": 7, "contrarianism": 3,
        "positions": "A word is learned through use, not through definitions.",
        "knowledge": "How children learn words: by pointing, naming and getting it wrong.",
    },
)  # fmt: skip


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="causeurs.sh demo", description="Run a small salon and print it."
    )
    parser.add_argument("--model", required=True, help="model name, as the endpoint lists it")
    parser.add_argument("--topic", default=DEFAULT_TOPIC)
    parser.add_argument("--cap", type=int, default=DEFAULT_CAP, help="room token cap")
    parser.add_argument("--beats", type=int, default=DEFAULT_BEATS, help="at most this many")
    return parser.parse_args(argv)


def create_demo_salon(
    model: str, topic: str, cap: int, rng: random.Random, clock: Clock
) -> SalonFacts:
    """Three agents with generated names, in a free-floor salon the Chair has left."""
    salon = create_salon(topic, Mode.FREE_FLOOR, SalonState.RUNNING_UNATTENDED, cap, clock.now())
    names: list[str] = []
    for persona in PERSONAS:
        name = generate_name(rng, avoid=names)
        names.append(name)
        agent = Agent.create(
            name=name,
            role=str(persona["role"]),
            politeness=int(persona["politeness"]),
            intensity=int(persona["intensity"]),
            verbosity=int(persona["verbosity"]),
            curiosity=int(persona["curiosity"]),
            contrarianism=int(persona["contrarianism"]),
            positions=str(persona["positions"]),
            knowledge=str(persona["knowledge"]),
            model=model,
            created_at=clock.now(),
        )
        Invitation.create(salon=salon.id, agent=agent)
    return salon


def format_update(item: HubItem) -> str | None:
    """One printed line for what matters to a reader; None for the rest."""
    if isinstance(item, Toast):
        return f"[{item.level}] {item.text}"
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
    if item.kind == "hand":
        return f"    {payload['agent_name']} raised a hand" if payload["raised"] else None
    if item.kind == "salon_state":
        return f"Salon {payload['state']}."
    return None


async def run_demo(
    args: argparse.Namespace,
    client: ModelClient,
    clock: Clock,
    rng: random.Random,
    out: TextIO,
) -> None:
    salon = create_demo_salon(args.model, args.topic, args.cap, rng, clock)
    hub = Hub()
    queue = hub.subscribe()
    members = [member.agent for member in cast(salon.id) if not member.snoozed]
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
        deps = EngineDeps(hub=hub, clock=clock, client=client, director=RulesDirector(rng))
        await SalonEngine(salon.id, deps).run(max_beats=args.beats)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        while not queue.empty():
            line = format_update(queue.get_nowait())
            if line is not None:
                print(line, file=out, flush=True)
    print(file=out)
    print(f"Tokens used: {salon_tokens(salon.id)} of {args.cap}", file=out)
    for agent in members:
        print(f"    {agent.name}: {agent_tokens(salon.id, agent.id)}", file=out)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("causeurs").setLevel(logging.INFO)
    try:
        settings = load_settings(os.environ)
    except SettingsError as error:
        print(f"causeurs demo: {error}", file=sys.stderr)
        return 2
    init_db(":memory:")
    client = OpenAIModelClient(settings.model_base_url, settings.model_api_key)
    try:
        asyncio.run(run_demo(args, client, SystemClock(), random.Random(), sys.stdout))
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
