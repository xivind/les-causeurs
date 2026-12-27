"""Builders for test data. Import with `from factories import ...`."""

import json
from datetime import UTC, datetime
from typing import Any

from causeurs.catalog.blueprint import blueprint_of, blueprint_values
from causeurs.facts.enums import AgentKind, ChangeAuthor, ChangeKind, Mode, SalonState
from causeurs.facts.records import AgentFacts, CastMember
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.evolution import AgentChange
from causeurs.store.salon import Invitation, Report, Salon, SalonNumber, cast

T0 = datetime(2026, 12, 5, tzinfo=UTC)


def make_agent(name: str = "Sally Fisher", **fields: Any) -> Agent:
    values: dict[str, Any] = {"role": "semiotician", "model": "test-model", "created_at": T0}
    values.update(fields)
    agent = Agent.create(name=name, **values)
    if agent.kind == AgentKind.MEMBER.value:
        snapshot = blueprint_values(blueprint_of(agent_facts(agent)))
        AgentChange.create(
            agent=agent,
            kind=ChangeKind.CREATED.value,
            field="",
            before=None,
            after=None,
            snapshot=json.dumps(snapshot, ensure_ascii=False),
            author=ChangeAuthor.YOU.value,
            salon=None,
            reason="",
            created_at=T0,
            moved_by_seq=None,
            moved_by="",
        )
    return agent


def make_member(name: str = "Sally Fisher", **fields: Any) -> AgentFacts:
    return agent_facts(make_agent(name, **fields))


def make_salon(*agents: Agent, **fields: Any) -> Salon:
    """A running salon with the given agents invited."""
    values: dict[str, Any] = {
        "topic": "The triangle of meaning",
        "state": SalonState.RUNNING.value,
        "created_at": T0,
    }
    values.update(fields)
    values.setdefault("stretch_topic", values["topic"])
    values.setdefault("stretch_mode", values.get("mode", Mode.FREE_FLOOR.value))
    values.setdefault("stretch_chair_present", values["state"] == SalonState.RUNNING.value)
    values.setdefault("stretch_cast", json.dumps([agent.id for agent in agents]))
    salon = Salon.create(**values)
    SalonNumber.update(last=salon.id).execute()
    for agent in agents:
        Invitation.create(salon=salon, agent=agent)
    return salon


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


def report_keys() -> set[tuple[int, int]]:
    return {(report.message_seq, report.agent.id) for report in Report.select()}
