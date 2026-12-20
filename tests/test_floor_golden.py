"""Pins the floor phase 1 shared, character for character, through the simulate command."""

import io

import pytest

from causeurs.cli.simulate import main

CASES: list[tuple[list[str], str]] = [
    (
        ["--beats", "200", "--seed", "0"],
        """\
Simulated 200 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        50
Agent 2            4        55
Agent 3            7        55
Agent 4           10        65

Bursts: 25 of 200 beats (12%)
Longest silence: 8 beats (Agent 3)
Spoke in two beats running: 0 times
Busiest to quietest: 1.30
Listen calls: 701
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 32
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 254, converging 0
Episodes: early agreement 0, circling 0, scattering 2, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        44
Agent 2            4        54
Agent 3            7        50
Agent 4           10        52

Bursts: 0 of 200 beats (0%)
Longest silence: 12 beats (Agent 3)
Spoke in two beats running: 47 times
Busiest to quietest: 1.23
Listen calls: 656
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 20
Named spoke next: 30 of 30 beats with a mention
Phases: opening 5, exploring 0, debate 215, converging 0
Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 0.5, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        33
Agent 2            4        29
Agent 3            7        35
Agent 4           10        31

Bursts: 8 of 120 beats (7%)
Longest silence: 7 beats (Agent 4)
Spoke in two beats running: 0 times
Busiest to quietest: 1.21
Listen calls: 415
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 17
Named spoke next: 28 of 31 beats with a mention
Phases: opening 3, exploring 0, debate 142, converging 0
Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.3, mention-bonus 1.0, just-spoke-penalty 1.0, jitter 1.0, burst-margin 2.0, burst-max 4, engagement-weight 2.0, challenge-bonus 0.0, minority-bonus 2.0, interjection-max 3, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 0, outburst-max 3, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 1.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5,5, relevance-noise 3, challenge-chance 0.3, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 2,5,8,2,5, contrarianism 8,5,3,9,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        54
Agent 2            3        28
Agent 3            5        24
Agent 4            7        50
Agent 5           10        29

Bursts: 58 of 60 beats (97%)
Longest silence: 5 beats (Agent 3)
Spoke in two beats running: 92 times
Busiest to quietest: 2.25
Listen calls: 472
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 94
Outbursts: 18
Named spoke next: 30 of 38 beats with a mention
Phases: opening 4, exploring 0, debate 199, converging 0
Episodes: early agreement 0, circling 0, scattering 2, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.3, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        13
Agent 2            4        11
Agent 3            7        16
Agent 4           10        20

Bursts: 0 of 60 beats (0%)
Longest silence: 7 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.82
Listen calls: 189
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 3
Named spoke next: 19 of 22 beats with a mention
Phases: opening 3, exploring 0, debate 60, converging 0
Episodes: early agreement 0, circling 0, scattering 1, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "40",
            "--seed",
            "0",
            "--disagree-chance",
            "0.1",
            "--neither-chance",
            "0.2",
        ],
        """\
Simulated 40 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.1, neither-chance 0.2, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         8
Agent 2            4        13
Agent 3            7        12
Agent 4           10        12

Bursts: 5 of 40 beats (12%)
Longest silence: 6 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.62
Listen calls: 133
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 0
Named spoke next: no mentions
Phases: opening 3, exploring 6, debate 0, converging 36
Episodes: early agreement 2, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 2, circling 0, scattering 0, over ceiling 0, midpoint 0
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "40",
            "--seed",
            "0",
            "--mode",
            "montaigne",
            "--repeats-chance",
            "0.6",
            "--forks-chance",
            "0",
        ],
        """\
Simulated 40 beats, Montaigne, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.0, repeats-chance 0.6, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         9
Agent 2            4        10
Agent 3            7         8
Agent 4           10        13

Bursts: 0 of 40 beats (0%)
Longest silence: 5 beats (Agent 3)
Spoke in two beats running: 0 times
Busiest to quietest: 1.62
Listen calls: 138
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 4
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 41, converging 0
Episodes: early agreement 0, circling 2, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 2, scattering 0, over ceiling 0, midpoint 0
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "40",
            "--seed",
            "0",
            "--mode",
            "montaigne",
            "--forks-chance",
            "0.6",
        ],
        """\
Simulated 40 beats, Montaigne, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.6, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         9
Agent 2            4        10
Agent 3            7         8
Agent 4           10        13

Bursts: 0 of 40 beats (0%)
Longest silence: 5 beats (Agent 3)
Spoke in two beats running: 0 times
Busiest to quietest: 1.62
Listen calls: 138
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 4
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 41, converging 0
Episodes: early agreement 0, circling 0, scattering 4, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 2, over ceiling 0, midpoint 0
""",  # noqa: E501  # the exact report text
    ),
    (
        [
            "--beats",
            "40",
            "--seed",
            "0",
            "--mode",
            "montaigne",
            "--personal-chance",
            "0.3",
        ],
        """\
Simulated 40 beats, Montaigne, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.3
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         9
Agent 2            4        10
Agent 3            7        10
Agent 4           10        11

Bursts: 0 of 40 beats (0%)
Longest silence: 5 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.22
Listen calls: 149
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 3
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 40, converging 0
Episodes: early agreement 0, circling 0, scattering 1, over ceiling 5
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 5, midpoint 0
""",  # noqa: E501  # the exact report text
    ),
    (
        ["--beats", "60", "--seed", "0", "--politeness", "5,2,5,5", "--contrarianism", "5,9,5,5"],
        """\
Simulated 60 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,2,5,5, contrarianism 5,9,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        15
Agent 2            4        24
Agent 3            7        18
Agent 4           10        20

Bursts: 15 of 60 beats (25%)
Longest silence: 6 beats (Agent 3)
Spoke in two beats running: 5 times
Busiest to quietest: 1.60
Listen calls: 232
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 10
Outbursts: 7
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 81, converging 0
Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
""",  # noqa: E501  # the exact report text
    ),
]


@pytest.mark.parametrize(("argv", "expected"), CASES)
def test_simulate_shares_the_floor_as_in_phase_1(argv: list[str], expected: str) -> None:
    out = io.StringIO()
    assert main(argv, out=out) == 0
    assert out.getvalue() == expected
