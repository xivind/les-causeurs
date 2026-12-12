"""Try Director settings without spending tokens: a salon against a stand-in model, then
figures on how the floor was shared.

Run with ./causeurs.sh simulate [--beats N] [--intensities 1,4,7,10] [--jitter 0.5] ...
Every field of DirectorSettings is an option of the same name (with dashes).
"""

import argparse
import asyncio
import json
import random
import sys
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from itertools import pairwise
from typing import TextIO

from causeurs.clock import SystemClock
from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import Mode, SalonState
from causeurs.hub import Hub
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings
from causeurs.rules.floor import RulesDirector
from causeurs.store import init_db
from causeurs.store.agents import Agent
from causeurs.store.salon import Invitation, Message, create_salon

UNLIMITED = 10**12
MODE_NAMES = {Mode.FREE_FLOOR: "free floor", Mode.TOWN_HALL: "town hall"}


class SimulatedModelClient:
    """Stands in for the model: every reply is a line, sometimes with a raised hand or a mention."""

    def __init__(
        self, names: Sequence[str], rng: random.Random, hand_chance: float, mention_chance: float
    ) -> None:
        self._names = list(names)
        self._rng = rng
        self._hand_chance = hand_chance
        self._mention_chance = mention_chance
        self.calls = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.calls += 1
        reply: dict[str, object] = {"message": f"Line {self.calls}"}
        if self._rng.random() < self._hand_chance:
            reply["hand"] = "up"
        if self._rng.random() < self._mention_chance:
            reply["mentions"] = [self._rng.choice(self._names)]
        return ChatResult(json.dumps(reply), 100, 20)


@dataclass(frozen=True)
class FloorStats:
    messages: dict[int, int]
    bursts: int
    longest_silence: int
    longest_silence_agent: int
    repeats: int
    ratio: float | None


def floor_stats(beats: dict[int, list[int]], agent_ids: Sequence[int], total: int) -> FloorStats:
    """beats maps a beat number (1..total) to the ids of the agents who spoke in it."""
    messages = dict.fromkeys(agent_ids, 0)
    for speakers in beats.values():
        for agent_id in speakers:
            messages[agent_id] = messages.get(agent_id, 0) + 1
    bursts = sum(1 for speakers in beats.values() if len(speakers) > 1)
    repeats = sum(
        len(set(beats.get(beat, [])) & set(beats.get(beat - 1, []))) for beat in range(2, total + 1)
    )
    longest_silence = -1
    longest_silence_agent = agent_ids[0]
    for agent_id in agent_ids:
        stops = [
            0,
            *(beat for beat in range(1, total + 1) if agent_id in beats.get(beat, [])),
            total + 1,
        ]
        silence = max(b - a - 1 for a, b in pairwise(stops))
        if silence > longest_silence:
            longest_silence = silence
            longest_silence_agent = agent_id
    counts = list(messages.values())
    ratio = None if min(counts) == 0 else max(counts) / min(counts)
    return FloorStats(
        messages=messages,
        bursts=bursts,
        longest_silence=longest_silence,
        longest_silence_agent=longest_silence_agent,
        repeats=repeats,
        ratio=ratio,
    )


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="causeurs.sh simulate", description="Try Director settings without tokens."
    )
    parser.add_argument("--beats", type=int, default=100)
    parser.add_argument("--intensities", default="1,4,7,10", help="one agent per value, 0-10")
    parser.add_argument("--mode", choices=["free_floor", "town_hall"], default="free_floor")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--hand-chance", type=float, default=0.0, help="per reply, 0-1")
    parser.add_argument("--mention-chance", type=float, default=0.0, help="per reply, 0-1")
    for field in fields(DirectorSettings):
        default = field.default
        assert isinstance(default, int | float)
        parser.add_argument(
            f"--{field.name.replace('_', '-')}", type=type(default), default=default
        )
    return parser.parse_args(argv)


def settings_from_args(args: argparse.Namespace) -> DirectorSettings:
    return DirectorSettings(**{f.name: getattr(args, f.name) for f in fields(DirectorSettings)})


async def run_simulation(args: argparse.Namespace) -> tuple[list[Agent], FloorStats]:
    """Needs an initialised database. Caps are unlimited and nobody rests between beats."""
    clock = SystemClock()
    salon = create_salon(
        "Simulation",
        Mode(args.mode),
        SalonState.RUNNING_UNATTENDED,
        UNLIMITED,
        clock.now(),
    )
    agents = []
    for index, intensity in enumerate(args.intensities.split(","), start=1):
        agent = Agent.create(
            name=f"Agent {index}",
            model="simulated",
            intensity=int(intensity),
            token_cap=UNLIMITED,
            created_at=clock.now(),
        )
        Invitation.create(salon=salon.id, agent=agent)
        agents.append(agent)
    client = SimulatedModelClient(
        [agent.name for agent in agents],
        random.Random(args.seed + 1),
        args.hand_chance,
        args.mention_chance,
    )
    settings = settings_from_args(args)
    presets = {mode: replace(preset, director=settings) for mode, preset in PRESETS.items()}
    director = RulesDirector(random.Random(args.seed))
    engine = SalonEngine(
        salon.id,
        EngineDeps(hub=Hub(), clock=clock, client=client, director=director),
        EngineOptions(rest_seconds=0, presets=presets),
    )
    await engine.run(max_beats=args.beats)
    beats: dict[int, list[int]] = {}
    for message in Message.select().where(Message.salon == salon.id).order_by(Message.seq):
        if message.author is not None:
            beats.setdefault(message.beat, []).append(message.author.id)
    return agents, floor_stats(beats, [agent.id for agent in agents], args.beats)


def format_report(args: argparse.Namespace, agents: Sequence[Agent], stats: FloorStats) -> str:
    settings = settings_from_args(args)
    lines = [f"Simulated {args.beats} beats, {MODE_NAMES[Mode(args.mode)]}, seed {args.seed}"]
    director = ", ".join(
        f"{field.name.replace('_', '-')} {getattr(settings, field.name)}"
        for field in fields(DirectorSettings)
    )
    lines.append(f"Director: {director}")
    lines.append("")
    lines.append("Agent      Intensity  Messages")
    for agent in agents:
        lines.append(f"{agent.name:<10} {agent.intensity:>9}  {stats.messages[agent.id]:>8}")
    lines.append("")
    percent = round(100 * stats.bursts / args.beats) if args.beats else 0
    lines.append(f"Bursts: {stats.bursts} of {args.beats} beats ({percent}%)")
    name = next(agent.name for agent in agents if agent.id == stats.longest_silence_agent)
    lines.append(f"Longest silence: {stats.longest_silence} beats ({name})")
    lines.append(f"Spoke in two beats running: {stats.repeats} times")
    if stats.ratio is None:
        lines.append("Busiest to quietest: someone never spoke")
    else:
        lines.append(f"Busiest to quietest: {stats.ratio:.2f}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    init_db(":memory:")
    agents, stats = asyncio.run(run_simulation(args))
    print(format_report(args, agents, stats), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
