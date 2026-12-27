"""The catalogue: every setting's key, kind, limits, default and explanation."""

from dataclasses import fields, replace

import pytest

from causeurs.catalog.records import AgentTech, RunSettings, SalonSettings, Tuning
from causeurs.catalog.specs import CATALOG, SettingKind, setting_label, spec_for, text_key
from causeurs.catalog.values import (
    SettingRefused,
    check_value,
    format_value,
    tuning_from,
    valid_overrides,
    value_text,
)
from causeurs.facts.enums import GuardCategory, Mode, ReasoningEffort
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings, ModeArc
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.rules.arc import ArcSettings
from causeurs.rules.engagement import EngagementSettings
from causeurs.rules.evolution import EvolutionSettings
from causeurs.texts.settings import SETTING_TEXTS, SettingText


def test_the_records_hold_the_codes_defaults() -> None:
    assert RunSettings() == RunSettings(3, 2.0, 90.0, 4)
    assert AgentTech() == AgentTech(
        "", 300, 0.8, ReasoningEffort.MODEL_DEFAULT, 100_000, True, True
    )
    assert SalonSettings() == SalonSettings(500_000, 6)
    assert Tuning().presets == PRESETS
    assert Tuning().prompt == PromptSettings()
    assert Tuning().engagement == EngagementSettings()


def test_the_guard_settings() -> None:
    assert GuardSettings() == GuardSettings("", True, True, True, True, True, 50)
    assert Tuning().guard == GuardSettings()
    assert GuardSettings(hate=False, dangerous=False).categories() == (
        GuardCategory.SEXUAL,
        GuardCategory.THREATS,
        GuardCategory.PRIVATE_PERSONS,
    )


def test_the_catalogue_follows_the_records() -> None:
    expected = [f"run.{field.name}" for field in fields(RunSettings)]
    expected += [f"prompt.{field.name}" for field in fields(PromptSettings)]
    expected += [f"engagement.{field.name}" for field in fields(EngagementSettings)]
    expected += [f"evolution.{field.name}" for field in fields(EvolutionSettings)]
    expected += [f"agent.{field.name}" for field in fields(AgentTech)]
    expected += [f"salon.{field.name}" for field in fields(SalonSettings)]
    expected += [f"guard.{field.name}" for field in fields(GuardSettings)]
    expected += [f"arc.{field.name}" for field in fields(ArcSettings)]
    for mode in Mode:
        expected += [f"mode.{mode.value}.floor_rule", f"mode.{mode.value}.mention_raises_hand"]
        expected += [f"mode.{mode.value}.{field.name}" for field in fields(DirectorSettings)]
        expected += [f"mode.{mode.value}.{field.name}" for field in fields(ModeArc)]

    assert [spec.key for spec in CATALOG] == expected
    assert len(CATALOG) == 209


def test_every_setting_has_its_texts() -> None:
    assert {text_key(spec.key) for spec in CATALOG} == set(SETTING_TEXTS)
    assert SETTING_TEXTS["mode.mention_bonus"] == SettingText(
        "Mention",
        "What being named with @ in the last beat adds, shared among everyone a message names.",
    )


def test_kinds_and_defaults() -> None:
    burst = spec_for("mode.babylon.burst_max")
    assert burst is not None
    assert burst.kind == SettingKind.INT
    assert burst.default == 4
    mention = spec_for("mode.free_floor.mention_bonus")
    assert mention is not None
    assert mention.kind == SettingKind.FLOAT
    assert mention.default == 6.0
    effort = spec_for("agent.reasoning_effort")
    assert effort is not None
    assert effort.kind == SettingKind.CHOICE
    assert effort.default == "model_default"
    assert effort.choices == ("model_default", "off", "low", "medium", "high")
    floor_rule = spec_for("mode.chair_led.floor_rule")
    assert floor_rule is not None
    assert floor_rule.kind == SettingKind.CHOICE
    assert floor_rule.default == "chair"
    assert floor_rule.choices == ("score", "queue", "chair")
    raises_hand = spec_for("mode.chair_led.mention_raises_hand")
    assert raises_hand is not None
    assert raises_hand.kind == SettingKind.SWITCH
    assert raises_hand.default is True
    guard_model = spec_for("guard.model")
    assert guard_model is not None
    assert guard_model.kind == SettingKind.TEXT
    assert guard_model.default == ""
    assert guard_model.choices == ()
    guard_hate = spec_for("guard.hate")
    assert guard_hate is not None
    assert guard_hate.kind == SettingKind.SWITCH
    assert guard_hate.default is True
    assert spec_for("nonsense") is None


