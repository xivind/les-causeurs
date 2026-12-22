"""Following a running salon: what was missed, then what happens."""

import asyncio

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.facts.enums import SalonChange
from causeurs.hub import Hub, HubItem, SalonUpdate, StatusUpdate, Toast
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.services.watch import Watch, watching
from causeurs.store.salon import Salon, add_salon_change


class CountingHub(Hub):
    """A hub that knows how many are subscribed."""

    def __init__(self) -> None:
        super().__init__()
        self.subscribed = 0

    def subscribe(self) -> asyncio.Queue[HubItem]:
        self.subscribed += 1
        return super().subscribe()

    def unsubscribe(self, queue: asyncio.Queue[HubItem]) -> None:
        self.subscribed -= 1
        super().unsubscribe(queue)


def change(salon: Salon, value: str) -> SalonUpdate:
    """Store a topic change and return it as it would be published."""
    event = add_salon_change(salon.id, SalonChange.TOPIC, value, T0)
    return SalonUpdate(salon.id, event.seq, event.kind.value, dict(event.data))


def salon_service(hub: Hub) -> SalonService:
    return SalonService(hub, FakeClock(), FakeModelClient(), ScriptedDirector([]))


async def next_item(watcher: Watch) -> HubItem:
    return await asyncio.wait_for(watcher.next(), timeout=1)


async def test_what_was_missed_comes_first_and_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    hub = CountingHub()
    change(salon, "one")
    second = change(salon, "two")
    third = change(salon, "three")

    with watching(hub, FakeClock(), salon.id, after=1) as watcher:
        hub.publish(third)
        fourth = change(salon, "four")
        hub.publish(fourth)

        assert [await next_item(watcher) for _ in range(3)] == [second, third, fourth]


async def test_an_event_stored_while_connecting_is_not_lost(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)

    class StoringHub(CountingHub):
        """Stores and publishes an event just before somebody's queue is there."""

        def subscribe(self) -> asyncio.Queue[HubItem]:
            self.publish(change(salon, "just now"))
            return super().subscribe()

    hub = StoringHub()
    with watching(hub, FakeClock(), salon.id, after=0) as watcher:
        first = await next_item(watcher)

        assert isinstance(first, SalonUpdate)
        assert first.payload["value"] == "just now"
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(watcher.next(), timeout=0.01)


async def test_only_this_salon_and_toasts_come_through(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon, other = make_salon(sally), make_salon(tom)
    hub = CountingHub()

    with watching(hub, FakeClock(), salon.id, after=0) as watcher:
        hub.publish(change(other, "elsewhere"))
        hub.publish(StatusUpdate(other.id, "agent_state", {"agent_id": tom.id}))
        floor = StatusUpdate(salon.id, "floor", {"agent_id": sally.id})
        toast = Toast("success", "Saved.")
        hub.publish(floor)
        hub.publish(toast)

        assert [await next_item(watcher), await next_item(watcher)] == [floor, toast]


async def test_a_quiet_while_is_the_clocks(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    hub = CountingHub()
    clock = FakeClock()

    with watching(hub, clock, salon.id, after=0) as watcher:
        assert await watcher.next_within(15.0) is None
        assert clock.sleeps == [15.0]
        one = change(salon, "one")
        hub.publish(one)
        assert await watcher.next_within(15.0) == one


async def test_a_watcher_that_goes_away_leaves_no_subscriber(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    hub = CountingHub()
    salons = salon_service(hub)

    async def wait_for_item() -> None:
        with salons.watch(salon.id, after=0) as watcher:
            await watcher.next()

    task = asyncio.create_task(wait_for_item())
    await asyncio.sleep(0)
    assert hub.subscribed == 1
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert hub.subscribed == 0


def test_an_unknown_salon_cannot_be_watched(db: SqliteDatabase) -> None:
    hub = CountingHub()
    salons = salon_service(hub)

    with pytest.raises(SalonNotFound):
        salons.watch(99, after=0)
    assert hub.subscribed == 0
