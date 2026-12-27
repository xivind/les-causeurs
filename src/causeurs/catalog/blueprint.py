"""An agent's blueprint: its fields, how the builder's text becomes them, and what changed."""

from collections.abc import Mapping
from dataclasses import fields, replace
from typing import Any

from causeurs.catalog.values import SettingRefused, check_value
from causeurs.facts.enums import Hue, ReasoningEffort
from causeurs.facts.records import (
    TRAITS,
    AgentFacts,
    AgentProfile,
    Blueprint,
    FieldChange,
    FieldValue,
)
from causeurs.texts import toasts
from causeurs.texts.agents import FIELD_LABELS

BLUEPRINT_FIELDS: tuple[str, ...] = (
    "name",
    "hue",
    "role",
    "company",
    "politeness",
    "intensity",
    "verbosity",
    "curiosity",
    "contrarianism",
    "knowledge",
    "positions",
    "motivation",
    "assumptions",
    "model",
    "temperature",
    "max_tokens",
    "reasoning_effort",
    "token_cap",
    "takes_notes",
    "changes_itself",
)

TRAIT_MIN = 0
TRAIT_MAX = 10
NAME_MAX_CHARS = 60

_PROFILE_FIELDS = frozenset(field.name for field in fields(AgentProfile))
_SETTING_FIELDS = frozenset(
    {"temperature", "max_tokens", "reasoning_effort", "token_cap", "takes_notes", "changes_itself"}
)
_HUES = frozenset(hue.value for hue in Hue)


def blueprint_of(agent: AgentFacts) -> Blueprint:
    """The agent's blueprint."""
    return Blueprint(
        name=agent.name,
        hue=agent.hue,
        profile=agent.profile,
        model=agent.model,
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
        reasoning_effort=agent.reasoning_effort,
        token_cap=agent.token_cap,
        takes_notes=agent.takes_notes,
        changes_itself=agent.changes_itself,
    )


def blueprint_values(blueprint: Blueprint) -> dict[str, FieldValue]:
    """Every field of the blueprint as a value, in BLUEPRINT_FIELDS order."""
    values: dict[str, FieldValue] = {"name": blueprint.name, "hue": blueprint.hue.value}
    values.update(
        (field.name, getattr(blueprint.profile, field.name)) for field in fields(AgentProfile)
    )
    values.update(
        {
            "model": blueprint.model,
            "temperature": blueprint.temperature,
            "max_tokens": blueprint.max_tokens,
            "reasoning_effort": blueprint.reasoning_effort.value,
            "token_cap": blueprint.token_cap,
            "takes_notes": blueprint.takes_notes,
            "changes_itself": blueprint.changes_itself,
        }
    )
    return values


def blueprint_from(values: Mapping[str, FieldValue]) -> Blueprint:
    """The blueprint that blueprint_values describes."""
    profile = AgentProfile(
        role=str(values["role"]),
        company=str(values["company"]),
        politeness=int(values["politeness"]),
        intensity=int(values["intensity"]),
        verbosity=int(values["verbosity"]),
        curiosity=int(values["curiosity"]),
        contrarianism=int(values["contrarianism"]),
        knowledge=str(values["knowledge"]),
        positions=str(values["positions"]),
        motivation=str(values["motivation"]),
        assumptions=str(values["assumptions"]),
    )
    return Blueprint(
        name=str(values["name"]),
        hue=Hue(str(values["hue"])),
        profile=profile,
        model=str(values["model"]),
        temperature=float(values["temperature"]),
        max_tokens=int(values["max_tokens"]),
        reasoning_effort=ReasoningEffort(str(values["reasoning_effort"])),
        token_cap=int(values["token_cap"]),
        takes_notes=bool(values["takes_notes"]),
        changes_itself=bool(values["changes_itself"]),
    )


def _checked(field: str, text: str) -> FieldValue:
    """The value the field's text gives, or a SettingRefused saying what is wrong."""
    label = FIELD_LABELS[field]
    if field == "name":
        if not text:
            raise SettingRefused(toasts.NAME_MISSING)
        if len(text) > NAME_MAX_CHARS:
            raise SettingRefused(toasts.NAME_TOO_LONG.format(limit=NAME_MAX_CHARS))
        return text
    if field == "hue":
        if text not in _HUES:
            choices = ", ".join(hue.value for hue in Hue)
            raise SettingRefused(toasts.SETTING_NOT_A_CHOICE.format(label=label, choices=choices))
        return text
    if field in TRAITS:
        try:
            value = int(text)
        except ValueError:
            raise SettingRefused(toasts.SETTING_NOT_WHOLE.format(label=label)) from None
        if not TRAIT_MIN <= value <= TRAIT_MAX:
            raise SettingRefused(
                toasts.SETTING_OUT_OF_RANGE.format(
                    label=label, minimum=TRAIT_MIN, maximum=TRAIT_MAX
                )
            )
        return value
    if field == "model":
        if not text:
            raise SettingRefused(toasts.MODEL_MISSING)
        return text
    if field in _SETTING_FIELDS:
        return check_value(f"agent.{field}", text)
    return text


def _with_updates(current: Blueprint, updates: Mapping[str, FieldValue]) -> Blueprint:
    """The blueprint with the updates applied to their fields."""
    profile_changes: dict[str, Any] = {
        field: updates[field] for field in updates if field in _PROFILE_FIELDS
    }
    profile = replace(current.profile, **profile_changes)
    rest: dict[str, Any] = {
        field: value for field, value in updates.items() if field not in _PROFILE_FIELDS
    }
    if "hue" in rest:
        rest["hue"] = Hue(str(rest["hue"]))
    if "reasoning_effort" in rest:
        rest["reasoning_effort"] = ReasoningEffort(str(rest["reasoning_effort"]))
    return replace(current, profile=profile, **rest)


def apply_fields(current: Blueprint, fields: Mapping[str, str]) -> tuple[Blueprint, dict[str, str]]:
    """The blueprint with the given fields applied, and a refusal per field that is wrong; with any refusal, the blueprint is current, unchanged."""  # noqa: E501  # the plan's exact docstring
    updates: dict[str, FieldValue] = {}
    refusals: dict[str, str] = {}
    for field in BLUEPRINT_FIELDS:
        if field not in fields:
            continue
        try:
            updates[field] = _checked(field, fields[field].strip())
        except SettingRefused as refused:
            refusals[field] = str(refused)
    if refusals:
        return current, refusals
    return _with_updates(current, updates), {}


def blueprint_changes(old: Blueprint, new: Blueprint) -> list[FieldChange]:
    """One FieldChange per field whose value differs, in BLUEPRINT_FIELDS order."""
    before = blueprint_values(old)
    after = blueprint_values(new)
    return [
        FieldChange(field, before[field], after[field])
        for field in BLUEPRINT_FIELDS
        if before[field] != after[field]
    ]


def least_used_hue(counts: Mapping[Hue, int]) -> Hue:
    """The hue with the fewest agents; ties go to the first in Hue order."""
    return min(Hue, key=lambda hue: counts.get(hue, 0))