def test_the_arc_settings_are_in_the_catalogue() -> None:
    window = spec_for("arc.window")
    assert window is not None
    assert (window.kind, window.default, window.minimum, window.maximum) == (
        SettingKind.INT,
        6,
        1,
        50,
    )
    assert window.editable is False
    ceiling = spec_for("mode.babylon.glasl_ceiling")
    assert ceiling is not None
    assert (ceiling.kind, ceiling.default, ceiling.minimum, ceiling.maximum) == (
        SettingKind.INT,
        5,
        1,
        6,
    )
    assert ceiling.editable is True
    scattering = spec_for("mode.free_floor.acts_on_scattering")
    assert scattering is not None
    assert scattering.kind == SettingKind.SWITCH
    assert scattering.default is False
    assert scattering.editable is False
    assert setting_label("mode.montaigne.patience") == "Montaigne: Patience"


def test_the_interjection_cooldown_is_in_the_catalogue() -> None:
    free_floor = spec_for("mode.free_floor.interjection_cooldown")
    assert free_floor is not None
    assert (free_floor.kind, free_floor.default, free_floor.minimum, free_floor.maximum) == (
        SettingKind.INT,
        5,
        0,
        50,
    )
    assert free_floor.editable is True
    babylon = spec_for("mode.babylon.interjection_cooldown")
    assert babylon is not None
    assert babylon.default == 0
    assert setting_label("mode.free_floor.interjection_cooldown") == (
        "Free floor: Interjection cooldown"
    )
    assert SETTING_TEXTS["mode.interjection_cooldown"] == SettingText(
        "Interjection cooldown",
        "How many messages must pass after the one an agent cut in on before it cuts in again; "
        "its own cut-in is one of them.",
    )


def test_an_arc_override_reaches_the_preset() -> None:
    tuning = tuning_from({"mode.montaigne.glasl_ceiling": 3, "arc.window": 8})

    assert tuning.presets[Mode.MONTAIGNE].arc.glasl_ceiling == 3
    assert tuning.presets[Mode.MONTAIGNE].director == PRESETS[Mode.MONTAIGNE].director
    assert tuning.arc.window == 6


def test_limits() -> None:
    def limits(key: str) -> tuple[int | float | None, int | float | None]:
        spec = spec_for(key)
        assert spec is not None
        return (spec.minimum, spec.maximum)

    assert limits("salon.token_cap") == (10_000, 10_000_000)
    assert limits("salon.max_agents") == (2, 20)
    assert limits("agent.temperature") == (0.0, 2.0)
    assert limits("mode.montaigne.burst_max") == (1, 10)
    assert limits("mode.chair_led.mention_raises_hand") == (None, None)
    assert limits("agent.reasoning_effort") == (None, None)


def test_the_evolution_limits() -> None:
    expected = {
        "evolution.memory_max_tokens": (SettingKind.INT, 600, 200, 2000, True),
        "evolution.tidied_share": (SettingKind.FLOAT, 0.67, 0.3, 0.9, False),
        "evolution.view_max_tokens": (SettingKind.INT, 300, 100, 1000, True),
        "evolution.trait_step": (SettingKind.INT, 1, 1, 5, True),
        "evolution.trait_rest": (SettingKind.INT, 10, 0, 100, True),
        "evolution.trait_reach": (SettingKind.INT, 3, 1, 10, True),
    }
    for key, (kind, default, minimum, maximum, editable) in expected.items():
        spec = spec_for(key)
        assert spec is not None
        assert (spec.kind, spec.default, spec.minimum, spec.maximum, spec.editable) == (
            kind,
            default,
            minimum,
            maximum,
            editable,
        )


def test_every_setting_reaches_the_tuning() -> None:
    for spec in CATALOG:
        tuning_from({spec.key: spec.default})


