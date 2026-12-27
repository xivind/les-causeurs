"""The agents' service: the list, the builder, the log and the built-in agents."""

import logging
import random
from collections.abc import Sequence

import pytest
from fakes import FakeClock, FakeModelClient
from rigs import the_parts

from causeurs.catalog.blueprint import blueprint_of, blueprint_values
from causeurs.engine.orders import Close, OrderResult, Post
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    ChangeAuthor,
    ChangeKind,
    Hue,
    Mode,
    ReasoningEffort,
    SalonState,
)
from causeurs.facts.records import AgentProfile, Blueprint
from causeurs.llm.client import ModelCallError
from causeurs.services.agents import AgentNotFound, AgentResult, ModelChoices
from causeurs.store.agents import get_agent
from causeurs.store.salon import cast as cast_of
from causeurs.store.salon import set_agent_state, set_state, start_beat
from causeurs.wiring import Parts, build_in_memory

HANA_FIELDS = {
    "name": "Hana Okafor",
    "hue": "rose",
    "role": "Architect",
    "company": "",
    "politeness": "6",
    "intensity": "7",
    "verbosity": "4",
    "curiosity": "9",
    "contrarianism": "5",
    "knowledge": "",
    "positions": "Streets are rooms.",
    "motivation": "",
    "assumptions": "",
    "model": "m",
    "temperature": "0.8",
    "max_tokens": "300",
    "reasoning_effort": "model_default",
    "token_cap": "100000",
}

HANA = Blueprint(
    name="Hana Okafor",
    hue=Hue.ROSE,
    profile=AgentProfile(
        role="Architect",
        politeness=6,
        intensity=7,
        verbosity=4,
        curiosity=9,
        positions="Streets are rooms.",
    ),
    model="m",
    temperature=0.8,
    max_tokens=300,
    reasoning_effort=ReasoningEffort.MODEL_DEFAULT,
    token_cap=100_000,
    takes_notes=True,
    changes_itself=True,
)


def welcome(parts: Parts, salon_id: int) -> bool:
    """The Chair speaks in the salon, which then is paused again."""
    set_state(salon_id, SalonState.RUNNING)
    posted = parts.salons.send(salon_id, Post("Welcome.")).ok
    set_state(salon_id, SalonState.PAUSED)
    return posted


def rig(
    model_list: Sequence[str] | ModelCallError = ("test-model",),
) -> tuple[Parts, FakeClock]:
    clock = FakeClock()
    parts = build_in_memory(FakeModelClient(model_list=model_list), clock, random.Random(0))
    return parts, clock


def test_a_new_agent_gets_the_least_used_hue_and_a_first_record() -> None:
    parts, clock = rig()

    sally = parts.agents.create("Sally Fisher", "m")
    tom = parts.agents.create("Tom Berg", "m")

    assert (sally.hue, tom.hue) == (Hue.ROSE, Hue.EMBER)
    log = parts.agents.evolution_log(sally.id)
    assert len(log) == 1
    assert log[0].kind is ChangeKind.CREATED
    assert log[0].snapshot == blueprint_values(blueprint_of(sally))
    assert log[0].author is ChangeAuthor.YOU
    assert log[0].created_at == clock.now()


def test_members_are_listed_with_their_salons() -> None:
    parts, _ = rig()
    parts.agents.create("tom Berg", "m")
    parts.agents.create("Ana Ruiz", "m")
    sally = parts.agents.create("Sally Fisher", "m")
    parts.salons.create_salon("The triangle", Mode.FREE_FLOOR, [sally.id])

    summary = parts.agents.members()

    assert [item.agent.name for item in summary] == ["Ana Ruiz", "Sally Fisher", "tom Berg"]
    assert [item.salons for item in summary] == [0, 1, 0]


def test_member_is_none_for_a_built_in_or_an_unknown_id() -> None:
    parts, _ = rig()
    rapporteur = parts.agents.built_ins()[0]
    sally = parts.agents.create("Sally Fisher", "m")

    assert parts.agents.member(rapporteur.id) is None
    assert parts.agents.member(999) is None
    assert parts.agents.member(sally.id) == sally


def test_the_draft() -> None:
    parts, _ = rig()
    parts.agents.create("Sally Fisher", "m")
    parts.settings.save("agent.model", "model-d")
    parts.settings.save("agent.temperature", "1.2")

    draft = parts.agents.draft()

    assert draft.name != "Sally Fisher"
    assert draft.hue is Hue.EMBER
    assert draft.profile == AgentProfile()
    assert draft.model == "model-d"
    assert draft.temperature == 1.2
    assert draft.max_tokens == 300


