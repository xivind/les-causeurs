"""Every setting's description: its key, kind, limits, default and whether it may be changed."""

from collections.abc import Mapping
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Any

from causeurs.catalog.records import AgentTech, RunSettings, SalonSettings
from causeurs.facts.enums import Mode, ReasoningEffort
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings, ModeArc, ModePreset
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.rules.arc import ArcSettings
from causeurs.rules.engagement import EngagementSettings
from causeurs.rules.evolution import EvolutionSettings
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.settings import SETTING_TEXTS


class SettingKind(StrEnum):
    """The kind of value a setting takes."""

    INT = "int"
    FLOAT = "float"
    CHOICE = "choice"
    SWITCH = "switch"
    TEXT = "text"


SettingValue = int | float | str | bool

_MODE_KEY_PARTS = 3

# Each text key's minimum, maximum and whether the user may change it. A switch or a
# choice has no limits; the plan's table is the source of every number here.
_LIMITS: Mapping[str, tuple[int | float | None, int | float | None, bool]] = {
    "run.call_ceiling": (1, 20, True),
    "run.beat_rest_seconds": (0.0, 60.0, False),
    "run.model_timeout_seconds": (10.0, 600.0, False),
    "run.reaction_rest": (0, 50, True),
    "prompt.quote_max_chars": (20, 500, False),
    "prompt.reasoning_allowance_tokens": (0, 32000, True),
    "prompt.listen_max_tokens": (100, 4000, True),
    "prompt.listen_max_messages": (1, 20, False),
    "prompt.outburst_max_tokens": (20, 500, False),
    "prompt.length_slack": (1.0, 3.0, False),
    "engagement.smoothing": (0.0, 1.0, False),
    "engagement.sharp_ears_from": (0.0, 10.0, False),
    "engagement.doze_below": (0.0, 10.0, False),
    "engagement.doze_after": (1, 20, False),
    "engagement.doze_curiosity_messages": (0, 20, False),
    "engagement.wake_words": (1, 10, False),
    "engagement.wake_word_min_length": (1, 20, False),
    "engagement.wake_curious_from": (0, 10, False),
    "engagement.wake_engagement": (0.0, 10.0, False),
    "engagement.awake_min": (0, 20, False),
    "evolution.memory_max_tokens": (200, 2000, True),
    "evolution.tidied_share": (0.3, 0.9, False),
    "evolution.view_max_tokens": (100, 1000, True),
    "evolution.trait_step": (1, 5, True),
    "evolution.trait_rest": (0, 100, True),
    "evolution.trait_reach": (1, 10, True),
    "agent.model": (None, None, True),
    "agent.max_tokens": (20, 4000, True),
    "agent.temperature": (0.0, 2.0, True),
    "agent.reasoning_effort": (None, None, True),
    "agent.token_cap": (1000, 10000000, True),
    "agent.takes_notes": (None, None, True),
    "agent.changes_itself": (None, None, True),
    "salon.token_cap": (10000, 10000000, True),
    "salon.max_agents": (2, 20, True),
    "salon.conversation_max_tokens": (2000, 8000, True),
    "salon.summary_max_tokens": (200, 2000, True),
    "guard.model": (None, None, True),
    "guard.hate": (None, None, True),
    "guard.sexual": (None, None, True),
    "guard.threats": (None, None, True),
    "guard.private_persons": (None, None, True),
    "guard.dangerous": (None, None, True),
    "guard.max_tokens": (10, 500, False),
    "guard.temperature": (0.0, 2.0, True),
    "arc.window": (1, 50, False),
    "arc.sides_min": (0.0, 1.0, False),
    "arc.disagreement_high": (0.0, 1.0, False),
    "arc.agreement_high": (0.0, 1.0, False),
    "arc.opening_max": (1, 50, False),
    "arc.heat_decay": (0.0, 1.0, False),
    "arc.heat_sharp": (0.0, 1.0, False),
    "arc.heat_personal": (0.0, 1.0, False),
    "arc.heat_humiliating": (0.0, 1.0, False),
    "arc.heat_threatening": (0.0, 1.0, False),
    "arc.servile_min": (1, 50, False),
    "arc.repeats_high": (0.0, 1.0, False),
    "arc.scatter_high": (0.0, 1.0, False),
    "arc.remark_cooldown": (0, 50, False),
    "mode.floor_rule": (None, None, False),
    "mode.mention_raises_hand": (None, None, False),
    "mode.wait_weight": (0.0, 10.0, True),
    "mode.intensity_weight": (0.0, 10.0, True),
    "mode.hand_bonus": (0.0, 20.0, True),
    "mode.mention_bonus": (0.0, 50.0, True),
    "mode.just_spoke_penalty": (0.0, 50.0, True),
    "mode.jitter": (0.0, 10.0, True),
    "mode.burst_margin": (0.0, 10.0, True),
    "mode.burst_max": (1, 10, True),
    "mode.engagement_weight": (0.0, 10.0, True),
    "mode.challenge_bonus": (0.0, 20.0, True),
    "mode.minority_bonus": (0.0, 20.0, False),
    "mode.interjection_max": (0, 5, True),
    "mode.interject_politeness_max": (0, 10, True),
    "mode.interject_contrarianism_min": (0, 10, True),
    "mode.interjection_cooldown": (0, 50, True),
    "mode.outburst_max": (0, 10, True),
    "mode.outburst_relevance_min": (0, 10, True),
    "mode.outburst_intensity_min": (0, 10, True),
    "mode.outburst_cooldown": (0, 50, True),
    "mode.early_agreement_factor": (1.0, 10.0, False),
    "mode.glasl_ceiling": (1, 6, True),
    "mode.patience": (1, 50, True),
    "mode.heat_challenge": (0.0, 1.0, False),
    "mode.acts_on_early_agreement": (None, None, False),
    "mode.acts_on_circling": (None, None, False),
    "mode.acts_on_scattering": (None, None, False),
    "mode.acts_on_ceiling": (None, None, False),
    "mode.midpoint_remark": (None, None, False),
}