def test_every_default_lies_within_its_limits() -> None:
    for spec in CATALOG:
        if spec.minimum is None or spec.maximum is None:
            continue
        assert isinstance(spec.default, int | float)
        assert spec.minimum <= spec.default <= spec.maximum, spec.key


def test_what_is_editable() -> None:
    editable = {text_key(spec.key) for spec in CATALOG if spec.editable}
    assert editable == {
        "run.call_ceiling",
        "run.reaction_rest",
        "prompt.reasoning_allowance_tokens",
        "prompt.listen_max_tokens",
        "evolution.memory_max_tokens",
        "evolution.view_max_tokens",
        "evolution.trait_step",
        "evolution.trait_rest",
        "evolution.trait_reach",
        "agent.model",
        "agent.max_tokens",
        "agent.temperature",
        "agent.reasoning_effort",
        "agent.token_cap",
        "agent.takes_notes",
        "agent.changes_itself",
        "salon.token_cap",
        "salon.max_agents",
        "salon.conversation_max_tokens",
        "salon.summary_max_tokens",
        "guard.model",
        "guard.hate",
        "guard.sexual",
        "guard.threats",
        "guard.private_persons",
        "guard.dangerous",
        "guard.temperature",
        "mode.wait_weight",
        "mode.intensity_weight",
        "mode.hand_bonus",
        "mode.mention_bonus",
        "mode.just_spoke_penalty",
        "mode.jitter",
        "mode.burst_margin",
        "mode.burst_max",
        "mode.engagement_weight",
        "mode.challenge_bonus",
        "mode.interjection_max",
        "mode.interject_politeness_max",
        "mode.interject_contrarianism_min",
        "mode.interjection_cooldown",
        "mode.outburst_max",
        "mode.outburst_relevance_min",
        "mode.outburst_intensity_min",
        "mode.outburst_cooldown",
        "mode.glasl_ceiling",
        "mode.patience",
    }
    minority = spec_for("mode.babylon.minority_bonus")
    assert minority is not None
    assert minority.editable is False


def test_labels() -> None:
    assert setting_label("mode.free_floor.mention_bonus") == "Free floor: Mention"
    assert setting_label("run.call_ceiling") == "Calls at once"


def test_a_whole_number_is_checked() -> None:
    assert check_value("mode.free_floor.burst_max", " 4 ") == 4
    with pytest.raises(
        SettingRefused, match=r"^Free floor: Most in a burst must be a whole number\.$"
    ):
        check_value("mode.free_floor.burst_max", "4.5")
    with pytest.raises(
        SettingRefused, match=r"^Free floor: Most in a burst must be from 1 to 10\.$"
    ):
        check_value("mode.free_floor.burst_max", "11")
    with pytest.raises(
        SettingRefused, match=r"^Salon token cap must be from 10,000 to 10,000,000\.$"
    ):
        check_value("salon.token_cap", "20000000")


@pytest.mark.parametrize(
    "text", ["1000000", "1 000 000", "1 000000", "1\u00a0000\u202f000", "1,000,000"]
)
def test_a_whole_number_may_be_grouped(text: str) -> None:
    assert check_value("salon.token_cap", text) == 1_000_000


@pytest.mark.parametrize("text", ["1,5", "1,00,000", "20,0000", "1.000.000", ",", " "])
def test_a_comma_that_groups_nothing_is_refused(text: str) -> None:
    with pytest.raises(SettingRefused, match=r"^Salon token cap must be a whole number\.$"):
        check_value("salon.token_cap", text)


def test_a_number_is_checked() -> None:
    assert check_value("agent.temperature", " 0. 7 ") == 0.7
    assert check_value("mode.babylon.mention_bonus", "2.5") == 2.5
    for text in ("lots", "nan"):
        with pytest.raises(SettingRefused, match=r"^Babylon: Mention must be a number\.$"):
            check_value("mode.babylon.mention_bonus", text)
    with pytest.raises(SettingRefused, match=r"^Babylon: Mention must be from 0 to 50\.$"):
        check_value("mode.babylon.mention_bonus", "51")


