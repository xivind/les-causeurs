"""The agents' service: the stored defaults and the built-in agents."""

import random

import pytest
from fakes import FakeClock, FakeModelClient

from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import AgentKind, ReasoningEffort
from causeurs.store.agents import get_agent
from causeurs.wiring import Parts, build_in_memory


def the_parts() -> Parts:
    return build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))


def test_a_new_agent_copies_the_defaults() -> None:
    parts = the_parts()
    parts.settings.save("agent.max_tokens", "500")
    parts.settings.save("agent.temperature", "1.2")
    parts.settings.save("agent.reasoning_effort", "low")
    parts.settings.save("agent.token_cap", "50000")

    facts = parts.agents.create("Sally Fisher", "m")

    assert (facts.max_tokens, facts.temperature) == (500, 1.2)
    assert facts.reasoning_effort is ReasoningEffort.LOW
    assert facts.token_cap == 50_000


def test_changing_a_default_changes_no_agent() -> None:
    parts = the_parts()
    facts = parts.agents.create("Sally Fisher", "m")

    parts.settings.save("agent.temperature", "0.2")

    assert get_agent(facts.id).temperature == 0.8


def test_a_given_cap_wins() -> None:
    parts = the_parts()

    facts = parts.agents.create("Sally Fisher", "m", token_cap=2000)

    assert facts.token_cap == 2000
    assert (facts.max_tokens, facts.temperature) == (300, 0.8)


def test_the_built_in_agents() -> None:
    parts = the_parts()

    built = parts.agents.built_ins()

    assert [facts.name for facts in built] == ["The Rapporteur", "The auto Chair"]
    assert [facts.kind for facts in built] == [AgentKind.RAPPORTEUR, AgentKind.CHAIR]
    assert [facts.model for facts in built] == ["", ""]


def test_set_a_built_in_model() -> None:
    parts = the_parts()

    assert parts.agents.set_built_in_model(AgentKind.RAPPORTEUR, " gpt-oss-120b ") == OrderResult(
        True, "The Rapporteur now uses gpt-oss-120b."
    )
    assert parts.agents.built_ins()[0].model == "gpt-oss-120b"
    assert parts.agents.set_built_in_model(AgentKind.CHAIR, "  ") == OrderResult(
        False, "Pick a model first."
    )
    assert parts.agents.built_ins()[1].model == ""
    with pytest.raises(ValueError, match="a member is not a built-in agent"):
        parts.agents.set_built_in_model(AgentKind.MEMBER, "m")
