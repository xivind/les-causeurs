"""The floor rules: candidates from the facts, the Director's scores and each mode's rule."""

import random
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    Mode,
    ReasoningEffort,
    Stance,
    Thread,
    Tone,
)
from causeurs.facts.records import (
    START_ENGAGEMENT,
    AgentFacts,
    AgentProfile,
    CastMember,
    FloorFacts,
    MentionFacts,
    ReportFacts,
)
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings, ModeArc, ModePreset
from causeurs.rules.floor import Candidate, FloorView, RulesDirector, base_score, candidates

T0 = datetime(2026, 12, 5, tzinfo=UTC)
SRC = Path(__file__).resolve().parents[1] / "src" / "causeurs"
MODE_BRANCH = re.compile(r"(==|!=|\bis\b|\bin\b|\bcase\b)\s+Mode\.|Mode\.\w+(\.value)?\s*(==|!=)")


def candidate(agent_id: int, **fields: Any) -> Candidate:
    """A candidate with intensity 5, waited 1, no hand, not mentioned, not just spoken."""
    plain = Candidate(agent_id, intensity=5, waited=1, hand_raised_at=None,
                      mentioned=False, just_spoke=False)  # fmt: skip
    return replace(plain, **fields)


EXACT = DirectorSettings(jitter=0)


def preset(mode: Mode, settings: DirectorSettings = EXACT) -> ModePreset:
    return replace(PRESETS[mode], director=settings)


def pick(mode: Mode, *candidates: Candidate, floor: int | None = None) -> list[int]:
    director = RulesDirector(random.Random(0))
    return director.pick(FloorView(preset(mode), candidates, floor))


def agent_facts(agent_id: int, *, intensity: int = 5) -> AgentFacts:
    return AgentFacts(
        id=agent_id,
        name=f"Agent {agent_id}",
        profile=AgentProfile(intensity=intensity),
        model="test-model",
        temperature=0.8,
        max_tokens=600,
        reasoning_effort=ReasoningEffort.MODEL_DEFAULT,
        token_cap=10_000,
        kind=AgentKind.MEMBER,
    )


def member(  # noqa: PLR0913  # a builder, one parameter per field it can set
    agent_id: int,
    *,
    intensity: int = 5,
    snoozed: bool = False,
    state: AgentState = AgentState.LISTENING,
    hand_raised_at: datetime | None = None,
    last_picked_beat: int = 0,
    engagement: float = START_ENGAGEMENT,
    turn_seq: int = 0,
) -> CastMember:
    return CastMember(
        agent=agent_facts(agent_id, intensity=intensity),
        snoozed=snoozed,
        state=state,
        hand_raised_at=hand_raised_at,
        last_picked_beat=last_picked_beat,
        engagement=engagement,
        turn_seq=turn_seq,
    )


def report(
    agent_id: int,
    message_seq: int = 1,
    *,
    challenged: bool = False,
    stance: Stance = Stance.NEITHER,
) -> ReportFacts:
    """A report by that agent on that message, at relevance 5 and otherwise plain."""
    return ReportFacts(
        message_seq=message_seq,
        agent_id=agent_id,
        relevance=5,
        challenged=challenged,
        stance=stance,
        thread=Thread.ANSWERS,
        moved=False,
        tone=Tone.CALM,
    )


def test_default_settings() -> None:
    assert DirectorSettings() == DirectorSettings(
        wait_weight=1.0, intensity_weight=2.0, hand_bonus=1.5, mention_bonus=20.0,
        just_spoke_penalty=10.0, jitter=1.0, burst_margin=0.25, burst_max=3,
        engagement_weight=2.0, challenge_bonus=3.0, minority_bonus=2.0,
        interjection_max=0, interject_politeness_max=3, interject_contrarianism_min=7,
        interjection_cooldown=5, outburst_max=0, outburst_relevance_min=8,
        outburst_intensity_min=5, outburst_cooldown=5, early_agreement_factor=2.0,
    )  # fmt: skip
    assert PRESETS[Mode.FREE_FLOOR] == ModePreset(
        Mode.FREE_FLOOR,
        "score",
        False,
        DirectorSettings(mention_bonus=6.0, interjection_max=1, outburst_max=1),
        ModeArc(glasl_ceiling=4, acts_on_scattering=False, midpoint_remark=False),
    )
    assert PRESETS[Mode.TOWN_HALL] == ModePreset(
        Mode.TOWN_HALL, "queue", False, DirectorSettings(outburst_max=1), ModeArc()
    )
    assert PRESETS[Mode.CHAIR_LED] == ModePreset(
        Mode.CHAIR_LED, "chair", True, DirectorSettings(), ModeArc(heat_challenge=0.02)
    )


