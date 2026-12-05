"""Fakes for tests: a clock that moves only when slept, a scripted model client, directors."""

import asyncio
import json
from collections import deque
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from causeurs.model_client import ChatRequest, ChatResult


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
    """Returns the scripted items in order (a str is the reply text; an exception is raised),
    then a default reply {"message": "Line <n>"}, n counting every call from 1.
    Each call yields to the event loop a few times, so concurrent calls overlap."""

    def __init__(
        self,
        script: Iterable[str | Exception] = (),
        *,
        prompt_tokens: int = 100,
        completion_tokens: int = 20,
    ) -> None:
        self._script: deque[str | Exception] = deque(script)
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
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
            return ChatResult(item, self._prompt_tokens, self._completion_tokens)
        finally:
            self.in_flight -= 1
