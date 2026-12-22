"""The Agent table, and the functions that read and write it."""

from collections.abc import Collection, Iterable
from datetime import datetime
from typing import cast

from peewee import CharField, FloatField, IntegerField, TextField, fn

from causeurs.catalog.records import (
    AGENT_MAX_TOKENS,
    AGENT_TEMPERATURE,
    AGENT_TOKEN_CAP,
    AgentTech,
)
from causeurs.facts.enums import AgentKind, Hue, ReasoningEffort
from causeurs.facts.records import AgentFacts, AgentProfile
from causeurs.store.db import BaseModel, UtcDateTimeField


class Agent(BaseModel):
    name = CharField()
    role = CharField(default="")
    company = CharField(default="")
    politeness = IntegerField(default=5)
    intensity = IntegerField(default=5)
    verbosity = IntegerField(default=5)
    curiosity = IntegerField(default=5)
    contrarianism = IntegerField(default=5)
    knowledge = TextField(default="")
    positions = TextField(default="")
    model = CharField()
    temperature = FloatField(default=AGENT_TEMPERATURE)
    max_tokens = IntegerField(default=AGENT_MAX_TOKENS)
    reasoning_effort = CharField(default=ReasoningEffort.MODEL_DEFAULT.value)
    token_cap = IntegerField(default=AGENT_TOKEN_CAP)
    kind = CharField(default=AgentKind.MEMBER.value)
    created_at = UtcDateTimeField()
    motivation = TextField(default="")
    assumptions = TextField(default="")
    hue = CharField(default=Hue.ROSE.value)


def agent_facts(agent: Agent) -> AgentFacts:
    """The plain record of an agent row."""
    return AgentFacts(
        id=agent.id,
        name=agent.name,
        profile=AgentProfile(
            role=agent.role,
            company=agent.company,
            politeness=agent.politeness,
            intensity=agent.intensity,
            verbosity=agent.verbosity,
            curiosity=agent.curiosity,
            contrarianism=agent.contrarianism,
            knowledge=agent.knowledge,
            positions=agent.positions,
            motivation=agent.motivation,
            assumptions=agent.assumptions,
        ),
        model=agent.model,
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
        reasoning_effort=ReasoningEffort(agent.reasoning_effort),
        token_cap=agent.token_cap,
        kind=AgentKind(agent.kind),
        hue=Hue(agent.hue),
    )


def create_agent(
    name: str,
    model: str,
    profile: AgentProfile,
    tech: AgentTech,
    now: datetime,
) -> AgentFacts:
    """Store a new agent with the given technology."""
    return agent_facts(
        Agent.create(
            name=name,
            model=model,
            role=profile.role,
            company=profile.company,
            politeness=profile.politeness,
            intensity=profile.intensity,
            verbosity=profile.verbosity,
            curiosity=profile.curiosity,
            contrarianism=profile.contrarianism,
            knowledge=profile.knowledge,
            positions=profile.positions,
            motivation=profile.motivation,
            assumptions=profile.assumptions,
            max_tokens=tech.max_tokens,
            temperature=tech.temperature,
            reasoning_effort=tech.reasoning_effort.value,
            token_cap=tech.token_cap,
            created_at=now,
        )
    )


def get_agent(agent_id: int) -> AgentFacts:
    return agent_facts(Agent.get_by_id(agent_id))


def agents_by_id(agent_ids: Collection[int]) -> dict[int, AgentFacts]:
    """Those agents, built-ins included; an id no agent has is left out."""
    if not agent_ids:
        return {}
    rows = Agent.select().where(Agent.id.in_(list(agent_ids)))
    return {row.id: agent_facts(row) for row in rows}


def built_in(kind: AgentKind) -> AgentFacts:
    """The one agent of that kind; the built-ins are the Rapporteur and the auto Chair."""
    if kind is AgentKind.MEMBER:
        raise ValueError("a member is not a built-in agent")
    return agent_facts(Agent.get(Agent.kind == kind.value))


def set_model(agent_id: int, model: str) -> AgentFacts:
    """Store the agent's model."""
    Agent.update(model=model).where(Agent.id == agent_id).execute()
    return get_agent(agent_id)


def members() -> list[AgentFacts]:
    """Every member, by name without regard to case, then id."""
    rows = (
        Agent.select()
        .where(Agent.kind == AgentKind.MEMBER.value)
        .order_by(fn.LOWER(Agent.name), Agent.id)
    )
    return [agent_facts(row) for row in rows]


def agent_names() -> dict[int, str]:
    """Every agent's id to its name, built-ins included."""
    rows = cast(Iterable[tuple[int, str]], Agent.select(Agent.id, Agent.name).tuples())
    return dict(rows)


def member_hue_counts() -> dict[Hue, int]:
    """How many members have each hue; hues no member has are left out."""
    rows = cast(
        Iterable[tuple[str, int]],
        Agent.select(Agent.hue, fn.COUNT(Agent.id))
        .where(Agent.kind == AgentKind.MEMBER.value)
        .group_by(Agent.hue)
        .tuples(),
    )
    return {Hue(hue): count for hue, count in rows}


def find_member(agent_id: int) -> AgentFacts | None:
    """The agent if it is a member, else None (no agent, or a built-in)."""
    row = Agent.get_or_none((Agent.id == agent_id) & (Agent.kind == AgentKind.MEMBER.value))
    return None if row is None else agent_facts(row)


def delete_agent(agent_id: int) -> None:
    Agent.delete().where(Agent.id == agent_id).execute()
