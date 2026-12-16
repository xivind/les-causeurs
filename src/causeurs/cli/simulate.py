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
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, fields, replace
from itertools import pairwise
from typing import TextIO

from causeurs.catalog.records import SalonSettings
from causeurs.engine import EngineOptions
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, AuthorKind, Mode, Phase, Problem
from causeurs.facts.records import AgentFacts, AgentProfile, MessageFacts, SalonStateFacts
from causeurs.hub import StatusUpdate
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings
from causeurs.rules.engagement import EngagementSettings
from causeurs.texts.guard import GUARD_HEAD
from causeurs.wiring import SystemClock, build_in_memory

UNLIMITED = 10**12
DEFAULT_RELEVANCE = 5
RELEVANCE_MIN = 0
RELEVANCE_MAX = 10
OUTBURST_TEXT = "Outburst "
LISTENER_DEFAULTS: dict[str, float] = {
    "challenge": 0.8,
    "servile": 0.0,
    "disagree": 0.65,
    "neither": 0.25,
    "moved": 0.0,
    "forks": 0.25,
    "repeats": 0.0,
    "ignores": 0.0,
    "sharp": 0.1,
    "personal": 0.0,
}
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
    servile_chance: float
    disagree_chance: float
    neither_chance: float
    moved_chance: float
    forks_chance: float
    repeats_chance: float
    ignores_chance: float
    sharp_chance: float
    personal_chance: float


def _choose(draw: float, chances: Sequence[tuple[str, float]], rest: str) -> str:
    """The first name whose chance covers the draw, taken in order; the rest if none does."""
    for name, chance in chances:
        if draw < chance:
            return name
        draw -= chance
    return rest


@dataclass(frozen=True)
class SpeakerOptions:
    """How the stand-in speakers act: raise a hand, mention others."""

    hand_chance: float
    mention_chance: float
    mention_names: int