def test_the_modes_arcs() -> None:
    assert PRESETS[Mode.BABYLON].arc == ModeArc(
        glasl_ceiling=5,
        heat_challenge=0.1,
        acts_on_early_agreement=False,
        acts_on_circling=False,
        acts_on_scattering=False,
        midpoint_remark=False,
    )
    assert PRESETS[Mode.FREE_FLOOR].arc == ModeArc(
        glasl_ceiling=4, acts_on_scattering=False, midpoint_remark=False
    )
    assert PRESETS[Mode.TOWN_HALL].arc == ModeArc()
    assert PRESETS[Mode.MONTAIGNE].arc == ModeArc(heat_challenge=0.02)
    assert PRESETS[Mode.CHAIR_LED].arc == ModeArc(heat_challenge=0.02)
    assert ModeArc() == ModeArc(2, 3, 0.05, True, True, True, True, True)


def test_the_presets_switch_interruptions_on() -> None:
    free_floor = PRESETS[Mode.FREE_FLOOR].director
    assert (free_floor.interjection_max, free_floor.outburst_max) == (1, 1)
    assert free_floor.mention_bonus == 6.0
    town_hall = PRESETS[Mode.TOWN_HALL].director
    assert (town_hall.interjection_max, town_hall.outburst_max) == (0, 1)
    assert town_hall.mention_bonus == 20.0
    babylon = PRESETS[Mode.BABYLON].director
    assert (babylon.interjection_max, babylon.outburst_max) == (3, 3)
    montaigne = PRESETS[Mode.MONTAIGNE].director
    assert (montaigne.interjection_max, montaigne.outburst_max) == (0, 1)
    chair_led = PRESETS[Mode.CHAIR_LED].director
    assert (chair_led.interjection_max, chair_led.outburst_max) == (0, 0)


def test_every_mode_has_a_preset() -> None:
    assert list(PRESETS) == list(Mode)


def test_babylon_and_montaigne_presets() -> None:
    assert PRESETS[Mode.BABYLON] == ModePreset(
        Mode.BABYLON,
        "score",
        False,
        DirectorSettings(
            hand_bonus=0.3, mention_bonus=1.0, just_spoke_penalty=1.0,
            burst_margin=2.0, burst_max=4, challenge_bonus=0.0,
            interjection_max=3, interjection_cooldown=0, outburst_max=3,
            early_agreement_factor=1.0,
        ),
        ModeArc(
            glasl_ceiling=5,
            heat_challenge=0.1,
            acts_on_early_agreement=False,
            acts_on_circling=False,
            acts_on_scattering=False,
            midpoint_remark=False,
        ),
    )  # fmt: skip
    assert PRESETS[Mode.MONTAIGNE] == ModePreset(
        Mode.MONTAIGNE,
        "score",
        False,
        DirectorSettings(
            hand_bonus=0.5, mention_bonus=4.0, burst_max=1, challenge_bonus=6.0,
            outburst_max=1,
        ),
        ModeArc(heat_challenge=0.02),
    )  # fmt: skip


def test_score_follows_the_formula() -> None:
    director = RulesDirector(random.Random(0))
    c = candidate(
        1,
        intensity=7,
        waited=3,
        hand_raised_at=T0,
        mentioned=True,
        mention_share=1.0,
        just_spoke=True,
    )

    assert director.score(c, EXACT) == 3 * 1.0 + 2.0 * 0.7 + 1.5 + 20.0 - 10.0