def test_add_creates_an_agent_from_the_fields() -> None:
    parts, _ = rig()

    result = parts.agents.add(HANA_FIELDS)

    assert result.ok
    assert result.message == "Hana Okafor is created."
    assert result.errors == {}
    assert result.agent is not None
    assert blueprint_of(result.agent) == HANA
    assert [record.kind for record in parts.agents.evolution_log(result.agent.id)] == [
        ChangeKind.CREATED
    ]


def test_add_refuses_and_stores_nothing() -> None:
    parts, _ = rig()

    result = parts.agents.add({**HANA_FIELDS, "name": "", "model": ""})

    assert result == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {"name": "Give the agent a name.", "model": "Pick a model first."},
    )
    assert parts.agents.members() == []


def test_save_logs_each_changed_field() -> None:
    parts, clock = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None
    clock.advance(60)

    result = parts.agents.save(
        added.agent.id, {"politeness": "2", "temperature": "1.1", "role": "Architect"}
    )

    assert result.ok
    assert result.message == "Hana Okafor is saved."
    assert result.agent is not None
    assert blueprint_of(result.agent) == HANA.__class__(
        name="Hana Okafor",
        hue=Hue.ROSE,
        profile=AgentProfile(
            role="Architect",
            politeness=2,
            intensity=7,
            verbosity=4,
            curiosity=9,
            positions="Streets are rooms.",
        ),
        model="m",
        temperature=1.1,
        max_tokens=300,
        reasoning_effort=ReasoningEffort.MODEL_DEFAULT,
        token_cap=100_000,
        takes_notes=True,
        changes_itself=True,
    )
    log = parts.agents.evolution_log(added.agent.id)
    assert [record.kind for record in log] == [
        ChangeKind.CHANGED,
        ChangeKind.CHANGED,
        ChangeKind.CREATED,
    ]
    assert (log[0].field, log[0].before, log[0].after) == ("temperature", 0.8, 1.1)
    assert (log[1].field, log[1].before, log[1].after) == ("politeness", 6, 2)
    assert log[0].created_at == clock.now()
    assert log[1].created_at == clock.now()


def test_saving_a_new_name_names_it() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None

    result = parts.agents.save(added.agent.id, {"name": "Hana Berg"})

    assert result.message == "Hana Berg is saved."


def test_a_taken_name_is_refused() -> None:
    parts, _ = rig()
    parts.agents.add(HANA_FIELDS)

    result = parts.agents.add({**HANA_FIELDS, "name": " hana OKAFOR "})

    assert result == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {"name": "Another agent is already called hana OKAFOR."},
    )
    assert len(parts.agents.members()) == 1

    rapporteur = parts.agents.built_ins()[0]
    assert parts.agents.add({**HANA_FIELDS, "name": rapporteur.name}) == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {"name": f"Another agent is already called {rapporteur.name}."},
    )

    both = parts.agents.add({**HANA_FIELDS, "name": "hana okafor", "politeness": "11"})
    assert both == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {
            "name": "Another agent is already called hana okafor.",
            "politeness": "Politeness must be from 0 to 10.",
        },
    )
    assert len(parts.agents.members()) == 1


def test_a_save_may_keep_its_own_name() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    other = parts.agents.add({**HANA_FIELDS, "name": "Hana Berg"})
    assert hana.agent is not None
    assert other.agent is not None

    kept = parts.agents.save(hana.agent.id, {"name": "HANA OKAFOR"})

    assert kept.message == "HANA OKAFOR is saved."

    refused = parts.agents.save(other.agent.id, {"name": "hana okafor"})

    assert refused == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {"name": "Another agent is already called hana okafor."},
    )
    assert get_agent(other.agent.id).name == "Hana Berg"
    assert len(parts.agents.evolution_log(other.agent.id)) == 1


def test_save_without_a_change_stores_nothing() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None

    result = parts.agents.save(added.agent.id, {"politeness": "6"})

    assert result.ok
    assert result.message == "Nothing to save: Hana Okafor is as it was."
    assert len(parts.agents.evolution_log(added.agent.id)) == 1


def test_a_refused_save_stores_nothing() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None

    result = parts.agents.save(added.agent.id, {"politeness": "11", "role": "Poet"})

    assert result == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {"politeness": "Politeness must be from 0 to 10."},
    )
    assert get_agent(added.agent.id).profile.role == "Architect"
    assert len(parts.agents.evolution_log(added.agent.id)) == 1


def test_reset_returns_to_the_first_record() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None
    parts.agents.save(added.agent.id, {"politeness": "2", "name": "Hana Berg"})

    result = parts.agents.reset(added.agent.id)

    assert result == OrderResult(True, "Hana Okafor is back to the first record.")
    assert blueprint_of(get_agent(added.agent.id)) == HANA
    log = parts.agents.evolution_log(added.agent.id)
    assert len(log) == 4
    assert log[0].kind is ChangeKind.RESET


