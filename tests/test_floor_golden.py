"""Pins the floor phase 1 shared, character for character, through the simulate command."""

import io

import pytest

from causeurs.cli.simulate import main

CASES: list[tuple[list[str], str]] = [
    (
        ["--beats", "200", "--seed", "0"],
        """\
Simulated 200 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 0, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.5, sharp-ears-from 7.0, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3

Agent      Intensity  Messages
Agent 1            1        44
Agent 2            4        51
Agent 3            7        60
Agent 4           10        67

Bursts: 20 of 200 beats (10%)
Longest silence: 6 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.52
Listen calls: 620
Dozed off: 0 times
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "200",
            "--seed",
            "3",
            "--mode",
            "town_hall",
            "--hand-chance",
            "0.3",
            "--mention-chance",
            "0.2",
        ],
        """\
Simulated 200 beats, town hall, seed 3
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 0, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.5, sharp-ears-from 7.0, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3

Agent      Intensity  Messages
Agent 1            1        48
Agent 2            4        40
Agent 3            7        57
Agent 4           10        55

Bursts: 0 of 200 beats (0%)
Longest silence: 12 beats (Agent 2)
Spoke in two beats running: 53 times
Busiest to quietest: 1.43
Listen calls: 600
Dozed off: 0 times
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "120",
            "--seed",
            "7",
            "--hand-chance",
            "0.2",
            "--mention-chance",
            "0.3",
            "--jitter",
            "0.5",
        ],
        """\
Simulated 120 beats, free floor, seed 7
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 0.5, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 0, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.5, sharp-ears-from 7.0, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3

Agent      Intensity  Messages
Agent 1            1        25
Agent 2            4        35
Agent 3            7        32
Agent 4           10        34

Bursts: 6 of 120 beats (5%)
Longest silence: 6 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.40
Listen calls: 366
Dozed off: 0 times
""",  # noqa: E501  # the exact report text
    ),
]


@pytest.mark.parametrize(("argv", "expected"), CASES)
def test_simulate_shares_the_floor_as_in_phase_1(argv: list[str], expected: str) -> None:
    out = io.StringIO()
    assert main(argv, out=out) == 0
    assert out.getvalue() == expected
