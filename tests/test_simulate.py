"""The simulate command: Director settings tried against a stand-in model, no tokens."""

import io
import json
import random
import subprocess
import sys
from dataclasses import fields

from factories import T0
from peewee import SqliteDatabase

from causeurs.cli.simulate import (
    LISTENER_DEFAULTS,
    FloorStats,
    SimulationResult,
    arc_counts,
    engagement_from_args,
    floor_beats,
    floor_stats,
    format_report,
    main,
    named_next,
    parse_args,
    run_simulation,
    settings_from_args,
)
from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.facts.enums import AuthorKind, Mode, Phase, Problem
from causeurs.facts.records import EpisodeFacts, MessageFacts, SalonStateFacts
from causeurs.llm.simulated import _choose
from causeurs.modes import PRESETS
from causeurs.modes.preset import DirectorSettings
from causeurs.rules.engagement import EngagementSettings
from causeurs.store.agents import Agent, agent_facts
from causeurs.store.db import database
from causeurs.store.salon import Salon, messages
from causeurs.texts.guard import GUARD_HEAD
from causeurs.texts.prompt import mode_in_a_sentence
from causeurs.texts.simulate import OUTBURST_TEXT
from causeurs.wiring import ListenerOptions, SimulatedModelClient, SpeakerOptions


def test_a_mode_in_a_sentence() -> None:
    assert mode_in_a_sentence(Mode.FREE_FLOOR) == "free floor"
    assert mode_in_a_sentence(Mode.TOWN_HALL) == "town hall"
    assert mode_in_a_sentence(Mode.BABYLON) == "Babylon"
    assert mode_in_a_sentence(Mode.MONTAIGNE) == "Montaigne"
    assert mode_in_a_sentence(Mode.CHAIR_LED) == "Chair-led"


def test_every_director_setting_is_an_option_with_its_default() -> None:
    args = parse_args([])

    assert settings_from_args(args) == PRESETS[Mode.FREE_FLOOR].director
    assert {f.name for f in fields(DirectorSettings)} <= set(vars(args))
    assert (args.beats, args.intensities, args.mode, args.seed) == (
        100,
        "1,4,7,10",
        "free_floor",
        0,
    )
    assert (args.hand_chance, args.mention_chance) == (0.0, 0.0)


def test_every_engagement_setting_is_an_option_with_its_default() -> None:
    args = parse_args([])

    assert engagement_from_args(args) == EngagementSettings()
    assert {f.name for f in fields(EngagementSettings)} <= set(vars(args))


def test_every_listener_chance_is_an_option_with_its_default() -> None:
    args = parse_args([])

    for key, value in LISTENER_DEFAULTS.items():
        assert getattr(args, f"{key}_chance") == value


def test_choose() -> None:
    chances = (("a", 0.2), ("b", 0.3))

    assert _choose(0.1, chances, "c") == "a"
    assert _choose(0.3, chances, "c") == "b"
    assert _choose(0.6, chances, "c") == "c"


def test_options_override_the_settings() -> None:
    args = parse_args(["--jitter", "0.5", "--burst-max", "2", "--just-spoke-penalty", "4"])

    settings = settings_from_args(args)

    assert settings.jitter == 0.5
    assert settings.burst_max == 2
    assert isinstance(settings.burst_max, int)
    assert settings.just_spoke_penalty == 4.0


def test_the_director_options_default_to_the_modes_preset() -> None:
    montaigne = PRESETS[Mode.MONTAIGNE].director
    assert settings_from_args(parse_args(["--mode", "montaigne"])) == montaigne
    overridden = settings_from_args(parse_args(["--mode", "montaigne", "--burst-max", "2"]))
    assert overridden.burst_max == 2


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


def message(seq: int, author: int, beat: int, mentions: tuple[int, ...] = ()) -> MessageFacts:
    return MessageFacts(
        seq=seq,
        author_kind=AuthorKind.AGENT,
        author_id=author,
        author_name=f"Agent {author}",
        text="A line.",
        quote_seq=None,
        beat=beat,
        mention_ids=mentions,
    )


