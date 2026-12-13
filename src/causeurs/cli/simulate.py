"""Try Director settings without spending tokens: a salon against a stand-in model, then
figures on how the floor was shared.

Run with ./causeurs.sh simulate [--beats N] [--intensities 1,4,7,10] [--jitter 0.5] ...
Every field of DirectorSettings and of EngagementSettings is an option of the same name (with
dashes).
"""

import argparse
import asyncio
import json
import random
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from itertools import pairwise
from typing import TextIO

from causeurs.engine import EngineOptions
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, Mode
from causeurs.facts.records import AgentFacts, AgentProfile
from causeurs.hub import StatusUpdate
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings
from causeurs.rules.engagement import EngagementSettings
from causeurs.wiring import SystemClock, build_in_memory

UNLIMITED = 10**12
DEFAULT_RELEVANCE = 5
RELEVANCE_MIN = 0
RELEVANCE_MAX = 10
SIMULATED_MODES = (Mode.BABYLON, Mode.FREE_FLOOR, Mode.TOWN_HALL, Mode.MONTAIGNE)
MODE_NAMES = {
    Mode.BABYLON: "Babylon",
    Mode.FREE_FLOOR: "free floor",
    Mode.TOWN_HALL: "town hall",
    Mode.MONTAIGNE: "Montaigne",
}


@dataclass(frozen=True)
class ListenerOptions:
    """How the stand-in listeners read each message they hear."""

    levels: tuple[int, ...]
    noise: int
    challenge_chance: float
    disagree_chance: float


class SimulatedModelClient:
    """Stands in for the model: every reply is a line, sometimes with a raised hand or a mention.
    A listen request gets one report per message heard, drawn from the agent's relevance level."""

    def __init__(
        self,
        names: Sequence[str],
        rng: random.Random,
        hand_chance: float,
        mention_chance: float,
        listeners: ListenerOptions,
    ) -> None:
        self._names = list(names)
        self._levels = dict(zip(names, listeners.levels, strict=True))
        self._rng = rng
        self._hand_chance = hand_chance
        self._mention_chance = mention_chance
        self._listeners = listeners
        self.calls = 0
        self.listen_calls = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        if request.messages[2:3] and "You are listening, " in request.messages[2].content:
            return self._listen(request)
        self.calls += 1
        reply: dict[str, object] = {"message": f"Line {self.calls}"}
        if self._rng.random() < self._hand_chance:
            reply["hand"] = "up"
        if self._rng.random() < self._mention_chance:
            reply["mentions"] = [self._rng.choice(self._names)]
        return ChatResult(json.dumps(reply), 100, 20)

    def _listen(self, request: ChatRequest) -> ChatResult:
        self.listen_calls += 1
        found = re.search(r"You are listening, (.+?)\. New: ([^.]*)\.", request.messages[2].content)
        name = found.group(1) if found else ""
        heard = re.findall(r"#(\d+)", found.group(2) if found else "")
        level = self._levels.get(name, DEFAULT_RELEVANCE)
        listeners = self._listeners
        reports = []
        for seq in (int(seq) for seq in heard):
            relevance = min(
                RELEVANCE_MAX,
                max(RELEVANCE_MIN, level + self._rng.randint(-listeners.noise, listeners.noise)),
            )
            challenged = self._rng.random() < listeners.challenge_chance
            stance = "disagree" if self._rng.random() < listeners.disagree_chance else "agree"
            reports.append(
                {
                    "message": seq,
                    "relevance": relevance,
                    "challenged": challenged,
                    "stance": stance,
                    "thread": "answers",
                    "moved": False,
                    "tone": "calm",
                }
            )
        return ChatResult(json.dumps({"reports": reports}), 0, 0)


@dataclass(frozen=True)
class FloorStats:
    messages: dict[int, int]
    bursts: int
    longest_silence: int
    longest_silence_agent: int
    repeats: int
    ratio: float | None


@dataclass(frozen=True)
class SimulationResult:
    agents: list[AgentFacts]
    floor: FloorStats
    listen_calls: int
    dozes: int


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
    early = argparse.ArgumentParser(add_help=False)
    early.add_argument("--mode", choices=SIMULATED_MODES, default=Mode.FREE_FLOOR)
    preset = PRESETS[Mode(early.parse_known_args(argv)[0].mode)].director
    parser = argparse.ArgumentParser(
        prog="causeurs.sh simulate", description="Try Director settings without tokens."
    )
    parser.add_argument("--beats", type=int, default=100)
    parser.add_argument("--intensities", default="1,4,7,10", help="one agent per value, 0-10")
    parser.add_argument("--mode", choices=SIMULATED_MODES, default=Mode.FREE_FLOOR)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--hand-chance", type=float, default=0.0, help="per reply, 0-1")
    parser.add_argument("--mention-chance", type=float, default=0.0, help="per reply, 0-1")
    parser.add_argument(
        "--relevances",
        default=str(DEFAULT_RELEVANCE),
        help="one level per agent, 0-10; a single value applies to every agent",
    )
    parser.add_argument("--relevance-noise", type=int, default=3)
    parser.add_argument("--challenge-chance", type=float, default=0.1, help="per report, 0-1")
    parser.add_argument("--disagree-chance", type=float, default=0.3, help="per report, 0-1")
    for field in fields(DirectorSettings):
        default = getattr(preset, field.name)
        assert isinstance(default, int | float)
        parser.add_argument(
            f"--{field.name.replace('_', '-')}", type=type(default), default=default
        )
    for field in fields(EngagementSettings):
        default = field.default
        assert isinstance(default, int | float)
        parser.add_argument(
            f"--{field.name.replace('_', '-')}", type=type(default), default=default
        )
    return parser.parse_args(argv)


