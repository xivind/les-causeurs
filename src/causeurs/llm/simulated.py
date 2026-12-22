"""A stand-in model: replies are made-up lines, reports are drawn from listener options."""

import json
import random
import re
from collections.abc import Sequence
from dataclasses import dataclass

from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.texts.guard import GUARD_HEAD
from causeurs.texts.simulate import OUTBURST_TEXT

RELEVANCE_MIN = 0
RELEVANCE_MAX = 10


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
            return ChatResult(json.dumps({"message": f"{OUTBURST_TEXT}{self.outbursts}"}), 0, 0)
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
        level = self._levels[name]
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