class SimulatedModelClient:
    """Stands in for the model: every reply is a line, sometimes with a raised hand or a mention.
    A listen request gets one report per message heard, drawn from the agent's relevance level."""

    def __init__(
        self,
        names: Sequence[str],
        rng: random.Random,
        speakers: SpeakerOptions,
        listeners: ListenerOptions,
    ) -> None:
        self._names = list(names)
        self._levels = dict(zip(names, listeners.levels, strict=True))
        self._rng = rng
        self._speakers = speakers
        self._listeners = listeners
        self.calls = 0
        self.listen_calls = 0
        self.outbursts = 0

    async def models(self) -> list[str]:
        """No endpoint to ask: the simulation offers no models."""
        return []

    async def chat(self, request: ChatRequest) -> ChatResult:
        if request.messages[0].content.startswith(GUARD_HEAD):
            return ChatResult('{"verdict": "pass"}', 0, 0)
        if request.messages[2:3] and "You are listening, " in request.messages[2].content:
            return self._listen(request)
        if request.messages[2:3] and "provoked you, " in request.messages[2].content:
            self.outbursts += 1
            return ChatResult(json.dumps({"message": f"Outburst {self.outbursts}"}), 0, 0)
        self.calls += 1
        reply: dict[str, object] = {"message": f"Line {self.calls}"}
        if self._rng.random() < self._speakers.hand_chance:
            reply["hand"] = "up"
        if self._rng.random() < self._speakers.mention_chance:
            reply["mentions"] = self._rng.sample(self._names, self._speakers.mention_names)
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
            stance = _choose(
                self._rng.random(),
                (("disagree", listeners.disagree_chance), ("neither", listeners.neither_chance)),
                "agree",
            )
            challenge = (
                listeners.servile_chance if stance == "agree" else listeners.challenge_chance
            )
            challenged = self._rng.random() < challenge
            thread = _choose(
                self._rng.random(),
                (
                    ("forks", listeners.forks_chance),
                    ("repeats", listeners.repeats_chance),
                    ("ignores", listeners.ignores_chance),
                ),
                "answers",
            )
            tone = _choose(
                self._rng.random(),
                (("sharp", listeners.sharp_chance), ("personal", listeners.personal_chance)),
                "calm",
            )
            reports.append(
                {
                    "message": seq,
                    "relevance": relevance,
                    "challenged": challenged,
                    "stance": stance,
                    "thread": thread,
                    "moved": self._rng.random() < listeners.moved_chance,
                    "tone": tone,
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
class ArcCounts:
    """The salon's arc: messages per phase, episodes per problem, remarks per problem."""

    phases: dict[Phase, int]
    episodes: dict[Problem, int]
    remarks: dict[Problem | None, int]


@dataclass(frozen=True)
class SimulationResult:
    agents: list[AgentFacts]
    floor: FloorStats
    listen_calls: int
    dozes: int
    sharpened: int
    interjections: int
    outbursts: int
    named_spoke_next: tuple[int, int]
    arc: ArcCounts


def arc_counts(states: Sequence[SalonStateFacts], remarks: Sequence[Problem | None]) -> ArcCounts:
    """Count the messages per phase, the episodes as each began, and the remarks."""
    phases = dict.fromkeys(Phase, 0)
    episodes = dict.fromkeys(Problem, 0)
    counts: dict[Problem | None, int] = dict.fromkeys(Problem, 0)
    counts[None] = 0
    for state in states:
        phases[state.phase] += 1
        for episode in state.episodes:
            if episode.held == 1:
                episodes[episode.problem] += 1
    for remark in remarks:
        counts[remark] += 1
    return ArcCounts(phases, episodes, counts)


def floor_beats(messages: Sequence[MessageFacts]) -> dict[int, list[int]]:
    """The author ids of each beat's floor turns: no remark, no outburst, no Chair."""
    beats: dict[int, list[int]] = {}
    for message in messages:
        if (
            message.author_kind is AuthorKind.AGENT
            and message.author_id is not None
            and not message.text.startswith(OUTBURST_TEXT)
        ):
            beats.setdefault(message.beat, []).append(message.author_id)
    return beats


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


def named_next(messages: Sequence[MessageFacts], beats: int) -> tuple[int, int]:
    """Among beats that name someone else, how many see a named agent speak in the next beat."""
    floor = [message for message in messages if not message.text.startswith(OUTBURST_TEXT)]
    by_beat: dict[int, list[MessageFacts]] = {}
    for message in floor:
        by_beat.setdefault(message.beat, []).append(message)
    with_mentions = 0
    hits = 0
    for beat in range(1, beats):
        named = {
            agent_id
            for message in by_beat.get(beat, [])
            for agent_id in message.mention_ids
            if agent_id != message.author_id
        }
        if not named:
            continue
        with_mentions += 1
        if any(message.author_id in named for message in by_beat.get(beat + 1, [])):
            hits += 1
    return hits, with_mentions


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
    parser.add_argument("--mention-names", type=int, default=1, help="names per mention")
    parser.add_argument("--politeness", default="5", help="one value per agent, 0-10")
    parser.add_argument("--contrarianism", default="5", help="one value per agent, 0-10")
    parser.add_argument(
        "--relevances",
        default=str(DEFAULT_RELEVANCE),
        help="one level per agent, 0-10; a single value applies to every agent",
    )
    parser.add_argument("--relevance-noise", type=int, default=3)
    for key, chance in LISTENER_DEFAULTS.items():
        parser.add_argument(f"--{key}-chance", type=float, default=chance, help="per report, 0-1")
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


def agent_values(args: argparse.Namespace, values: str) -> tuple[int, ...]:
    """One value per agent; a single value is used for every agent."""
    count = len(args.intensities.split(","))
    parsed = tuple(int(value) for value in str(values).split(","))
    if len(parsed) == 1:
        return parsed * count
    return parsed


def relevance_levels(args: argparse.Namespace) -> tuple[int, ...]:
    return agent_values(args, args.relevances)


def listener_options(args: argparse.Namespace) -> ListenerOptions:
    """The stand-in listeners' options, filled from the arguments."""
    return ListenerOptions(
        relevance_levels(args),
        args.relevance_noise,
        args.challenge_chance,
        args.servile_chance,
        args.disagree_chance,
        args.neither_chance,
        args.moved_chance,
        args.forks_chance,
        args.repeats_chance,
        args.ignores_chance,
        args.sharp_chance,
        args.personal_chance,
    )


async def run_simulation(args: argparse.Namespace) -> SimulationResult:
    """Run a salon against the stand-in model; caps are unlimited and nobody rests between beats."""
    names = [f"Agent {index}" for index, _ in enumerate(args.intensities.split(","), start=1)]
    speakers = SpeakerOptions(args.hand_chance, args.mention_chance, args.mention_names)
    client = SimulatedModelClient(
        names, random.Random(args.seed + 1), speakers, listener_options(args)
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
    politeness = agent_values(args, args.politeness)
    contrarianism = agent_values(args, args.contrarianism)
    agents = [
        parts.agents.create(
            f"Agent {index}",
            "simulated",
            profile=AgentProfile(
                intensity=int(intensity),
                politeness=politeness[index - 1],
                contrarianism=contrarianism[index - 1],
            ),
            token_cap=UNLIMITED,
        )
        for index, intensity in enumerate(args.intensities.split(","), start=1)
    ]
    salon = parts.salons.create_salon(
        "Simulation",
        Mode(args.mode),
        [agent.id for agent in agents],
        settings=SalonSettings(token_cap=UNLIMITED, max_agents=len(agents)),
    )
    await parts.salons.start(salon.id, attended=False, max_beats=args.beats)
    await parts.salons.wait()
    dozes = 0
    sharpened = 0
    interjections = 0
    while not queue.empty():
        item = queue.get_nowait()
        if not isinstance(item, StatusUpdate):
            continue
        if item.kind == "interjected":
            interjections += 1
        elif item.kind != "agent_state":
            continue
        elif item.payload["state"] == AgentState.DOZING.value:
            dozes += 1
        elif item.payload["state"] == AgentState.SHARPENING_EARS.value:
            sharpened += 1
    stored = parts.salons.messages(salon.id)
    beats = floor_beats(stored)
    return SimulationResult(
        agents,
        floor_stats(beats, [agent.id for agent in agents], args.beats),
        client.listen_calls,
        dozes,
        sharpened,
        interjections,
        client.outbursts,
        named_next(stored, args.beats),
        arc_counts(parts.salons.states(salon.id), parts.salons.remarks(salon.id)),
    )


def _arc_names(counts: Iterable[tuple[Phase | Problem | None, int]]) -> str:
    """Each count by its name, a problem's underscores as spaces, None as the midpoint."""
    return ", ".join(
        f"{'midpoint' if key is None else key.value.replace('_', ' ')} {count}"
        for key, count in counts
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
    chances = ", ".join(
        f"{key}-chance {getattr(args, f'{key}_chance')}" for key in LISTENER_DEFAULTS
    )
    lines.append(
        f"Listeners: relevances {','.join(str(level) for level in listeners.levels)}, "
        f"relevance-noise {listeners.noise}, {chances}"
    )
    politeness = ",".join(str(value) for value in agent_values(args, args.politeness))
    contrarianism = ",".join(str(value) for value in agent_values(args, args.contrarianism))
    lines.append(
        f"Agents: politeness {politeness}, contrarianism {contrarianism}, "
        f"mention-names {args.mention_names}"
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
    lines.append(f"Sharpened ears: {result.sharpened} times")
    lines.append(f"Interjections: {result.interjections}")
    lines.append(f"Outbursts: {result.outbursts}")
    hits, beats = result.named_spoke_next
    if beats:
        lines.append(f"Named spoke next: {hits} of {beats} beats with a mention")
    else:
        lines.append("Named spoke next: no mentions")
    lines.append(f"Phases: {_arc_names(result.arc.phases.items())}")
    lines.append(f"Episodes: {_arc_names(result.arc.episodes.items())}")
    lines.append(f"Remarks: {_arc_names(result.arc.remarks.items())}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    result = asyncio.run(run_simulation(args))
    print(format_report(args, result), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
