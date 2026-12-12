"""The rules Director. jitter=0 makes picks exact; the simulations cover the random part."""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from causeurs.director import Candidate, DirectorSettings, RoomView, RulesDirector
from causeurs.facts.enums import Mode

T0 = datetime(2026, 12, 5, tzinfo=UTC)


def candidate(agent_id: int, **fields: Any) -> Candidate:
    """A candidate with intensity 5, waited 1, no hand, not mentioned, not just spoken."""
    plain = Candidate(agent_id, intensity=5, waited=1, hand_raised_at=None,
                      mentioned=False, just_spoke=False)  # fmt: skip
    return replace(plain, **fields)


EXACT = DirectorSettings(jitter=0)


def pick(mode: Mode, *candidates: Candidate, floor: int | None = None) -> list[int]:
    director = RulesDirector(random.Random(0), EXACT)
    return director.pick(RoomView(mode=mode, candidates=candidates, floor_agent_id=floor))


def test_default_settings() -> None:
    assert DirectorSettings() == DirectorSettings(
        wait_weight=1.0, intensity_weight=2.0, hand_bonus=1.5, mention_bonus=20.0,
        just_spoke_penalty=10.0, jitter=1.0, burst_margin=0.25, burst_max=3,
    )  # fmt: skip
    assert RulesDirector(random.Random(0)).settings == DirectorSettings()


def test_score_follows_the_formula() -> None:
    director = RulesDirector(random.Random(0), EXACT)
    c = candidate(1, intensity=7, waited=3, hand_raised_at=T0, mentioned=True, just_spoke=True)

    assert director.score(c) == 3 * 1.0 + 2.0 * 0.7 + 1.5 + 20.0 - 10.0


def test_jitter_adds_at_most_one_point() -> None:
    director = RulesDirector(random.Random(5))
    plain = 1.0 + 2.0 * 0.5

    scores = [director.score(candidate(1)) for _ in range(200)]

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
        candidate(2, waited=0, mentioned=True, just_spoke=True),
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
    director = RulesDirector(random.Random(0), settings)
    c = candidate(1, intensity=10, waited=3, hand_raised_at=T0, mentioned=True, just_spoke=True)

    assert director.score(c) == 2.0 * 3 + 1.0 * 1.0 + 3.0 + 5.0 - 4.0


def test_burst_size_and_margin_come_from_the_settings() -> None:
    candidates = (candidate(i, waited=2) for i in range(1, 6))
    director = RulesDirector(random.Random(0), DirectorSettings(jitter=0, burst_max=2))
    view = RoomView(mode=Mode.FREE_FLOOR, candidates=tuple(candidates), floor_agent_id=None)

    assert director.pick(view) == [1, 2]
    no_bursts = RulesDirector(random.Random(0), DirectorSettings(jitter=0, burst_margin=-1))
    assert no_bursts.pick(view) == [1]


def test_the_floor_goes_to_whom_the_chair_called_on_in_every_mode() -> None:
    for mode in Mode:
        chosen = pick(mode, candidate(1, waited=9, mentioned=True), candidate(2), floor=2)
        assert chosen == [2]


def test_a_floor_given_to_a_non_candidate_is_ignored() -> None:
    assert pick(Mode.FREE_FLOOR, candidate(1), floor=7) == [1]
    assert pick(Mode.CHAIR_LED, candidate(1), floor=7) == []


def test_chair_led_waits_for_the_chair() -> None:
    chosen = pick(Mode.CHAIR_LED, candidate(1, waited=9, mentioned=True, hand_raised_at=T0))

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
        candidate(2, mentioned=True, just_spoke=True),
    )

    assert chosen == [2]


def test_town_hall_without_hands_or_mentions_takes_the_top_score_alone() -> None:
    chosen = pick(Mode.TOWN_HALL, candidate(1, waited=2), candidate(2, waited=2))

    assert chosen == [1]
