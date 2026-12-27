"""Checking a setting's text, and applying the valid overrides to the code's defaults."""

import math
import re
from collections.abc import Mapping
from dataclasses import fields, replace
from typing import Any

from causeurs.catalog.records import Tuning
from causeurs.catalog.specs import SettingKind, SettingSpec, SettingValue, setting_label, spec_for
from causeurs.facts.enums import Mode, ReasoningEffort
from causeurs.modes.preset import ModeArc
from causeurs.texts import toasts
from causeurs.texts.agents import EFFORT_LABELS
from causeurs.texts.settings import AGENT_MODEL_EMPTY, GUARD_MODEL_EMPTY

_ARC_FIELDS = frozenset(f.name for f in fields(ModeArc))


class SettingRefused(Exception):
    """A setting's value is refused; the message is the text the user sees."""


_GROUPED = re.compile(r"\d{1,3}(,\d{3})+")


def format_value(value: SettingValue) -> str:
    """A value as the user sees it."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, int):
        return f"{value:,}"
    if value == "":
        return "empty"
    return value


def value_text(key: str, value: SettingValue) -> str:
    """A setting's value in words: format_value, except where the stored text is a code."""
    if key == "guard.model" and value == "":
        return GUARD_MODEL_EMPTY
    if key == "agent.model" and value == "":
        return AGENT_MODEL_EMPTY
    if key == "agent.reasoning_effort":
        return EFFORT_LABELS[str(value)].lower()
    return format_value(value)


def _whole_number(text: str, label: str) -> int:
    """The number, also when its thousands are set apart by commas, as the app writes them."""
    try:
        return int(text.replace(",", "") if _GROUPED.fullmatch(text) else text)
    except ValueError:
        raise SettingRefused(toasts.SETTING_NOT_WHOLE.format(label=label)) from None


def _number(text: str, label: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise SettingRefused(toasts.SETTING_NOT_NUMBER.format(label=label)) from None
    if not math.isfinite(value):
        raise SettingRefused(toasts.SETTING_NOT_NUMBER.format(label=label))
    return value


def _choice(spec: SettingSpec, text: str, label: str) -> str:
    if text not in spec.choices:
        choices = ", ".join(spec.choices)
        raise SettingRefused(toasts.SETTING_NOT_A_CHOICE.format(label=label, choices=choices))
    return text


def check_value(key: str, text: str) -> SettingValue:
    """The value that text gives, or a refusal saying what is wrong with it."""
    spec = spec_for(key)
    if spec is None:
        raise SettingRefused(toasts.SETTING_UNKNOWN.format(key=key))
    label = setting_label(key)
    if not spec.editable:
        raise SettingRefused(toasts.SETTING_READ_ONLY.format(label=label))
    stripped = text.strip()
    if spec.kind in (SettingKind.INT, SettingKind.FLOAT):
        stripped = "".join(text.split())  # 1 000 000 is a number, whatever kind of space it has
    if spec.kind == SettingKind.INT:
        value: SettingValue = _whole_number(stripped, label)
    elif spec.kind == SettingKind.FLOAT:
        value = _number(stripped, label)
    elif spec.kind == SettingKind.CHOICE:
        value = _choice(spec, stripped, label)
    elif spec.kind == SettingKind.SWITCH:
        if stripped not in ("on", "off"):
            raise SettingRefused(toasts.SETTING_NOT_A_SWITCH.format(label=label))
        value = stripped == "on"
    else:
        value = stripped
    if spec.minimum is not None and spec.maximum is not None:
        assert isinstance(value, int | float)
        if not spec.minimum <= value <= spec.maximum:
            raise SettingRefused(
                toasts.SETTING_OUT_OF_RANGE.format(
                    label=label,
                    minimum=format_value(spec.minimum),
                    maximum=format_value(spec.maximum),
                )
            )
    return value


def valid_overrides(overrides: Mapping[str, SettingValue]) -> dict[str, SettingValue]:
    """The overrides that check_value accepts, and nothing else."""
    valid: dict[str, SettingValue] = {}
    for key, value in overrides.items():
        text = ("on" if value else "off") if isinstance(value, bool) else str(value)
        try:
            valid[key] = check_value(key, text)
        except SettingRefused:
            continue
    return valid


def _apply(tuning: Tuning, key: str, value: SettingValue) -> Tuning:
    group, _, field = key.partition(".")
    changes: dict[str, Any] = {field: value}
    if group == "run":
        tuning = replace(tuning, run=replace(tuning.run, **changes))
    elif group == "prompt":
        tuning = replace(tuning, prompt=replace(tuning.prompt, **changes))
    elif group == "engagement":
        tuning = replace(tuning, engagement=replace(tuning.engagement, **changes))
    elif group == "evolution":
        tuning = replace(tuning, evolution=replace(tuning.evolution, **changes))
    elif group == "agent":
        if field == "reasoning_effort":
            changes = {field: ReasoningEffort(str(value))}
        tuning = replace(tuning, agent=replace(tuning.agent, **changes))
    elif group == "salon":
        tuning = replace(tuning, salon=replace(tuning.salon, **changes))
    elif group == "guard":
        tuning = replace(tuning, guard=replace(tuning.guard, **changes))
    else:
        mode_text, _, mode_field = field.partition(".")
        mode = Mode(mode_text)
        preset = tuning.presets[mode]
        mode_changes: dict[str, Any] = {mode_field: value}
        if mode_field in _ARC_FIELDS:
            preset = replace(preset, arc=replace(preset.arc, **mode_changes))
        else:
            preset = replace(preset, director=replace(preset.director, **mode_changes))
        presets = dict(tuning.presets)
        presets[mode] = preset
        tuning = replace(tuning, presets=presets)
    return tuning


def tuning_from(overrides: Mapping[str, SettingValue]) -> Tuning:
    """The code's defaults with every valid override applied."""
    tuning = Tuning()
    for key, value in valid_overrides(overrides).items():
        tuning = _apply(tuning, key, value)
    return tuning
