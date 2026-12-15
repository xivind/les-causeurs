"""The arc's rules: how the salon is measured, and what is new in a state."""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from causeurs.facts.enums import Phase, Problem, Stance, Thread, Tone
from causeurs.facts.records import EpisodeFacts, ReportFacts, SalonStateFacts
from causeurs.modes.preset import ModeArc
from causeurs.rules.arc import (
    ArcChange,
    ArcSettings,
    Heard,
    Remark,
    RemarkCheck,
    change,
    due_remark,
    measure,
    opening_over,
    stage,
)

SETTINGS = ArcSettings()
MODE = ModeArc()


def report(seq: int, stance: Stance = Stance.NEITHER, **changes: Any) -> ReportFacts:
    """A report at relevance 5, on that message, by that agent, and otherwise plain."""
    return replace(
        ReportFacts(seq, 1, 5, False, stance, Thread.ANSWERS, False, Tone.CALM), **changes
    )


def heard(
    seq: int,
    own: Sequence[ReportFacts],
    window: Sequence[ReportFacts] | None = None,
    *,
    opening_over: bool = True,
) -> Heard:
    """What a state after that message is measured from; the window defaults to its reports."""
    return Heard(seq, tuple(own), tuple(own if window is None else window), opening_over)


def state(seq: int = 5, phase: Phase = Phase.DEBATE, **changes: Any) -> SalonStateFacts:
    """A state at that message and phase, taking sides and agreeing with itself."""
    return replace(
        SalonStateFacts(seq, phase, 1.0, 1.0, 0.0, 1, False, 1.0, 0.0, 0.0, 0.0, 0, ()),
        **changes,
    )


def test_the_arc_settings() -> None:
    assert ArcSettings() == ArcSettings(
        6, 0.5, 0.4, 0.75, 6, 0.8, 0.1, 0.3, 0.5, 0.8, 2, 0.4, 0.5, 4
    )


def test_stage_is_the_milder_middle() -> None:
    assert stage(()) == 0
    assert stage((report(1), report(1, tone=Tone.SHARP))) == 1
    assert stage((report(1, tone=Tone.PERSONAL), report(1), report(1, tone=Tone.SHARP))) == 2
    assert stage((report(1, tone=Tone.PERSONAL), report(1, tone=Tone.PERSONAL), report(1))) == 4


def test_opening_is_over_when_everyone_spoke_or_at_its_most() -> None:
    assert opening_over(3, 1, SETTINGS) is False
    assert opening_over(3, 0, SETTINGS) is True
    assert opening_over(6, 2, SETTINGS) is True


def test_the_phases() -> None:
    disagree = report(1, Stance.DISAGREE)
    agree = report(1, Stance.AGREE)
    neither = report(1)

    assert (
        measure(None, heard(1, (disagree, disagree, agree)), SETTINGS, MODE).phase is Phase.DEBATE
    )
    assert (
        measure(None, heard(1, (agree, agree, agree, disagree)), SETTINGS, MODE).phase
        is Phase.CONVERGING
    )
    assert (
        measure(None, heard(1, (agree, agree, disagree)), SETTINGS, MODE).phase is Phase.EXPLORING
    )
    exploring = measure(None, heard(1, (disagree, neither, neither)), SETTINGS, MODE)
    assert exploring.phase is Phase.EXPLORING


def test_opening_lasts_until_it_is_over_and_never_returns() -> None:
    disagree = report(1, Stance.DISAGREE)

    first = measure(None, Heard(1, (), (disagree,), False), SETTINGS, MODE)
    assert first.phase is Phase.OPENING
    assert first.episodes == ()
    second = measure(first, heard(2, (disagree,)), SETTINGS, MODE)
    assert second.phase is Phase.DEBATE
    third = measure(second, Heard(3, (disagree,), (disagree,), False), SETTINGS, MODE)
    assert third.phase is Phase.DEBATE


