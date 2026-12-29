"""The in-process hub: the engine publishes, each connected browser (later) subscribes.

Salon updates (what agents see), status updates (what the screen shows about them) and toasts
(admin feedback) are different types and never mix.
"""

import asyncio
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class SalonUpdate:
    """A stored salon event, as published."""

    salon_id: int
    seq: int
    kind: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class StatusUpdate:
    """What an agent or the salon is doing; never salon content."""

    salon_id: int
    kind: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class Toast:
    """Admin feedback for the user only; never salon content. Without a title, its level gives it
    one."""

    level: Literal["success", "warning", "error"]
    text: str
    title: str = ""


HubItem = SalonUpdate | StatusUpdate | Toast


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
