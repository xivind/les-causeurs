"""Pins the floor phase 1 shared, character for character, through the simulate command."""

import io

import pytest

from causeurs.cli.simulate import main

CASES: list[tuple[list[str], str]] = [
    (
        ["--beats", "200", "--seed", "0"],
        """\
Simulated 200 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        45
Agent 2            4        51
Agent 3            7        57
Agent 4           10        67

Bursts: 19 of 200 beats (10%)
Longest silence: 6 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.49
Listen calls: 624
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 2
Named spoke next: no mentions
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        46
Agent 2            4        53
Agent 3            7        48
Agent 4           10        53

Bursts: 0 of 200 beats (0%)
Longest silence: 15 beats (Agent 4)
Spoke in two beats running: 57 times
Busiest to quietest: 1.15
Listen calls: 611
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 4
Named spoke next: 30 of 30 beats with a mention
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 0.5, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        28
Agent 2            4        34
Agent 3            7        32
Agent 4           10        38

Bursts: 12 of 120 beats (10%)
Longest silence: 6 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.36
Listen calls: 380
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 3
Named spoke next: 26 of 31 beats with a mention
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "60",
            "--seed",
            "1",
            "--mode",
            "babylon",
            "--intensities",
            "1,3,5,7,10",
            "--politeness",
            "2,5,8,2,5",
            "--contrarianism",
            "8,5,3,9,5",
            "--mention-chance",
            "0.5",
            "--hand-chance",
            "0.2",
            "--challenge-chance",
            "0.3",
        ],
        """\
Simulated 60 beats, Babylon, seed 1
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.3, mention-bonus 1.0, just-spoke-penalty 1.0, jitter 1.0, burst-margin 2.0, burst-max 4, engagement-weight 2.0, challenge-bonus 0.0, minority-bonus 2.0, interjection-max 3, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 3, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5,5, relevance-noise 3, challenge-chance 0.3, disagree-chance 0.3
Agents: politeness 2,5,8,2,5, contrarianism 8,5,3,9,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        41
Agent 2            3        28
Agent 3            5        26
Agent 4            7        44
Agent 5           10        32

Bursts: 57 of 60 beats (95%)
Longest silence: 3 beats (Agent 1)
Spoke in two beats running: 70 times
Busiest to quietest: 1.69
Listen calls: 464
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 69
Outbursts: 12
Named spoke next: 40 of 48 beats with a mention
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "60",
            "--seed",
            "2",
            "--mode",
            "montaigne",
            "--mention-chance",
            "0.5",
            "--hand-chance",
            "0.2",
            "--challenge-chance",
            "0.3",
        ],
        """\
Simulated 60 beats, Montaigne, seed 2
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.3, disagree-chance 0.3
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        12
Agent 2            4        18
Agent 3            7        16
Agent 4           10        14

Bursts: 0 of 60 beats (0%)
Longest silence: 7 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.50
Listen calls: 193
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 5
Named spoke next: 16 of 20 beats with a mention
""",  # noqa: E501  # the exact report text
    ),
]


@pytest.mark.parametrize(("argv", "expected"), CASES)
def test_simulate_shares_the_floor_as_in_phase_1(argv: list[str], expected: str) -> None:
    out = io.StringIO()
    assert main(argv, out=out) == 0
    assert out.getvalue() == expected
