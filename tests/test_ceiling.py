"""The ceiling on calls in flight: a freed slot goes to speaking before listening."""

import asyncio
from collections.abc import Coroutine
from typing import Any, Protocol

import pytest

from causeurs.engine.ceiling import CallPriority, PriorityCeiling


async def waiting(ceiling: PriorityCeiling, count: int) -> None:
    """Yield until exactly count calls wait for a slot."""
    for _ in range(100):
        if len(ceiling._waiting) == count:  # the queue is what the test checks
            return
        await asyncio.sleep(0)
    raise AssertionError(f"{count} waiters expected, found {len(ceiling._waiting)}")


class Caller(Protocol):
    def __call__(
        self, priority: CallPriority, name: str, inside: asyncio.Event | None = None
    ) -> Coroutine[Any, Any, None]: ...


def caller(ceiling: PriorityCeiling, order: list[str], release: asyncio.Event) -> Caller:
    async def call(priority: CallPriority, name: str, inside: asyncio.Event | None = None) -> None:
        async with ceiling.slot(priority):
            order.append(name)
            if inside is not None:
                inside.set()
            await release.wait()

    return call


async def test_a_freed_slot_goes_to_speaking_first() -> None:
    ceiling = PriorityCeiling(1)
    order: list[str] = []
    release = asyncio.Event()
    inside = asyncio.Event()

    call = caller(ceiling, order, release)
    first = asyncio.create_task(call(CallPriority.LISTENING, "first", inside))
    await inside.wait()
    a = asyncio.create_task(call(CallPriority.LISTENING, "a"))
    await waiting(ceiling, 1)
    b = asyncio.create_task(call(CallPriority.LISTENING, "b"))
    await waiting(ceiling, 2)
    c = asyncio.create_task(call(CallPriority.SPEAKING, "c"))
    await waiting(ceiling, 3)

    release.set()
    await asyncio.gather(first, a, b, c)

    assert order == ["first", "c", "a", "b"]


async def test_first_come_first_served_within_a_priority() -> None:
    ceiling = PriorityCeiling(1)
    order: list[str] = []
    release = asyncio.Event()
    inside = asyncio.Event()

    call = caller(ceiling, order, release)
    first = asyncio.create_task(call(CallPriority.LISTENING, "first", inside))
    await inside.wait()
    a = asyncio.create_task(call(CallPriority.LISTENING, "a"))
    await waiting(ceiling, 1)
    b = asyncio.create_task(call(CallPriority.LISTENING, "b"))
    await waiting(ceiling, 2)
    c = asyncio.create_task(call(CallPriority.LISTENING, "c"))
    await waiting(ceiling, 3)

    release.set()
    await asyncio.gather(first, a, b, c)

    assert order == ["first", "a", "b", "c"]


async def test_the_limit_is_never_exceeded() -> None:
    ceiling = PriorityCeiling(2)
    inside = 0
    most = 0
    ran: list[str] = []

    async def one(name: str, priority: CallPriority) -> None:
        nonlocal inside, most
        async with ceiling.slot(priority):
            inside += 1
            most = max(most, inside)
            await asyncio.sleep(0)
            ran.append(name)
            inside -= 1

    calls = [
        one(
            f"call {number}",
            CallPriority.SPEAKING if number % 2 else CallPriority.LISTENING,
        )
        for number in range(10)
    ]
    await asyncio.gather(*calls)

    assert most <= 2
    assert sorted(ran) == sorted(f"call {number}" for number in range(10))


async def test_a_cancelled_waiter_takes_no_slot() -> None:
    ceiling = PriorityCeiling(1)
    order: list[str] = []
    release = asyncio.Event()
    inside = asyncio.Event()

    call = caller(ceiling, order, release)
    first = asyncio.create_task(call(CallPriority.LISTENING, "first", inside))
    await inside.wait()
    a = asyncio.create_task(call(CallPriority.LISTENING, "a"))
    await waiting(ceiling, 1)
    b = asyncio.create_task(call(CallPriority.LISTENING, "b"))
    await waiting(ceiling, 2)

    a.cancel()
    with pytest.raises(asyncio.CancelledError):
        await a
    release.set()
    await asyncio.gather(first, b)

    assert order == ["first", "b"]

    d = asyncio.create_task(call(CallPriority.LISTENING, "d"))
    await asyncio.wait_for(d, timeout=1)

    assert order == ["first", "b", "d"]
