"""The interruption rules: who cuts in at the pick, and who bursts out from a listen reply."""

from dataclasses import replace
from typing import Any

from causeurs.facts.enums import Mode, Stance, Thread, Tone
from causeurs.facts.records import ReportFacts
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings
from causeurs.rules.floor import Candidate, FloorView
from causeurs.rules.interruptions import (
    CutInHistory,
    OutburstHistory,
    interjectors,
    outburst_target,
)

SETTINGS = replace(DirectorSettings(), interjection_max=1, outburst_max=1)
NO_CUT_INS = CutInHistory({}, 0)


def candidate(agent_id: int, **fields: Any) -> Candidate:
    """A plain candidate: intensity 5, waited 1, civil, middle contrarian, unprovoked."""
    plain = Candidate(agent_id, intensity=5, waited=1, hand_raised_at=None,
                      mentioned=False, just_spoke=False)  # fmt: skip
    return replace(plain, **fields)


def view(
    *candidates: Candidate,
    floor: int | None = None,
    settings: DirectorSettings = SETTINGS,
) -> FloorView:
    preset = replace(PRESETS[Mode.FREE_FLOOR], director=settings)
    return FloorView(preset, candidates, floor)


def report(
    seq: int,
    *,
    challenged: bool = False,
    relevance: int = 5,
    stance: Stance = Stance.NEITHER,
) -> ReportFacts:
    return ReportFacts(
        message_seq=seq,
        agent_id=1,
        relevance=relevance,
        challenged=challenged,
        stance=stance,
        thread=Thread.ANSWERS,
        moved=False,
        tone=Tone.CALM,
    )


def test_an_interjector_is_provoked_blunt_and_contrary() -> None:
    quiet = candidate(1, politeness=2, contrarianism=8)
    polite = candidate(2, challenged=True, politeness=4, contrarianism=8)
    mild = candidate(3, challenged=True, politeness=2, contrarianism=6)
    cutting_in = candidate(4, challenged=True, politeness=2, contrarianism=8)

    assert interjectors(view(quiet, polite, mild, cutting_in), [9], NO_CUT_INS) == [4]


def test_disagreeing_provokes_like_a_challenge() -> None:
    assert interjectors(
        view(candidate(1, disagreed=True, politeness=2, contrarianism=8)), [9], NO_CUT_INS
    ) == [1]


def test_interjectors_come_best_score_first_up_to_the_max() -> None:
    patient = candidate(1, waited=1, challenged=True, politeness=2, contrarianism=8)
    eager = candidate(2, waited=3, challenged=True, politeness=2, contrarianism=8)

    assert interjectors(view(patient, eager, settings=SETTINGS), [9], NO_CUT_INS) == [2]
    assert interjectors(
        view(patient, eager, settings=replace(SETTINGS, interjection_max=3)), [9], NO_CUT_INS
    ) == [2, 1]


def test_no_one_cuts_in_when_the_floor_was_given_nobody_was_picked_or_the_mode_has_none() -> None:
    cutting_in = candidate(1, challenged=True, politeness=2, contrarianism=8)

    assert interjectors(view(cutting_in, floor=1), [9], NO_CUT_INS) == []
    assert interjectors(view(cutting_in), [], NO_CUT_INS) == []
    assert (
        interjectors(
            view(cutting_in, settings=replace(SETTINGS, interjection_max=0)), [9], NO_CUT_INS
        )
        == []
    )


def test_a_picked_agent_never_cuts_in() -> None:
    assert (
        interjectors(
            view(candidate(1, challenged=True, politeness=2, contrarianism=8)), [1], NO_CUT_INS
        )
        == []
    )


def test_an_agent_cuts_in_again_only_after_the_cooldown() -> None:
    blunt = candidate(1, challenged=True, politeness=2, contrarianism=8)
    settings = replace(SETTINGS, interjection_cooldown=5)

    assert interjectors(view(blunt, settings=settings), [9], CutInHistory({1: 3}, 7)) == []
    assert interjectors(view(blunt, settings=settings), [9], CutInHistory({1: 3}, 8)) == [1]


def test_a_cooldown_of_zero_holds_no_one_back() -> None:
    blunt = candidate(1, challenged=True, politeness=2, contrarianism=8)
    settings = replace(SETTINGS, interjection_cooldown=0)

    assert interjectors(view(blunt, settings=settings), [9], CutInHistory({1: 7}, 7)) == [1]


def test_the_cooldown_is_each_agents_own() -> None:
    blunt = candidate(1, challenged=True, politeness=2, contrarianism=8)
    other = candidate(2, challenged=True, politeness=2, contrarianism=8)
    settings = replace(SETTINGS, interjection_max=3, interjection_cooldown=5)

    assert interjectors(view(blunt, other, settings=settings), [9], CutInHistory({1: 3}, 7)) == [2]


def test_an_outburst_needs_a_challenge_relevance_and_intensity() -> None:
    history = OutburstHistory(last_seq=None, this_beat=0)

    assert outburst_target([report(4, challenged=True, relevance=8)], 5, history, SETTINGS) == 4
    assert outburst_target([report(4, challenged=True, relevance=7)], 5, history, SETTINGS) is None
    assert outburst_target([report(4, relevance=8)], 5, history, SETTINGS) is None
    assert outburst_target([report(4, challenged=True, relevance=8)], 4, history, SETTINGS) is None


def test_an_outburst_takes_the_newest_message() -> None:
    reports = [report(3, challenged=True, relevance=9), report(4, challenged=True, relevance=8)]

    assert outburst_target(reports, 5, OutburstHistory(None, 0), SETTINGS) == 4


def test_the_outburst_cooldown() -> None:
    history = OutburstHistory(last_seq=3, this_beat=0)

    assert outburst_target([report(7, challenged=True, relevance=8)], 5, history, SETTINGS) is None
    assert outburst_target([report(8, challenged=True, relevance=8)], 5, history, SETTINGS) == 8


def test_outbursts_per_beat() -> None:
    reports = [report(4, challenged=True, relevance=8)]

    assert outburst_target(reports, 5, OutburstHistory(None, 1), SETTINGS) is None
    assert (
        outburst_target(reports, 5, OutburstHistory(None, 1), replace(SETTINGS, outburst_max=3))
        == 4
    )


def test_a_mode_without_outbursts() -> None:
    none = replace(SETTINGS, outburst_max=0)

    assert outburst_target([report(4, challenged=True, relevance=8)], 5, OutburstHistory(None, 0),
                           none) is None  # fmt: skip