def test_named_spoke_next() -> None:
    lines = [
        message(1, 1, 1, mentions=(2,)),
        message(2, 2, 2),
        message(3, 3, 2, mentions=(4,)),
        message(4, 5, 3),
        message(5, 1, 3, mentions=(3,)),
    ]

    assert named_next(lines, 3) == (1, 2)
    assert named_next([message(1, 1, 1)], 1) == (0, 0)


def test_format_report(db: SqliteDatabase) -> None:
    agents = [
        agent_facts(Agent.create(name="Agent 1", model="m", intensity=1, created_at=T0)),
        agent_facts(Agent.create(name="Agent 2", model="m", intensity=10, created_at=T0)),
    ]
    stats = FloorStats(
        messages={agents[0].id: 4, agents[1].id: 8}, bursts=2, longest_silence=3,
        longest_silence_agent=agents[0].id, repeats=0, ratio=2.0,
    )  # fmt: skip
    result = SimulationResult(
        agents,
        stats,
        listen_calls=7,
        dozes=1,
        sharpened=0,
        interjections=0,
        outbursts=0,
        named_spoke_next=(0, 0),
        arc=arc_counts([], []),
    )

    report = format_report(parse_args(["--beats", "10", "--seed", "7"]), result)

    assert report == (
        "Simulated 10 beats, free floor, seed 7\n"
        "Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, "
        "just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, "
        "engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, "
        "interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, "
        "interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, "
        "outburst-intensity-min 5, "
        "outburst-cooldown 5, early-agreement-factor 2.0\n"
        "Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, "
        "doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, "
        "wake-engagement 5.0, awake-min 2\n"
        "Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, "
        "servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, "
        "forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, "
        "personal-chance 0.0\n"
        "Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1\n"
        "\n"
        "Agent      Intensity  Messages\n"
        "Agent 1            1         4\n"
        "Agent 2           10         8\n"
        "\n"
        "Bursts: 2 of 10 beats (20%)\n"
        "Longest silence: 3 beats (Agent 1)\n"
        "Spoke in two beats running: 0 times\n"
        "Busiest to quietest: 2.00\n"
        "Listen calls: 7\n"
        "Dozed off: 1 times\n"
        "Sharpened ears: 0 times\n"
        "Interjections: 0\n"
        "Outbursts: 0\n"
        "Named spoke next: no mentions\n"
        "Phases: opening 0, exploring 0, debate 0, converging 0\n"
        "Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0\n"
        "Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0"
    )


def test_report_says_when_someone_never_spoke(db: SqliteDatabase) -> None:
    agent = agent_facts(Agent.create(name="Agent 1", model="m", created_at=T0))
    stats = FloorStats({agent.id: 0}, 0, 5, agent.id, 0, None)
    result = SimulationResult(
        [agent],
        stats,
        listen_calls=0,
        dozes=0,
        sharpened=0,
        interjections=0,
        outbursts=0,
        named_spoke_next=(0, 0),
        arc=arc_counts([], []),
    )

    report = format_report(parse_args(["--beats", "5"]), result)
    assert report.endswith(
        "Dozed off: 0 times\n"
        "Sharpened ears: 0 times\n"
        "Interjections: 0\n"
        "Outbursts: 0\n"
        "Named spoke next: no mentions\n"
        "Phases: opening 0, exploring 0, debate 0, converging 0\n"
        "Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0\n"
        "Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0"
    )
    assert "Busiest to quietest: someone never spoke" in report.splitlines()


async def test_run_simulation_with_the_defaults(db: SqliteDatabase) -> None:
    result = await run_simulation(parse_args(["--beats", "30"]))

    assert [a.name for a in result.agents] == ["Agent 1", "Agent 2", "Agent 3", "Agent 4"]
    assert [a.profile.intensity for a in result.agents] == [1, 4, 7, 10]
    assert sum(result.floor.messages.values()) >= 30
    assert result.floor.repeats == 0
    assert min(result.floor.messages.values()) > 0


