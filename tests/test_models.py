"""The database and the data models."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from factories import T0, make_agent, make_salon
from peewee import IntegrityError, SqliteDatabase

from causeurs.db import open_database
from causeurs.facts.enums import AgentState, Mode, SalonState
from causeurs.models import (
    Agent,
    Invitation,
    Message,
    Salon,
    database,
)
from causeurs.settings import Settings


def test_open_database_creates_the_file_in_wal_mode(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", model_base_url="u", model_api_key="k")

    open_database(settings)
    try:
        assert (tmp_path / "data" / "causeurs.db").exists()
        assert database.pragma("journal_mode") == "wal"
        assert database.pragma("foreign_keys") == 1
    finally:
        database.close()


def test_datetimes_round_trip_as_aware_utc(db: SqliteDatabase) -> None:
    oslo = timezone(timedelta(hours=1))
    agent = make_agent(created_at=datetime(2026, 12, 5, 1, 37, 19, tzinfo=oslo))

    stored = Agent.get_by_id(agent.id)

    assert stored.created_at == datetime(2026, 12, 5, 0, 37, 19, tzinfo=UTC)
    assert stored.created_at.tzinfo is not None


def test_naive_datetimes_are_refused(db: SqliteDatabase) -> None:
    with pytest.raises(ValueError, match="naive datetime"):
        make_agent(created_at=datetime(2026, 12, 5))  # noqa: DTZ001  # the point of the test


def test_new_records_get_the_planned_defaults(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(agent)
    invitation = Invitation.get(Invitation.salon == salon, Invitation.agent == agent)

    assert (agent.politeness, agent.intensity, agent.verbosity) == (5, 5, 5)
    assert (agent.curiosity, agent.contrarianism) == (5, 5)
    assert agent.temperature == 0.8
    assert agent.max_tokens == 600
    assert agent.reasoning_effort == ""
    assert agent.token_cap == 100_000
    fresh = Salon.create(created_at=T0)
    assert fresh.mode == Mode.FREE_FLOOR
    assert fresh.state == SalonState.PAUSED
    assert fresh.token_cap == 500_000
    assert fresh.beat == 0
    assert invitation.state == AgentState.LISTENING
    assert invitation.snoozed is False
    assert invitation.hand_raised_at is None
    assert invitation.last_picked_beat == 0


def test_message_seq_is_unique_per_salon(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(agent)
    Message.create(salon=salon, seq=1, author=agent, text="a", beat=1, created_at=T0)

    with pytest.raises(IntegrityError):
        Message.create(salon=salon, seq=1, author=agent, text="b", beat=1, created_at=T0)