def test_the_score_is_the_base_score_plus_the_draw() -> None:
    director = RulesDirector(random.Random(0))
    c = candidate(
        1,
        intensity=7,
        waited=3,
        hand_raised_at=T0,
        mentioned=True,
        mention_share=1.0,
        just_spoke=True,
    )

    assert director.score(c, EXACT) == base_score(c, EXACT)


def test_jitter_adds_at_most_one_point() -> None:
    director = RulesDirector(random.Random(5))
    plain = 1.0 + 2.0 * 0.5

    scores = [director.score(candidate(1), DirectorSettings()) for _ in range(200)]

    assert all(plain <= s <= plain + 1.0 for s in scores)
    assert len(set(scores)) > 1


def test_nobody_to_pick() -> None:
    assert pick(Mode.FREE_FLOOR) == []
    assert pick(Mode.TOWN_HALL) == []


def test_free_floor_favours_who_has_waited_longest() -> None:
    assert pick(Mode.FREE_FLOOR, candidate(1, waited=1), candidate(2, waited=4)) == [2]


def test_free_floor_penalises_who_just_spoke() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=5, intensity=10, just_spoke=True),
        candidate(2, waited=1, intensity=0),
    )

    assert chosen == [2]


def test_free_floor_sends_the_mentioned_agent_to_the_front() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=9),
        candidate(2, waited=0, mentioned=True, mention_share=1.0, just_spoke=True),
    )

    assert chosen == [2]


def test_free_floor_counts_a_raised_hand_as_a_hint() -> None:
    chosen = pick(
        Mode.FREE_FLOOR, candidate(1, waited=2), candidate(2, waited=1, hand_raised_at=T0)
    )

    assert chosen == [2]


def test_free_floor_bursts_when_scores_are_within_the_margin() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=3, intensity=5),
        candidate(2, waited=3, intensity=4),
        candidate(3, waited=1),
    )

    assert chosen == [1, 2]


def test_free_floor_bursts_are_capped_at_three() -> None:
    chosen = pick(Mode.FREE_FLOOR, *(candidate(i, waited=2) for i in range(1, 6)))

    assert chosen == [1, 2, 3]


def test_score_uses_the_settings_given() -> None:
    settings = DirectorSettings(
        wait_weight=2.0, intensity_weight=1.0, hand_bonus=3.0, mention_bonus=5.0,
        just_spoke_penalty=4.0, jitter=0,
    )  # fmt: skip
    director = RulesDirector(random.Random(0))
    c = candidate(
        1,
        intensity=10,
        waited=3,
        hand_raised_at=T0,
        mentioned=True,
        mention_share=1.0,
        just_spoke=True,
    )

    assert director.score(c, settings) == 2.0 * 3 + 1.0 * 1.0 + 3.0 + 5.0 - 4.0


def test_burst_size_and_margin_come_from_the_settings() -> None:
    cast = tuple(candidate(i, waited=2) for i in range(1, 6))
    director = RulesDirector(random.Random(0))
    view = FloorView(preset(Mode.FREE_FLOOR, DirectorSettings(jitter=0, burst_max=2)), cast, None)

    assert director.pick(view) == [1, 2]
    no_bursts = FloorView(
        preset(Mode.FREE_FLOOR, DirectorSettings(jitter=0, burst_margin=-1)), cast, None
    )
    assert director.pick(no_bursts) == [1]


def test_the_floor_goes_to_whom_the_chair_called_on_in_every_mode() -> None:
    for mode in Mode:
        chosen = pick(
            mode, candidate(1, waited=9, mentioned=True, mention_share=1.0), candidate(2), floor=2
        )
        assert chosen == [2]


def test_a_floor_given_to_a_non_candidate_is_ignored() -> None:
    assert pick(Mode.FREE_FLOOR, candidate(1), floor=7) == [1]
    assert pick(Mode.CHAIR_LED, candidate(1), floor=7) == []


def test_chair_led_waits_for_the_chair() -> None:
    chosen = pick(
        Mode.CHAIR_LED, candidate(1, waited=9, mentioned=True, mention_share=1.0, hand_raised_at=T0)
    )

    assert chosen == []