async def test_a_low_relevance_agent_dozes(db: SqliteDatabase) -> None:
    result = await run_simulation(
        parse_args(["--relevances", "0,6,6,6", "--relevance-noise", "0", "--beats", "60"])
    )

    assert result.dozes > 0


async def test_a_blunt_contrary_cast_cuts_in(db: SqliteDatabase) -> None:
    result = await run_simulation(
        parse_args(
            [
                "--politeness",
                "2",
                "--contrarianism",
                "8",
                "--challenge-chance",
                "0.5",
                "--beats",
                "30",
            ]
        )
    )

    assert result.interjections > 0


async def test_outbursts_stay_off_the_floor_figures(db: SqliteDatabase) -> None:
    result = await run_simulation(
        parse_args(
            [
                "--relevances",
                "9",
                "--relevance-noise",
                "0",
                "--challenge-chance",
                "0.5",
                "--beats",
                "30",
            ]
        )
    )

    stored = messages(Salon.select().get().id)
    on_the_floor = [message for message in stored if not message.text.startswith("Outburst ")]
    assert result.outbursts > 0
    assert sum(result.floor.messages.values()) == len(on_the_floor)


async def test_several_names_per_mention(db: SqliteDatabase) -> None:
    await run_simulation(
        parse_args(
            [
                "--intensities",
                "5,5,5,5",
                "--mention-chance",
                "1",
                "--mention-names",
                "4",
                "--beats",
                "10",
            ]
        )
    )

    stored = messages(Salon.select().get().id)
    floor = [line for line in stored if not line.text.startswith("Outburst ")]
    assert floor
    for line in floor:
        assert len(line.mention_ids) == 3
        assert line.author_id not in line.mention_ids


async def test_without_penalty_or_waiting_the_most_intense_holds_the_floor(
    db: SqliteDatabase,
) -> None:
    args = parse_args(["--beats", "30", "--just-spoke-penalty", "0", "--wait-weight", "0"])

    result = await run_simulation(args)

    assert result.floor.repeats > 0
    busiest = max(result.floor.messages, key=result.floor.messages.__getitem__)
    assert busiest == result.agents[-1].id


def test_the_module_runs_as_a_command() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "causeurs.cli.simulate", "--beats", "3"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.splitlines()[0] == "Simulated 3 beats, free floor, seed 0"
    assert "Phases: " in result.stdout


def test_simulate_runs_montaigne_as_a_command() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "causeurs.cli.simulate", "--mode", "montaigne", "--beats", "3"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.splitlines()[0] == "Simulated 3 beats, Montaigne, seed 0"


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


async def test_the_stand_in_model_passes_every_message() -> None:
    model = SimulatedModelClient(
        ["Sally Fisher"],
        random.Random(0),
        SpeakerOptions(hand_chance=0.0, mention_chance=0.0, mention_names=1),
        ListenerOptions(
            levels=(5,),
            noise=0,
            challenge_chance=0.0,
            servile_chance=0.0,
            disagree_chance=0.0,
            neither_chance=0.0,
            moved_chance=0.0,
            forks_chance=0.0,
            repeats_chance=0.0,
            ignores_chance=0.0,
            sharp_chance=0.0,
            personal_chance=0.0,
        ),
    )
    guard = ChatRequest(
        model="m",
        messages=(ChatMessage("system", GUARD_HEAD), ChatMessage("user", "A line.")),
        temperature=0.0,
        max_tokens=50,
    )

    result = await model.chat(guard)

    assert result.text == '{"verdict": "pass"}'
    assert (result.prompt_tokens, result.completion_tokens) == (0, 0)
    assert model.calls == 0


