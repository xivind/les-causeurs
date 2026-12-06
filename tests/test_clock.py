"""The clocks."""

from datetime import UTC, datetime, timedelta

from fakes import FakeClock

from causeurs.clock import SystemClock


def test_system_clock_is_aware_utc() -> None:
    assert SystemClock().now().tzinfo == UTC


async def test_system_clock_sleeps() -> None:
    await SystemClock().sleep(0)


async def test_fake_clock_moves_only_when_slept() -> None:
    clock = FakeClock()
    start = clock.now()

    await clock.sleep(2.5)

    assert start == datetime(2026, 12, 5, tzinfo=UTC)
    assert clock.now() == start + timedelta(seconds=2.5)
    assert clock.sleeps == [2.5]
