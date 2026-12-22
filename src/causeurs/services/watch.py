"""Following a running salon: what a browser missed, then everything as it happens."""

import asyncio
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager

from causeurs.clock import Clock
from causeurs.hub import Hub, HubItem, SalonUpdate, Toast
from causeurs.store import salon as salon_store


class Watch:
    """One browser's view of one salon: every salon event once, in order, then live."""

    def __init__(
        self, salon_id: int, queue: asyncio.Queue[HubItem], after: int, clock: Clock
    ) -> None:
        self._salon_id = salon_id
        self._queue = queue
        self._last = after
        self._clock = clock
        self._missed = deque(
            SalonUpdate(salon_id, event.seq, event.kind.value, dict(event.data))
            for event in salon_store.events_from(salon_id, after + 1)
        )

    async def next(self) -> HubItem:
        """The next item of this salon, or a toast; waits until there is one."""
        while True:
            item = self._missed.popleft() if self._missed else await self._queue.get()
            if isinstance(item, Toast):
                return item
            if item.salon_id != self._salon_id:
                continue
            if isinstance(item, SalonUpdate):
                if item.seq <= self._last:
                    continue
                self._last = item.seq
            return item

    async def next_within(self, seconds: float) -> HubItem | None:
        """The next item, or None when that many seconds pass without one."""
        item = asyncio.create_task(self.next())
        quiet = asyncio.create_task(self._clock.sleep(seconds))
        try:
            await asyncio.wait({item, quiet}, return_when=asyncio.FIRST_COMPLETED)
            if item.done():
                return item.result()
            return None
        finally:
            item.cancel()
            quiet.cancel()


@contextmanager
def watching(hub: Hub, clock: Clock, salon_id: int, after: int) -> Iterator[Watch]:
    """Subscribe first, then read what was missed, so nothing falls between the two."""
    queue = hub.subscribe()
    try:
        yield Watch(salon_id, queue, after, clock)
    finally:
        hub.unsubscribe(queue)