def test_town_hall_takes_hands_in_the_order_raised() -> None:
    chosen = pick(
        Mode.TOWN_HALL,
        candidate(1, waited=9),
        candidate(2, hand_raised_at=T0 + timedelta(seconds=5)),
        candidate(3, hand_raised_at=T0),
    )

    assert chosen == [3]


def test_town_hall_lets_a_mention_jump_the_hand_queue() -> None:
    chosen = pick(
        Mode.TOWN_HALL,
        candidate(1, hand_raised_at=T0),
        candidate(2, mentioned=True, mention_share=1.0, just_spoke=True),
    )

    assert chosen == [2]


def test_town_hall_without_hands_or_mentions_takes_the_top_score_alone() -> None:
    chosen = pick(Mode.TOWN_HALL, candidate(1, waited=2), candidate(2, waited=2))

    assert chosen == [1]


def test_candidates_match_phase_1_before_anyone_spoke() -> None:
    cast = (member(1, intensity=8), member(2))
    facts = FloorFacts(total_messages=0, last_seq={}, mentions=())

    found = candidates(cast, facts, beat=0)

    assert [(c.agent_id, c.intensity, c.waited) for c in found] == [(1, 8, 1), (2, 5, 1)]
    assert not any(c.mentioned or c.just_spoke or c.hand_raised_at for c in found)


def test_candidates_match_phase_1_count_waiting_mentions_and_who_just_spoke() -> None:
    cast = (
        member(1, last_picked_beat=1),
        member(2),
        member(3, hand_raised_at=T0),
    )
    facts = FloorFacts(total_messages=2, last_seq={1: 2}, mentions=(MentionFacts(2, 1, 1, 1),))

    by_id = {c.agent_id: c for c in candidates(cast, facts, beat=1)}

    assert (by_id[1].waited, by_id[1].just_spoke) == (0, True)
    assert (by_id[2].waited, by_id[2].mentioned) == (3, True)
    assert by_id[3].waited == 3
    assert by_id[3].mentioned is False
    assert by_id[3].hand_raised_at == T0


@pytest.mark.parametrize(("turn_seq", "waits"), [(0, True), (1, False), (2, False)])
def test_a_mention_waits_until_the_agent_had_a_turn_in_which_it_read_it(
    turn_seq: int, waits: bool
) -> None:
    cast = (member(1), member(2, turn_seq=turn_seq))
    facts = FloorFacts(
        total_messages=2, last_seq={1: 1, 2: 2}, mentions=(MentionFacts(2, 1, 1, 1),)
    )

    by_id = {c.agent_id: c for c in candidates(cast, facts, beat=0)}

    assert by_id[2].mentioned is waits
    assert by_id[2].waited == 0
    assert by_id[1].waited == 1


def test_candidates_match_phase_1_leave_out_snoozed_and_spent_agents_and_show_the_floor() -> None:
    cast = (member(1, snoozed=True), member(2, state=AgentState.SPENT), member(3))
    facts = FloorFacts(total_messages=0, last_seq={}, mentions=())

    view = FloorView(preset(Mode.FREE_FLOOR), candidates(cast, facts, beat=0), floor_agent_id=3)

    assert [c.agent_id for c in view.candidates] == [3]
    assert view.floor_agent_id == 3


def test_dozing_members_are_not_candidates() -> None:
    cast = (member(1, state=AgentState.DOZING), member(2))
    facts = FloorFacts(total_messages=0, last_seq={}, mentions=())

    assert [c.agent_id for c in candidates(cast, facts, beat=0)] == [2]


def test_candidates_match_phase_1_just_spoke_lasts_one_beat() -> None:
    cast = (member(1, last_picked_beat=1),)
    facts = FloorFacts(total_messages=0, last_seq={}, mentions=())

    assert candidates(cast, facts, beat=1)[0].just_spoke is True
    assert candidates(cast, facts, beat=2)[0].just_spoke is False


def test_engagement_ranks_higher() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=2, engagement=2.0),
        candidate(2, waited=2, engagement=8.0),
    )

    assert chosen == [2]