_CHOICES: Mapping[str, tuple[str, ...]] = {
    "agent.reasoning_effort": tuple(effort.value for effort in ReasoningEffort),
    "mode.floor_rule": ("score", "queue", "chair"),
}


@dataclass(frozen=True)
class SettingSpec:
    """One setting's key, kind, default, limits, choices and whether it may be changed."""

    key: str
    kind: SettingKind
    default: SettingValue
    minimum: int | float | None
    maximum: int | float | None
    choices: tuple[str, ...]
    editable: bool


@dataclass(frozen=True)
class SettingEntry:
    """One line of the settings screen."""

    spec: SettingSpec
    label: str
    explanation: str
    value: SettingValue
    overridden: bool


def text_key(key: str) -> str:
    """The key the texts are stored under: a mode key drops the mode."""
    parts = key.split(".")
    if len(parts) == _MODE_KEY_PARTS and parts[0] == "mode":
        return f"mode.{parts[2]}"
    return key


def _kind_of(default: SettingValue, choices: tuple[str, ...]) -> SettingKind:
    if isinstance(default, bool):
        return SettingKind.SWITCH
    if isinstance(default, int):
        return SettingKind.INT
    if isinstance(default, float):
        return SettingKind.FLOAT
    return SettingKind.CHOICE if choices else SettingKind.TEXT


def _plain(default: Any) -> SettingValue:
    """A default as the value the user sees: an enum becomes its text."""
    if isinstance(default, StrEnum):
        return str(default.value)
    return default  # type: ignore[no-any-return]  # a record field is one of SettingValue


def _spec(key: str, default: Any) -> SettingSpec:
    text = text_key(key)
    minimum, maximum, editable = _LIMITS[text]
    value = _plain(default)
    choices = _CHOICES.get(text, ())
    return SettingSpec(
        key=key,
        kind=_kind_of(value, choices),
        default=value,
        minimum=minimum,
        maximum=maximum,
        choices=choices,
        editable=editable,
    )


def _record_specs(prefix: str, record: Any) -> list[SettingSpec]:
    return [_spec(f"{prefix}.{f.name}", getattr(record, f.name)) for f in fields(record)]


def _mode_specs(mode: Mode, preset: ModePreset) -> list[SettingSpec]:
    prefix = f"mode.{mode.value}"
    specs = [
        _spec(f"{prefix}.floor_rule", preset.floor_rule),
        _spec(f"{prefix}.mention_raises_hand", preset.mention_raises_hand),
    ]
    specs += [
        _spec(f"{prefix}.{f.name}", getattr(preset.director, f.name))
        for f in fields(DirectorSettings)
    ]
    specs += [_spec(f"{prefix}.{f.name}", getattr(preset.arc, f.name)) for f in fields(ModeArc)]
    return specs


CATALOG: tuple[SettingSpec, ...] = (
    *_record_specs("run", RunSettings()),
    *_record_specs("prompt", PromptSettings()),
    *_record_specs("engagement", EngagementSettings()),
    *_record_specs("evolution", EvolutionSettings()),
    *_record_specs("agent", AgentTech()),
    *_record_specs("salon", SalonSettings()),
    *_record_specs("guard", GuardSettings()),
    *_record_specs("arc", ArcSettings()),
    *(spec for mode in Mode for spec in _mode_specs(mode, PRESETS[mode])),
)

_BY_KEY: Mapping[str, SettingSpec] = {spec.key: spec for spec in CATALOG}


def spec_for(key: str) -> SettingSpec | None:
    """The spec of that key, or None when there is no such setting."""
    return _BY_KEY.get(key)


def setting_label(key: str) -> str:
    """The label of a setting; a mode's label is prefixed with the mode's name."""
    label = SETTING_TEXTS[text_key(key)].label
    parts = key.split(".")
    if len(parts) == _MODE_KEY_PARTS and parts[0] == "mode":
        return f"{MODE_NAMES[Mode(parts[1])]}: {label}"
    return label
