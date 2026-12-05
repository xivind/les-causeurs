"""The in-process hub: the engine publishes, each connected browser (later) subscribes.

Room updates (what agents see) and toasts (admin feedback) are different types and never mix.
"""

import asyncio
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class RoomUpdate:
    """A stored room event, as published."""

    salon_id: int
    seq: int
    kind: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class Toast:
    """Admin feedback for the user only; never room content."""

    level: Literal["success", "warning", "error"]
    text: str


HubItem = RoomUpdate | Toast


class Hub:
    def __init__(self) -> None:
        self._queues: list[asyncio.Queue[HubItem]] = []

    def subscribe(self) -> asyncio.Queue[HubItem]:
        queue: asyncio.Queue[HubItem] = asyncio.Queue()
        self._queues.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[HubItem]) -> None:
        self._queues.remove(queue)

    def publish(self, item: HubItem) -> None:
        for queue in self._queues:
            queue.put_nowait(item)