def settings_from_args(args: argparse.Namespace) -> DirectorSettings:
    return DirectorSettings(**{f.name: getattr(args, f.name) for f in fields(DirectorSettings)})


def engagement_from_args(args: argparse.Namespace) -> EngagementSettings:
    return EngagementSettings(**{f.name: getattr(args, f.name) for f in fields(EngagementSettings)})


def relevance_levels(args: argparse.Namespace) -> tuple[int, ...]:
    """One relevance level per agent; a single value is used for every agent."""
    count = len(args.intensities.split(","))
    levels = tuple(int(value) for value in str(args.relevances).split(","))
    if len(levels) == 1:
        return levels * count
    return levels


def listener_options(args: argparse.Namespace) -> ListenerOptions:
    return ListenerOptions(
        relevance_levels(args),
        args.relevance_noise,
        args.challenge_chance,
        args.disagree_chance,
    )


async def run_simulation(args: argparse.Namespace) -> SimulationResult:
    """Run a salon against the stand-in model; caps are unlimited and nobody rests between beats."""
    names = [f"Agent {index}" for index, _ in enumerate(args.intensities.split(","), start=1)]
    client = SimulatedModelClient(
        names,
        random.Random(args.seed + 1),
        args.hand_chance,
        args.mention_chance,
        listener_options(args),
    )
    settings = settings_from_args(args)
    mode = Mode(args.mode)
    presets = dict(PRESETS)
    presets[mode] = replace(PRESETS[mode], director=settings)
    parts = build_in_memory(
        client,
        SystemClock(),
        random.Random(args.seed),
        EngineOptions(rest_seconds=0, presets=presets, engagement=engagement_from_args(args)),
    )
    queue = parts.hub.subscribe()
    agents = [
        parts.agents.create(
            f"Agent {index}",
            "simulated",
            profile=AgentProfile(intensity=int(intensity)),
            token_cap=UNLIMITED,
        )
        for index, intensity in enumerate(args.intensities.split(","), start=1)
    ]
    salon = parts.salons.create_salon(
        "Simulation", Mode(args.mode), [agent.id for agent in agents], token_cap=UNLIMITED
    )
    await parts.salons.start(salon.id, attended=False, max_beats=args.beats)
    await parts.salons.wait()
    dozes = 0
    while not queue.empty():
        item = queue.get_nowait()
        if (
            isinstance(item, StatusUpdate)
            and item.kind == "agent_state"
            and item.payload["state"] == AgentState.DOZING.value
        ):
            dozes += 1
    beats: dict[int, list[int]] = {}
    for message in parts.salons.messages(salon.id):
        if message.author_id is not None:
            beats.setdefault(message.beat, []).append(message.author_id)
    return SimulationResult(
        agents,
        floor_stats(beats, [agent.id for agent in agents], args.beats),
        client.listen_calls,
        dozes,
    )


def format_report(args: argparse.Namespace, result: SimulationResult) -> str:
    settings = settings_from_args(args)
    engagement = engagement_from_args(args)
    listeners = listener_options(args)
    stats = result.floor
    lines = [f"Simulated {args.beats} beats, {MODE_NAMES[Mode(args.mode)]}, seed {args.seed}"]
    director = ", ".join(
        f"{field.name.replace('_', '-')} {getattr(settings, field.name)}"
        for field in fields(DirectorSettings)
    )
    lines.append(f"Director: {director}")
    tuned = ", ".join(
        f"{field.name.replace('_', '-')} {getattr(engagement, field.name)}"
        for field in fields(EngagementSettings)
    )
    lines.append(f"Engagement: {tuned}")
    lines.append(
        f"Listeners: relevances {','.join(str(level) for level in listeners.levels)}, "
        f"relevance-noise {listeners.noise}, challenge-chance {listeners.challenge_chance}, "
        f"disagree-chance {listeners.disagree_chance}"
    )
    lines.append("")
    lines.append("Agent      Intensity  Messages")
    for agent in result.agents:
        lines.append(
            f"{agent.name:<10} {agent.profile.intensity:>9}  {stats.messages[agent.id]:>8}"
        )
    lines.append("")
    percent = round(100 * stats.bursts / args.beats) if args.beats else 0
    lines.append(f"Bursts: {stats.bursts} of {args.beats} beats ({percent}%)")
    name = next(agent.name for agent in result.agents if agent.id == stats.longest_silence_agent)
    lines.append(f"Longest silence: {stats.longest_silence} beats ({name})")
    lines.append(f"Spoke in two beats running: {stats.repeats} times")
    if stats.ratio is None:
        lines.append("Busiest to quietest: someone never spoke")
    else:
        lines.append(f"Busiest to quietest: {stats.ratio:.2f}")
    lines.append(f"Listen calls: {result.listen_calls}")
    lines.append(f"Dozed off: {result.dozes} times")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    result = asyncio.run(run_simulation(args))
    print(format_report(args, result), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