def listener_client(servile_chance: float) -> SimulatedModelClient:
    """A stand-in whose only chance to challenge is the servile one."""
    return SimulatedModelClient(
        ["Sally Fisher"],
        random.Random(0),
        SpeakerOptions(hand_chance=0.0, mention_chance=0.0, mention_names=1),
        ListenerOptions(
            levels=(5,),
            noise=0,
            challenge_chance=1.0,
            servile_chance=servile_chance,
            disagree_chance=0.0,
            neither_chance=0.0,
            moved_chance=0.0,
            forks_chance=0.0,
            repeats_chance=0.0,
            ignores_chance=0.0,
            sharp_chance=0.0,
            personal_chance=0.0,
        ),
    )


async def test_an_agreeing_report_is_challenged_only_by_the_servile_chance() -> None:
    request = ChatRequest(
        model="m",
        messages=(
            ChatMessage("system", "Name: Sally Fisher"),
            ChatMessage("user", "The salon."),
            ChatMessage("user", "You are listening, Sally Fisher. New: #1, #2."),
        ),
        temperature=0.0,
        max_tokens=100,
    )

    plain = json.loads((await listener_client(0.0).chat(request)).text)
    servile = json.loads((await listener_client(1.0).chat(request)).text)

    assert [(report["stance"], report["challenged"]) for report in plain["reports"]] == [
        ("agree", False),
        ("agree", False),
    ]
    assert [(report["stance"], report["challenged"]) for report in servile["reports"]] == [
        ("agree", True),
        ("agree", True),
    ]


def test_floor_beats_leave_remarks_and_outbursts_out() -> None:
    lines = [
        message(1, 1, 1),
        MessageFacts(
            seq=2,
            author_kind=AuthorKind.AGENT,
            author_id=2,
            author_name="Agent 2",
            text=f"{OUTBURST_TEXT}from Agent 2",
            quote_seq=None,
            beat=1,
        ),
        MessageFacts(
            seq=3,
            author_kind=AuthorKind.RAPPORTEUR,
            author_id=3,
            author_name="Rapporteur",
            text="A remark.",
            quote_seq=None,
            beat=1,
        ),
        MessageFacts(
            seq=4,
            author_kind=AuthorKind.CHAIR,
            author_id=None,
            author_name="The Chair",
            text="A word.",
            quote_seq=None,
            beat=2,
        ),
    ]

    assert floor_beats(lines) == {1: [1]}


def a_state(seq: int, phase: Phase, episodes: tuple[EpisodeFacts, ...] = ()) -> SalonStateFacts:
    """The salon's state after that message, with the given phase and episodes."""
    return SalonStateFacts(
        message_seq=seq,
        phase=phase,
        taking_sides=0.0,
        disagreement=0.0,
        heat=0.0,
        stage=1,
        moved_since_debate=False,
        answers=1.0,
        forks=0.0,
        repeats=0.0,
        ignores=0.0,
        servile=0,
        episodes=episodes,
    )


def test_arc_counts() -> None:
    states = [
        a_state(1, Phase.OPENING, (EpisodeFacts(Problem.CIRCLING, 1, 1),)),
        a_state(2, Phase.DEBATE, (EpisodeFacts(Problem.CIRCLING, 1, 2),)),
        a_state(3, Phase.DEBATE),
    ]

    counts = arc_counts(states, [Problem.CIRCLING, None])

    assert counts.phases == {
        Phase.OPENING: 1,
        Phase.EXPLORING: 0,
        Phase.DEBATE: 2,
        Phase.CONVERGING: 0,
    }
    assert counts.episodes == {
        Problem.EARLY_AGREEMENT: 0,
        Problem.CIRCLING: 1,
        Problem.SCATTERING: 0,
        Problem.OVER_CEILING: 0,
    }
    assert counts.remarks == {
        Problem.EARLY_AGREEMENT: 0,
        Problem.CIRCLING: 1,
        Problem.SCATTERING: 0,
        Problem.OVER_CEILING: 0,
        None: 1,
    }