def test_the_measures() -> None:
    window = (
        report(1, Stance.AGREE, thread=Thread.FORKS),
        report(1, Stance.DISAGREE, thread=Thread.REPEATS),
        report(2, Stance.DISAGREE, thread=Thread.IGNORES),
        report(2, thread=Thread.ANSWERS),
    )

    measured = measure(None, heard(2, (window[2], window[3]), window), SETTINGS, MODE)

    assert measured.taking_sides == 0.75
    assert measured.disagreement == pytest.approx(2 / 3)
    assert (measured.answers, measured.forks, measured.repeats, measured.ignores) == (
        0.25,
        0.25,
        0.25,
        0.25,
    )


def test_heat() -> None:
    own = (report(2, tone=Tone.SHARP, challenged=True), report(2))

    warmed = measure(state(1, heat=0.5), heard(2, own), SETTINGS, MODE)
    assert warmed.heat == pytest.approx(0.5 * 0.8 + 0.1 * 0.5 + 0.05 * 0.5)

    hot = measure(
        state(1, heat=0.9),
        heard(2, (report(2, tone=Tone.THREATENING, challenged=True),)),
        SETTINGS,
        MODE,
    )
    assert hot.heat == 1.0


def test_agreement_after_a_debate_with_someone_moved_is_not_early() -> None:
    moved = report(2, Stance.DISAGREE, moved=True)
    others = tuple(report(2, Stance.DISAGREE, agent_id=i) for i in range(2, 5))

    debated = measure(
        state(1, Phase.EXPLORING), heard(2, (moved,), (moved, *others)), SETTINGS, MODE
    )
    assert debated.phase is Phase.DEBATE
    assert debated.moved_since_debate is True
    still = measure(debated, heard(3, others), SETTINGS, MODE)
    assert still.moved_since_debate is True
    agreed = tuple(report(4, Stance.AGREE, agent_id=i) for i in range(1, 5))
    converged = measure(still, heard(4, agreed), SETTINGS, MODE)
    assert converged.phase is Phase.CONVERGING
    assert converged.episodes == ()


def test_agreement_with_no_one_moved_is_early() -> None:
    disagreed = tuple(report(2, Stance.DISAGREE, agent_id=i) for i in range(1, 4))
    agreed = tuple(report(3, Stance.AGREE, agent_id=i) for i in range(1, 5))

    debated = measure(state(1, Phase.EXPLORING), heard(2, disagreed), SETTINGS, MODE)
    assert debated.phase is Phase.DEBATE
    converged = measure(debated, heard(3, agreed), SETTINGS, MODE)
    assert converged.phase is Phase.CONVERGING
    assert converged.episodes == (EpisodeFacts(Problem.EARLY_AGREEMENT, 3, 1),)
    again = measure(
        converged,
        heard(4, tuple(replace(item, message_seq=4) for item in agreed)),
        SETTINGS,
        MODE,
    )
    assert again.episodes == (EpisodeFacts(Problem.EARLY_AGREEMENT, 3, 2),)


def test_servile_reports_make_agreement_early() -> None:
    servile = (
        report(1, Stance.AGREE, agent_id=1, challenged=True),
        report(1, Stance.AGREE, agent_id=2, challenged=True),
    )
    disagreed = tuple(report(1, Stance.DISAGREE, agent_id=i) for i in range(3, 7))

    measured = measure(None, heard(1, servile, (*servile, *disagreed)), SETTINGS, MODE)
    assert measured.servile == 2
    assert measured.phase is Phase.DEBATE
    assert [episode.problem for episode in measured.episodes] == [Problem.EARLY_AGREEMENT]

    moved = (replace(servile[0], moved=True), servile[1])
    assert measure(None, heard(1, moved, (*moved, *disagreed)), SETTINGS, MODE).episodes == ()


def test_circling_needs_no_one_moved() -> None:
    window = (
        report(1, thread=Thread.REPEATS, agent_id=1),
        report(1, thread=Thread.REPEATS, agent_id=2),
        report(1, agent_id=3),
        report(1, agent_id=4),
        report(1, agent_id=5),
    )

    circling = measure(None, heard(1, window), SETTINGS, MODE)
    assert [episode.problem for episode in circling.episodes] == [Problem.CIRCLING]

    moved = (window[0], window[1], replace(window[2], moved=True), window[3], window[4])
    assert measure(None, heard(1, moved), SETTINGS, MODE).episodes == ()