def test_reset_of_an_unchanged_agent() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None

    result = parts.agents.reset(added.agent.id)

    assert result == OrderResult(False, "Hana Okafor is already as first defined.")
    assert len(parts.agents.evolution_log(added.agent.id)) == 1


def test_duplicate_copies_the_first_record() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None
    parts.agents.save(added.agent.id, {"politeness": "2"})

    result = parts.agents.duplicate(added.agent.id)

    assert result.ok
    assert result.agent is not None
    copy = result.agent
    assert result.message == f"{copy.name} is made from Hana Okafor's first record."
    assert copy.name != "Hana Okafor"
    assert copy.hue is Hue.EMBER
    assert copy.profile.politeness == 6
    assert copy.profile.positions == "Streets are rooms."
    assert [record.kind for record in parts.agents.evolution_log(copy.id)] == [ChangeKind.CREATED]
    assert len(parts.agents.evolution_log(added.agent.id)) == 2


def test_an_agent_in_no_salon_is_deleted() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None

    result = parts.agents.delete(added.agent.id)

    assert result == OrderResult(True, "Hana Okafor is deleted.")
    assert parts.agents.member(added.agent.id) is None


def test_an_agent_in_a_salon_is_not_deleted() -> None:
    parts, _ = rig()
    added = parts.agents.add(HANA_FIELDS)
    assert added.agent is not None
    parts.salons.create_salon("The triangle", Mode.FREE_FLOOR, [added.agent.id])

    assert parts.agents.delete(added.agent.id) == OrderResult(
        False, "Hana Okafor is in a salon. Delete that salon first."
    )

    parts.salons.create_salon("The square", Mode.FREE_FLOOR, [added.agent.id])

    assert parts.agents.delete(added.agent.id) == OrderResult(
        False, "Hana Okafor is in 2 salons. Delete those salons first."
    )
    assert parts.agents.member(added.agent.id) is not None


def test_the_name_is_locked_while_a_salon_with_messages_is_open() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    assert hana.agent is not None
    assert tom.agent is not None
    salon = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [hana.agent.id, tom.agent.id])

    assert parts.agents.name_lock(hana.agent.id) is None

    assert welcome(parts, salon.id)

    locked = "The name is locked while Rivers is open: its messages carry it. Close it first."
    assert parts.agents.name_lock(hana.agent.id) == locked
    refused = parts.agents.save(hana.agent.id, {**HANA_FIELDS, "name": "Hana Sato"})
    assert refused == AgentResult(
        False, "Not saved: check the marked fields.", None, {"name": locked}
    )
    assert get_agent(hana.agent.id).name == "Hana Okafor"
    assert parts.agents.save(hana.agent.id, HANA_FIELDS).ok
    assert parts.salons.send(salon.id, Close()).ok
    assert parts.agents.name_lock(hana.agent.id) is None
    assert parts.agents.save(hana.agent.id, {**HANA_FIELDS, "name": "Hana Sato"}).ok


def test_the_name_is_locked_from_the_first_beat() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    assert hana.agent is not None
    assert tom.agent is not None
    salon = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [hana.agent.id, tom.agent.id])

    start_beat(salon.id)

    assert parts.agents.name_lock(hana.agent.id) is not None


def test_an_agent_outside_the_open_salon_is_not_locked() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    ida = parts.agents.add({**HANA_FIELDS, "name": "Ida Holm"})
    assert hana.agent is not None
    assert tom.agent is not None
    assert ida.agent is not None
    salon = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [hana.agent.id, tom.agent.id])
    assert welcome(parts, salon.id)

    assert parts.agents.name_lock(ida.agent.id) is None
    assert parts.agents.save(ida.agent.id, {**HANA_FIELDS, "name": "Ida Sato"}).ok
    assert get_agent(ida.agent.id).name == "Ida Sato"


def test_the_name_lock_names_the_first_open_salon_by_id() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    assert hana.agent is not None
    assert tom.agent is not None
    first = parts.salons.create_salon("First topic", Mode.FREE_FLOOR, [hana.agent.id])
    second = parts.salons.create_salon("Second topic", Mode.FREE_FLOOR, [hana.agent.id])
    assert welcome(parts, first.id)
    assert welcome(parts, second.id)

    assert parts.agents.name_lock(hana.agent.id) == (
        "The name is locked while First topic is open: its messages carry it. Close it first."
    )


def test_a_taken_name_wins_over_the_name_lock() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    assert hana.agent is not None
    assert tom.agent is not None
    salon = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [hana.agent.id, tom.agent.id])
    assert welcome(parts, salon.id)

    result = parts.agents.save(hana.agent.id, {**HANA_FIELDS, "name": "Tom Berg"})

    assert result == AgentResult(
        False,
        "Not saved: check the marked fields.",
        None,
        {"name": "Another agent is already called Tom Berg."},
    )


