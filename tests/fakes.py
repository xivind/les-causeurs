"""Fakes for tests: a clock that moves only when slept, a scripted model client, directors."""

import asyncio
from datetime import UTC, datetime, timedelta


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
