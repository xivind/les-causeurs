"""The Agent table, and the functions that read and write it."""

from datetime import datetime

from peewee import CharField, FloatField, IntegerField, TextField

from causeurs.catalog.records import (
    AGENT_MAX_TOKENS,
    AGENT_TEMPERATURE,
    AGENT_TOKEN_CAP,
    AgentTech,
)
from causeurs.facts.enums import AgentKind, ReasoningEffort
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


def built_in(kind: AgentKind) -> AgentFacts:
    """The one agent of that kind; the built-ins are the Rapporteur and the auto Chair."""
    if kind is AgentKind.MEMBER:
        raise ValueError("a member is not a built-in agent")
    return agent_facts(Agent.get(Agent.kind == kind.value))


def set_model(agent_id: int, model: str) -> AgentFacts:
    """Store the agent's model."""
    Agent.update(model=model).where(Agent.id == agent_id).execute()
    return get_agent(agent_id)
