"""Pins the floor phase 1 shared, character for character, through the simulate command."""

import io

import pytest

from causeurs.cli.simulate import main

CASES: list[tuple[list[str], str]] = [
    (
        ["--beats", "200", "--seed", "0"],
        """\
Simulated 200 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3

Agent      Intensity  Messages
Agent 1            1        52
Agent 2            4        59
Agent 3            7        64
Agent 4           10        72

Bursts: 46 of 200 beats (23%)
Longest silence: 4 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.38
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3

Agent      Intensity  Messages
Agent 1            1        51
Agent 2            4        48
Agent 3            7        46
Agent 4           10        55

Bursts: 0 of 200 beats (0%)
Longest silence: 10 beats (Agent 4)
Spoke in two beats running: 40 times
Busiest to quietest: 1.20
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
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, just-spoke-penalty 10.0, jitter 0.5, burst-margin 0.25, burst-max 3

Agent      Intensity  Messages
Agent 1            1        29
Agent 2            4        34
Agent 3            7        34
Agent 4           10        41

Bursts: 17 of 120 beats (14%)
Longest silence: 6 beats (Agent 2)
Spoke in two beats running: 2 times
Busiest to quietest: 1.41
""",  # noqa: E501  # the exact report text
    ),
]


@pytest.mark.parametrize(("argv", "expected"), CASES)
def test_simulate_shares_the_floor_as_in_phase_1(argv: list[str], expected: str) -> None:
    out = io.StringIO()
    assert main(argv, out=out) == 0
    assert out.getvalue() == expected
