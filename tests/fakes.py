"""Fakes for tests: a clock that moves only when slept, a scripted model client, directors."""

import asyncio
import json
from collections import deque
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.hub import Hub, HubItem
from causeurs.rules.floor import FloorView


class FakeClock:
    """Starts at 2026-12-05 00:00 UTC; sleep() advances it at once and records the seconds."""

    def __init__(self, start: datetime = datetime(2026, 12, 5, tzinfo=UTC)) -> None:
        self._now = start
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self._now += timedelta(seconds=seconds)
        await asyncio.sleep(0)


class FakeModelClient:
    """Returns the scripted items in order (a str is the reply text, a ChatResult is returned
    as it is, an exception is raised), then a default reply {"message": "Line <n>"}, n counting
    every call from 1.
    Each call yields to the event loop a few times, so concurrent calls overlap."""

    def __init__(
        self,
        script: Iterable[str | ChatResult | Exception] = (),
        *,
        prompt_tokens: int = 100,
        completion_tokens: int = 20,
        cached_tokens: int = 0,
    ) -> None:
        self._script: deque[str | ChatResult | Exception] = deque(script)
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
        self._cached_tokens = cached_tokens
        self.requests: list[ChatRequest] = []
        self.in_flight = 0
        self.max_in_flight = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.requests.append(request)
        number = len(self.requests)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            for _ in range(3):
                await asyncio.sleep(0)
            item = (
                self._script.popleft()
                if self._script
                else json.dumps({"message": f"Line {number}"})
            )
            if isinstance(item, Exception):
                raise item
            if isinstance(item, ChatResult):
                return item
            return ChatResult(
                item, self._prompt_tokens, self._completion_tokens, self._cached_tokens
            )
        finally:
            self.in_flight -= 1


class ScriptedDirector:
    """Returns the scripted picks in order, then nobody."""

    def __init__(self, picks: Iterable[list[int]]) -> None:
        self._picks = deque(picks)
        self.views: list[FloorView] = []

    def pick(self, view: FloorView) -> list[int]:
        self.views.append(view)
        return self._picks.popleft() if self._picks else []


class EveryoneDirector:
    """Gives the floor to every candidate at once (to test the ceiling)."""

    def pick(self, view: FloorView) -> list[int]:
        return [candidate.agent_id for candidate in view.candidates]


class RecordingHub(Hub):
    """A hub that also keeps everything published, in order."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[HubItem] = []

    def publish(self, item: HubItem) -> None:
        self.published.append(item)
        super().publish(item)