def test_scattering() -> None:
    forks = report(1, thread=Thread.FORKS)
    ignores = report(1, thread=Thread.IGNORES)
    answers = report(1, thread=Thread.ANSWERS)

    scattered = measure(None, heard(1, (forks, ignores, answers)), SETTINGS, MODE)
    assert [episode.problem for episode in scattered.episodes] == [Problem.SCATTERING]
    assert measure(None, heard(1, (ignores, answers, answers)), SETTINGS, MODE).episodes == ()


def test_over_the_ceiling_follows_the_mode() -> None:
    own = (report(1, tone=Tone.PERSONAL), report(1, tone=Tone.PERSONAL))

    over = measure(None, heard(1, own), SETTINGS, MODE)
    assert over.stage == 4
    assert [episode.problem for episode in over.episodes] == [Problem.OVER_CEILING]
    assert measure(None, heard(1, own), SETTINGS, ModeArc(glasl_ceiling=4)).episodes == ()


def test_a_crossing_is_remarked_at_once() -> None:
    over = state(9, episodes=(EpisodeFacts(Problem.OVER_CEILING, 9, 1),))
    crossing = RemarkCheck(over, 9, frozenset(), 1, False)

    assert due_remark(crossing, SETTINGS, MODE) == Remark(Problem.OVER_CEILING, 9)

    held = state(9, episodes=(EpisodeFacts(Problem.OVER_CEILING, 9, 2),))
    assert due_remark(RemarkCheck(held, None, frozenset(), 5, False), SETTINGS, MODE) is None
    assert due_remark(crossing, SETTINGS, ModeArc(acts_on_ceiling=False)) is None


def test_a_problem_is_remarked_after_patience_once_per_episode() -> None:
    def check(
        held: int, since: int | None, remarked: frozenset[tuple[Problem, int]] = frozenset()
    ) -> RemarkCheck:
        episodes = (EpisodeFacts(Problem.CIRCLING, 7, held),)
        return RemarkCheck(state(9, episodes=episodes), None, remarked, since, False)

    assert due_remark(check(2, None), SETTINGS, MODE) is None
    assert due_remark(check(3, None), SETTINGS, MODE) == Remark(Problem.CIRCLING, 7)
    assert due_remark(check(3, 3), SETTINGS, MODE) is None
    assert due_remark(check(3, 4), SETTINGS, MODE) == Remark(Problem.CIRCLING, 7)
    seen = frozenset({(Problem.CIRCLING, 7)})
    assert due_remark(check(5, None, seen), SETTINGS, MODE) is None


def test_the_oldest_episode_first_then_the_midpoint() -> None:
    both = state(
        9,
        episodes=(
            EpisodeFacts(Problem.EARLY_AGREEMENT, 6, 4),
            EpisodeFacts(Problem.SCATTERING, 5, 5),
        ),
    )
    due = RemarkCheck(both, None, frozenset(), None, True)

    assert due_remark(due, SETTINGS, MODE) == Remark(Problem.SCATTERING, 5)
    quiet = RemarkCheck(state(9), None, frozenset(), None, True)
    assert due_remark(quiet, SETTINGS, MODE) == Remark(None, None)
    assert due_remark(quiet, SETTINGS, ModeArc(midpoint_remark=False)) is None
    assert due_remark(due, SETTINGS, ModeArc(acts_on_scattering=False)) == Remark(
        Problem.EARLY_AGREEMENT, 6
    )


def test_change() -> None:
    assert change(None, state(1, Phase.OPENING)) == ArcChange(None, (), ())

    before = state(1, episodes=(EpisodeFacts(Problem.CIRCLING, 1, 3),))
    after = state(2, Phase.CONVERGING, episodes=(EpisodeFacts(Problem.EARLY_AGREEMENT, 2, 1),))

    assert change(before, after) == ArcChange(
        Phase.CONVERGING, (Problem.EARLY_AGREEMENT,), (Problem.CIRCLING,)
    )