def test_the_right_of_reply_grows_with_contrarianism() -> None:
    director = RulesDirector(random.Random(0))

    for contrarianism, extra in ((0, 1.5), (5, 3.0), (10, 4.5)):
        plain = candidate(1, contrarianism=contrarianism)
        challenged = candidate(1, contrarianism=contrarianism, challenged=True)
        assert director.score(challenged, EXACT) - director.score(plain, EXACT) == extra


def test_the_minority_bonus_needs_fewer_than_half_disagreeing() -> None:
    one_of_three = (report(1, stance=Stance.DISAGREE), report(2), report(3))
    two_of_four = (
        report(1, stance=Stance.DISAGREE),
        report(2, stance=Stance.DISAGREE),
        report(3),
        report(4),
    )

    def minority(found: tuple[ReportFacts, ...]) -> bool:
        facts = FloorFacts(total_messages=0, last_seq={}, mentions=(), reports=found)
        return candidates((member(1),), facts, beat=0)[0].minority

    assert minority(one_of_three) is True
    assert minority(two_of_four) is False


def test_a_mention_of_several_splits_the_bonus() -> None:
    facts = FloorFacts(
        total_messages=1,
        last_seq={},
        mentions=(
            MentionFacts(1, 1, 4, 3),
            MentionFacts(2, 1, 4, 3),
            MentionFacts(3, 1, 4, 3),
        ),
    )

    found = candidates((member(1),), facts, beat=0)[0]

    assert found.mentioned is True
    assert found.mention_share == pytest.approx(1 / 3)


def test_candidates_read_the_last_beats_facts() -> None:
    facts = FloorFacts(
        total_messages=3,
        last_seq={1: 1},
        mentions=(MentionFacts(2, 3, 1, 1),),
        reports=(report(2, 3, challenged=True),),
    )

    by_id = {
        c.agent_id: c for c in candidates((member(1), member(2, engagement=7.5)), facts, beat=1)
    }

    assert (by_id[2].mentioned, by_id[2].mention_share) == (True, 1.0)
    assert (by_id[2].challenged, by_id[2].minority) == (True, False)
    assert by_id[2].engagement == 7.5
    assert by_id[2].contrarianism == 5
    assert by_id[1].challenged is False


def test_candidates_carry_politeness_and_disagreement() -> None:
    blunt = replace(member(1), agent=replace(agent_facts(1), profile=AgentProfile(politeness=2)))
    facts = FloorFacts(
        total_messages=1,
        last_seq={},
        mentions=(),
        reports=(report(1, stance=Stance.DISAGREE), report(2)),
    )

    by_id = {c.agent_id: c for c in candidates((blunt, member(2)), facts, beat=0)}

    assert by_id[1].politeness == 2
    assert by_id[1].disagreed is True
    assert by_id[2].politeness == 5
    assert by_id[2].disagreed is False


def test_no_code_branches_on_the_mode() -> None:
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        if path.is_relative_to(SRC / "modes"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if MODE_BRANCH.search(line):
                offenders.append(f"{path.relative_to(SRC)}:{number}: {line.strip()}")
    assert offenders == []


def test_the_factor_raises_the_minority_bonus_in_early_agreement() -> None:
    in_minority = candidate(1, minority=True)
    outside = candidate(2)

    raised = replace(in_minority, early_agreement=True)

    assert base_score(raised, EXACT) - base_score(in_minority, EXACT) == pytest.approx(
        EXACT.minority_bonus * (EXACT.early_agreement_factor - 1)
    )
    assert base_score(replace(outside, early_agreement=True), EXACT) == base_score(outside, EXACT)


def test_a_remark_counts_in_no_wait() -> None:
    facts = FloorFacts(
        total_messages=3,
        last_seq={1: 1, 2: 3},
        mentions=(),
        remark_seqs=frozenset({2}),
    )

    by_id = {c.agent_id: c for c in candidates((member(1), member(2), member(3)), facts, beat=0)}

    assert (by_id[1].waited, by_id[2].waited, by_id[3].waited) == (1, 0, 3)


def test_candidates_carry_early_agreement() -> None:
    facts = FloorFacts(total_messages=0, last_seq={}, mentions=(), early_agreement=True)

    assert all(c.early_agreement for c in candidates((member(1), member(2)), facts, beat=0))