def test_a_reset_that_would_rename_is_refused_while_the_name_is_locked() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    assert hana.agent is not None
    assert tom.agent is not None
    salon = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [hana.agent.id, tom.agent.id])
    assert parts.agents.save(hana.agent.id, {**HANA_FIELDS, "name": "Hana Sato"}).ok
    assert parts.agents.save(tom.agent.id, {"politeness": "2"}).ok
    assert welcome(parts, salon.id)

    assert parts.agents.reset(hana.agent.id) == OrderResult(
        False, "Hana Sato is not reset: the first record has another name. Close Rivers first."
    )
    assert get_agent(hana.agent.id).name == "Hana Sato"
    assert parts.agents.reset(tom.agent.id).ok


def test_saving_in_a_running_salon_says_when_it_applies() -> None:
    parts, _ = rig()
    hana = parts.agents.add(HANA_FIELDS)
    tom = parts.agents.add({**HANA_FIELDS, "name": "Tom Berg"})
    assert hana.agent is not None
    assert tom.agent is not None
    salon = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, [hana.agent.id, tom.agent.id])

    paused = parts.agents.save(hana.agent.id, {"politeness": "2"})

    assert paused.message == "Hana Okafor is saved."

    set_state(salon.id, SalonState.RUNNING_UNATTENDED)
    running = parts.agents.save(hana.agent.id, {"role": "Poet"})

    assert running.message == "Hana Okafor is saved. The change applies from the next call."


def test_unknown_and_built_in_agents_are_not_found() -> None:
    parts, _ = rig()
    rapporteur = parts.agents.built_ins()[0]

    for agent_id in (999, rapporteur.id):
        with pytest.raises(AgentNotFound):
            parts.agents.save(agent_id, {})
        with pytest.raises(AgentNotFound):
            parts.agents.reset(agent_id)
        with pytest.raises(AgentNotFound):
            parts.agents.duplicate(agent_id)
        with pytest.raises(AgentNotFound):
            parts.agents.delete(agent_id)
        with pytest.raises(AgentNotFound):
            parts.agents.evolution_log(agent_id)


async def test_the_model_list() -> None:
    parts, _ = rig(model_list=("a", "b"))

    assert await parts.agents.available_models() == ModelChoices(("a", "b"), "")


async def test_a_refused_model_list(caplog: pytest.LogCaptureFixture) -> None:
    parts, _ = rig(model_list=ModelCallError("HTTP 401"))

    with caplog.at_level(logging.WARNING):
        choices = await parts.agents.available_models()

    assert choices == ModelChoices((), "The model list could not be fetched (HTTP 401).")
    assert "Model list failed: HTTP 401" in caplog.text


def test_the_log_lines(caplog: pytest.LogCaptureFixture) -> None:
    parts, _ = rig()

    with caplog.at_level(logging.INFO):
        added = parts.agents.add(HANA_FIELDS)
        assert added.agent is not None
        parts.agents.save(added.agent.id, {"politeness": "2", "temperature": "1.1"})
        parts.agents.reset(added.agent.id)
        copy = parts.agents.duplicate(added.agent.id)
        assert copy.agent is not None
        parts.agents.delete(copy.agent.id)

    assert "Agent created: Hana Okafor" in caplog.text
    assert "Agent saved: Hana Okafor (2 changes)" in caplog.text
    assert "Agent reset: Hana Okafor" in caplog.text
    assert f"Agent duplicated: {copy.agent.name} from Hana Okafor" in caplog.text
    assert f"Agent deleted: {copy.agent.name}" in caplog.text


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


@pytest.mark.parametrize("how", ["save", "reset"])
async def test_a_raised_cap_reaches_the_running_salon_at_once(how: str) -> None:
    parts, _ = rig()
    sally = parts.agents.create("Sally Fisher", "m")
    tom = parts.agents.create("Tom Berg", "m")
    if how == "reset":
        parts.agents.save(tom.id, {"token_cap": "2000"})
    salon = parts.salons.create_salon("Rivers", Mode.CHAIR_LED, [sally.id, tom.id])
    await parts.salons.start(salon.id)
    set_agent_state(salon.id, tom.id, AgentState.SPENT)

    if how == "save":
        parts.agents.save(tom.id, {"token_cap": "200000"})
    else:
        parts.agents.reset(tom.id)

    states = {member.agent.id: member.state for member in cast_of(salon.id)}
    parts.salons.send(salon.id, Close())
    await parts.salons.wait()
    assert states[tom.id] is not AgentState.SPENT
