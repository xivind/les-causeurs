"""Tests for the plain records and enums that cross every layer."""

import dataclasses

import pytest

from causeurs.facts.chat import ChatResult
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    AuthorKind,
    GuardCategory,
    Phase,
    Problem,
    ReasoningEffort,
    Stance,
    StreamKind,
    Thread,
    Tone,
    UsageKind,
)
from causeurs.facts.records import AgentProfile


def test_enum_values_are_stored_strings() -> None:
    assert ReasoningEffort.MODEL_DEFAULT.value == "model_default"
    assert AgentKind.MEMBER.value == "member"
    assert AuthorKind.CHAIR.value == "chair"
    assert StreamKind.TOO_LONG.value == "too_long"


def test_new_enum_values() -> None:
    assert Stance.DISAGREE.value == "disagree"
    assert Thread.FORKS.value == "forks"
    assert Tone.HUMILIATING.value == "humiliating"
    assert AgentState.DOZING.value == "dozing"
    assert StreamKind.REASONING_REFUSED.value == "reasoning_refused"
    assert StreamKind.NO_REPORT.value == "no_report"
    assert StreamKind.WITHHELD.value == "withheld"
    assert UsageKind.GUARD.value == "guard"
    assert AuthorKind.RAPPORTEUR.value == "rapporteur"
    assert [kind.value for kind in StreamKind][-7:] == [
        "phase",
        "problem",
        "remark",
        "limit",
        "failed",
        "summary",
        "change_refused",
    ]


def test_the_phase_and_problem_values() -> None:
    assert [phase.value for phase in Phase] == ["opening", "exploring", "debate", "converging"]
    assert [problem.value for problem in Problem] == [
        "early_agreement",
        "circling",
        "scattering",
        "over_ceiling",
    ]


def test_the_guard_categories() -> None:
    assert [category.value for category in GuardCategory] == [
        "hate",
        "sexual",
        "threats",
        "private_persons",
        "dangerous",
    ]


def test_records_are_frozen() -> None:
    profile = AgentProfile()
    assert (profile.politeness, profile.role) == (5, "")
    with pytest.raises(dataclasses.FrozenInstanceError):
        profile.role = "x"  # type: ignore[misc]  # proving it is frozen


def test_chat_result_defaults() -> None:
    result = ChatResult("{}", 10, 2)
    assert (result.cached_tokens, result.reasoning_tokens, result.finish_reason) == (0, 0, None)
