"""The agent's blueprint: its fields, how text becomes them, and what changed."""

from dataclasses import replace

from causeurs.catalog.blueprint import (
    BLUEPRINT_FIELDS,
    apply_fields,
    blueprint_changes,
    blueprint_from,
    blueprint_of,
    blueprint_values,
    least_used_hue,
)
from causeurs.facts.enums import AgentKind, Hue, ReasoningEffort
from causeurs.facts.records import AgentFacts, AgentProfile, Blueprint, FieldChange
from causeurs.texts.agents import FIELD_LABELS

HANA = Blueprint(
    name="Hana Okafor",
    hue=Hue.EMBER,
    profile=AgentProfile(role="Architect", politeness=6),
    model="m",
    temperature=0.8,
    max_tokens=300,
    reasoning_effort=ReasoningEffort.LOW,
    token_cap=100_000,
    takes_notes=True,
    changes_itself=True,
)


def test_the_values_follow_the_fields() -> None:
    values = blueprint_values(HANA)

    assert list(values) == list(BLUEPRINT_FIELDS)
    assert values["hue"] == "ember"
    assert values["reasoning_effort"] == "low"
    assert values["politeness"] == 6
    assert values["temperature"] == 0.8
    assert list(FIELD_LABELS) == [*BLUEPRINT_FIELDS, "memory", "memory_notes", "knowledge_notes"]


def test_values_and_blueprint_are_reversible() -> None:
    assert blueprint_from(blueprint_values(HANA)) == HANA


def test_the_blueprint_of_an_agent() -> None:
    agent = AgentFacts(
        id=1,
        name="Hana Okafor",
        profile=AgentProfile(role="Architect"),
        model="m",
        temperature=0.7,
        max_tokens=400,
        reasoning_effort=ReasoningEffort.MEDIUM,
        token_cap=9_000,
        kind=AgentKind.MEMBER,
        hue=Hue.TEAL,
    )

    assert blueprint_of(agent) == Blueprint(
        name="Hana Okafor",
        hue=Hue.TEAL,
        profile=AgentProfile(role="Architect"),
        model="m",
        temperature=0.7,
        max_tokens=400,
        reasoning_effort=ReasoningEffort.MEDIUM,
        token_cap=9_000,
        takes_notes=True,
        changes_itself=True,
    )


def test_fields_become_the_blueprint() -> None:
    blueprint, refusals = apply_fields(
        HANA,
        {
            "name": " Hana Berg ",
            "hue": "teal",
            "politeness": "2",
            "positions": "\n Streets are rooms. \n",
            "temperature": "1.1",
            "max_tokens": "500",
            "reasoning_effort": "off",
            "token_cap": "50000",
            "unknown": "x",
        },
    )

    assert refusals == {}
    assert blueprint == replace(
        HANA,
        name="Hana Berg",
        hue=Hue.TEAL,
        profile=replace(HANA.profile, politeness=2, positions="Streets are rooms."),
        temperature=1.1,
        max_tokens=500,
        reasoning_effort=ReasoningEffort.OFF,
        token_cap=50_000,
    )


def test_fields_not_given_keep_their_values() -> None:
    assert apply_fields(HANA, {}) == (HANA, {})


def test_every_refusal_is_kept_per_field() -> None:
    blueprint, refusals = apply_fields(
        HANA,
        {
            "name": " ",
            "hue": "blue",
            "politeness": "11",
            "intensity": "x",
            "model": " ",
            "temperature": "3",
            "max_tokens": "10",
            "reasoning_effort": "max",
            "token_cap": "abc",
            "role": "Poet",
        },
    )

    assert blueprint == HANA
    assert refusals == {
        "name": "Give the agent a name.",
        "hue": "Colour must be one of: rose, ember, ochre, moss, teal, ocean, iris, plum.",
        "politeness": "Politeness must be from 0 to 10.",
        "intensity": "Intensity must be a whole number.",
        "model": "Pick a model first.",
        "temperature": "Temperature must be from 0 to 2.",
        "max_tokens": "Max length must be from 20 to 4,000.",
        "reasoning_effort": "Reasoning effort must be one of: model_default, off, low, medium, high.",  # noqa: E501  # the plan's exact text
        "token_cap": "Token cap must be a whole number.",
    }


def test_a_name_has_at_most_sixty_characters() -> None:
    assert apply_fields(HANA, {"name": "n" * 60})[1] == {}
    assert apply_fields(HANA, {"name": "n" * 61})[1] == {
        "name": "A name has at most 60 characters."
    }


def test_the_changes_are_the_fields_that_differ() -> None:
    changed = replace(HANA, temperature=1.1, profile=replace(HANA.profile, politeness=2))

    assert blueprint_changes(HANA, changed) == [
        FieldChange("politeness", 6, 2),
        FieldChange("temperature", 0.8, 1.1),
    ]
    assert blueprint_changes(HANA, HANA) == []
    assert blueprint_changes(HANA, replace(HANA, hue=Hue.TEAL)) == [
        FieldChange("hue", "ember", "teal")
    ]


def test_the_least_used_hue() -> None:
    assert least_used_hue({}) == Hue.ROSE
    assert least_used_hue({Hue.ROSE: 1}) == Hue.EMBER
    assert least_used_hue({hue: 1 for hue in Hue if hue is not Hue.IRIS}) == Hue.IRIS
    assert least_used_hue({hue: 1 if hue in (Hue.MOSS, Hue.PLUM) else 2 for hue in Hue}) == Hue.MOSS
