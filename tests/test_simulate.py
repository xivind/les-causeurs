"""The simulate command: Director settings tried against a stand-in model, no tokens."""

import io
from dataclasses import fields

from factories import T0
from peewee import SqliteDatabase

from causeurs.cli.simulate import (
    FloorStats,
    floor_stats,
    format_report,
    main,
    parse_args,
    run_simulation,
    settings_from_args,
)
from causeurs.modes.preset import DirectorSettings
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.db import database


def test_every_director_setting_is_an_option_with_its_default() -> None:
    args = parse_args([])

    assert settings_from_args(args) == DirectorSettings()
    assert {f.name for f in fields(DirectorSettings)} <= set(vars(args))
    assert (args.beats, args.intensities, args.mode, args.seed) == (
        100,
        "1,4,7,10",
        "free_floor",
        0,
    )
    assert (args.hand_chance, args.mention_chance) == (0.0, 0.0)


def test_options_override_the_settings() -> None:
    args = parse_args(["--jitter", "0.5", "--burst-max", "2", "--just-spoke-penalty", "4"])

    settings = settings_from_args(args)

    assert settings.jitter == 0.5
    assert settings.burst_max == 2
    assert isinstance(settings.burst_max, int)
    assert settings.just_spoke_penalty == 4.0


def test_floor_stats_with_a_silent_agent() -> None:
    stats = floor_stats({1: [1], 2: [2, 3], 3: [1], 4: [1]}, [1, 2, 3, 4], total=5)

    assert stats.messages == {1: 3, 2: 1, 3: 1, 4: 0}
    assert stats.bursts == 1
    assert (stats.longest_silence, stats.longest_silence_agent) == (5, 4)
    assert stats.repeats == 1
    assert stats.ratio is None


def test_floor_stats_ratio_and_ties() -> None:
    stats = floor_stats({1: [1], 2: [2], 3: [1]}, [1, 2], total=3)

    assert stats.ratio == 2.0
    assert (stats.longest_silence, stats.longest_silence_agent) == (1, 1)
    assert stats.repeats == 0


def test_format_report(db: SqliteDatabase) -> None:
    agents = [
        agent_facts(Agent.create(name="Agent 1", model="m", intensity=1, created_at=T0)),
        agent_facts(Agent.create(name="Agent 2", model="m", intensity=10, created_at=T0)),
    ]
    stats = FloorStats(
        messages={agents[0].id: 4, agents[1].id: 8}, bursts=2, longest_silence=3,
        longest_silence_agent=agents[0].id, repeats=0, ratio=2.0,
    )  # fmt: skip

    report = format_report(parse_args(["--beats", "10", "--seed", "7"]), agents, stats)

    assert report == (
        "Simulated 10 beats, free floor, seed 7\n"
        "Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 20.0, "
        "just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3\n"
        "\n"
        "Agent      Intensity  Messages\n"
        "Agent 1            1         4\n"
        "Agent 2           10         8\n"
        "\n"
        "Bursts: 2 of 10 beats (20%)\n"
        "Longest silence: 3 beats (Agent 1)\n"
        "Spoke in two beats running: 0 times\n"
        "Busiest to quietest: 2.00"
    )


def test_report_says_when_someone_never_spoke(db: SqliteDatabase) -> None:
    agent = agent_facts(Agent.create(name="Agent 1", model="m", created_at=T0))
    stats = FloorStats({agent.id: 0}, 0, 5, agent.id, 0, None)

    assert format_report(parse_args(["--beats", "5"]), [agent], stats).endswith(
        "Busiest to quietest: someone never spoke"
    )


async def test_run_simulation_with_the_defaults(db: SqliteDatabase) -> None:
    agents, stats = await run_simulation(parse_args(["--beats", "30"]))

    assert [a.name for a in agents] == ["Agent 1", "Agent 2", "Agent 3", "Agent 4"]
    assert [a.profile.intensity for a in agents] == [1, 4, 7, 10]
    assert sum(stats.messages.values()) >= 30
    assert stats.repeats == 0
    assert min(stats.messages.values()) > 0


async def test_without_penalty_or_waiting_the_most_intense_holds_the_floor(
    db: SqliteDatabase,
) -> None:
    args = parse_args(["--beats", "30", "--just-spoke-penalty", "0", "--wait-weight", "0"])

    agents, stats = await run_simulation(args)

    assert stats.repeats > 0
    assert max(stats.messages, key=stats.messages.__getitem__) == agents[-1].id


def test_main_prints_the_report() -> None:
    out = io.StringIO()

    try:
        assert main(["--beats", "10", "--intensities", "5,5"], out) == 0
    finally:
        database.close()

    lines = out.getvalue().splitlines()
    assert lines[0] == "Simulated 10 beats, free floor, seed 0"
    assert "Agent 2" in out.getvalue()
    assert any(line.startswith("Bursts: ") for line in lines)