def test_a_choice_is_checked() -> None:
    assert check_value("agent.reasoning_effort", "low") == "low"
    with pytest.raises(
        SettingRefused,
        match=r"^Reasoning effort must be one of: model_default, off, low, medium, high\.$",
    ):
        check_value("agent.reasoning_effort", "max")


def test_a_switch_is_checked() -> None:
    assert check_value("guard.hate", " off ") is False
    assert check_value("guard.hate", "on") is True
    with pytest.raises(SettingRefused, match=r"^Guardrail: hate must be on or off\.$"):
        check_value("guard.hate", "maybe")
    with pytest.raises(SettingRefused, match=r"^Babylon: Mention raises a hand is read-only\.$"):
        check_value("mode.babylon.mention_raises_hand", "on")


def test_a_text_is_checked() -> None:
    assert check_value("guard.model", "  small-model ") == "small-model"
    assert check_value("guard.model", "") == ""


def test_read_only_and_unknown_settings_are_refused() -> None:
    with pytest.raises(SettingRefused, match=r"^Smoothing is read-only\.$"):
        check_value("engagement.smoothing", "0.9")
    with pytest.raises(SettingRefused, match=r"^Babylon: Minority is read-only\.$"):
        check_value("mode.babylon.minority_bonus", "3")
    with pytest.raises(SettingRefused, match=r"^There is no setting called nonsense\.$"):
        check_value("nonsense", "1")


def test_format_value() -> None:
    assert format_value(6.0) == "6"
    assert format_value(0.3) == "0.3"
    assert format_value(500_000) == "500,000"
    assert format_value(True) == "on"
    assert format_value("low") == "low"
    assert format_value("") == "empty"


def test_value_text() -> None:
    assert value_text("guard.model", "") == "each agent's own model"
    assert value_text("guard.model", "gpt-oss-120b") == "gpt-oss-120b"
    assert value_text("agent.reasoning_effort", "model_default") == "model default"
    assert value_text("agent.token_cap", 100_000) == "100,000"
    assert value_text("guard.hate", False) == "off"


def test_no_overrides_give_the_codes_defaults() -> None:
    assert tuning_from({}) == Tuning()


def test_an_override_changes_only_its_value() -> None:
    tuning = tuning_from({"mode.babylon.burst_max": 5})

    assert tuning.presets[Mode.BABYLON].director == replace(
        PRESETS[Mode.BABYLON].director, burst_max=5
    )
    for mode in Mode:
        if mode != Mode.BABYLON:
            assert tuning.presets[mode] == PRESETS[mode]
    assert tuning.run == Tuning().run
    assert tuning.prompt == Tuning().prompt
    assert tuning.engagement == Tuning().engagement
    assert tuning.agent == Tuning().agent
    assert tuning.salon == Tuning().salon
    assert tuning.guard == Tuning().guard


def test_overrides_reach_every_group() -> None:
    tuning = tuning_from(
        {
            "run.call_ceiling": 5,
            "prompt.listen_max_tokens": 600,
            "evolution.trait_step": 2,
            "agent.reasoning_effort": "low",
            "agent.temperature": 1.2,
            "salon.max_agents": 4,
        }
    )

    assert tuning.run.call_ceiling == 5
    assert tuning.prompt.listen_max_tokens == 600
    assert tuning.evolution.trait_step == 2
    assert tuning.agent.reasoning_effort == ReasoningEffort.LOW
    assert tuning.agent.temperature == 1.2
    assert tuning.salon.max_agents == 4


def test_stored_switches_and_texts_survive() -> None:
    stored: dict[str, int | float | str | bool] = {"guard.hate": False, "guard.model": "m"}

    assert valid_overrides(stored) == {"guard.hate": False, "guard.model": "m"}
    tuning = tuning_from(stored)
    assert tuning.guard.hate is False
    assert tuning.guard.model == "m"


def test_stale_overrides_are_ignored() -> None:
    stale: dict[str, int | float | str] = {
        "mode.babylon.gone": 1,
        "engagement.smoothing": 0.9,
        "salon.max_agents": 50,
        "run.call_ceiling": "x",
    }

    assert tuning_from(stale) == Tuning()
    assert valid_overrides(stale) == {}
