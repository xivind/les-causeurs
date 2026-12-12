"""Builders for test data. Import with `from factories import ...`."""

from datetime import UTC, datetime
from typing import Any

from causeurs.facts.enums import SalonState
from causeurs.models import Agent, Invitation, Salon

T0 = datetime(2026, 12, 5, tzinfo=UTC)


def make_agent(name: str = "Sally Fisher", **fields: Any) -> Agent:
    values: dict[str, Any] = {"role": "semiotician", "model": "test-model", "created_at": T0}
    values.update(fields)
    return Agent.create(name=name, **values)


def make_salon(*agents: Agent, **fields: Any) -> Salon:
    """A running salon with the given agents invited."""
    values: dict[str, Any] = {
        "topic": "The triangle of meaning",
        "state": SalonState.RUNNING.value,
        "created_at": T0,
    }
    values.update(fields)
    salon = Salon.create(**values)
    for agent in agents:
        Invitation.create(salon=salon, agent=agent)
    return salon
