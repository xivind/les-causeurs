"""The terminal demo, run against the fake model client."""

import io
import json
import random
import subprocess
import sys

import pytest
from fakes import FakeClock, FakeModelClient, agent_name

from causeurs.cli.demo import format_update, main, parse_args, run_demo
from causeurs.facts.enums import AgentKind
from causeurs.hub import SalonUpdate, StatusUpdate, Toast
from causeurs.modes.preset import DirectorSettings
from causeurs.store.agents import Agent
from causeurs.store.salon import Salon
from causeurs.texts.demo import DEFAULT_TOPIC, PERSONAS
from causeurs.wiring import build_in_memory


def test_parse_args_defaults() -> None:
    args = parse_args(["--model", "some-model"])

    assert args.model == "some-model"
    assert args.topic == DEFAULT_TOPIC
    assert args.cap == 30_000
    assert args.beats == 12
    assert args.mode == "free_floor"
    assert DEFAULT_TOPIC == "The practical implications of Ogden and Richards's triangle of meaning"


def test_the_mode_is_an_option() -> None:
    assert parse_args(["--model", "m", "--mode", "babylon"]).mode == "babylon"
    with pytest.raises(SystemExit):
        parse_args(["--model", "m", "--mode", "nonsense"])


def test_the_guard_model_is_an_option() -> None:
    assert parse_args(["--model", "m"]).guard_model is None
    assert parse_args(["--model", "m", "--guard-model", "small"]).guard_model == "small"


def test_model_is_required() -> None:
    with pytest.raises(SystemExit):
        parse_args([])


def test_format_update() -> None:
    def update(event_kind: str, **payload: object) -> SalonUpdate:
        return SalonUpdate(salon_id=1, seq=1, kind=event_kind, payload=payload)

    def status(status_kind: str, **payload: object) -> StatusUpdate:
        return StatusUpdate(salon_id=1, kind=status_kind, payload=payload)

    assert (
        format_update(update("message", seq=3, author_name="Ida Holm", text="Yes.", quote_seq=None))
        == "#3 Ida Holm: Yes."
    )
    assert (
        format_update(update("message", seq=4, author_name="Tom Berg", text="No.", quote_seq=3))
        == "#4 Tom Berg (quoting #3): No."
    )
    assert (
        format_update(update("reaction", author_name="Ida Holm", emoji="🤔", message_seq=4))
        == "    Ida Holm reacted 🤔 to #4"
    )
    assert format_update(status("hand", agent_name="Tom Berg", raised=True)) == (
        "    Tom Berg raised a hand"
    )
    assert format_update(status("hand", agent_name="Tom Berg", raised=False)) is None
    assert format_update(status("salon_state", state="paused")) == "Salon paused."
    assert format_update(status("phase", phase="debate", message_seq=3)) == (
        "The salon moved to Debate."
    )
    assert (
        format_update(status("problem", problem="early_agreement", began=True, message_seq=4))
        == "The salon is agreeing too early."
    )
    assert (
        format_update(status("problem", problem="early_agreement", began=False, message_seq=4))
        == "The salon is no longer agreeing too early."
    )
    assert (
        format_update(status("problem", problem="over_ceiling", began=True, message_seq=5))
        == "The salon is over its Glasl ceiling."
    )
    assert (
        format_update(
            status(
                "report",
                agent_id=1,
                agent_name="Ida Holm",
                message_seq=3,
                relevance=7,
                challenged=True,
                stance="disagree",
                thread="forks",
                moved=True,
                tone="sharp",
            )
        )
        == "    Ida Holm heard #3: relevance 7, disagree, forks, sharp, challenged, moved"
    )
    assert (
        format_update(
            status(
                "report",
                agent_id=1,
                agent_name="Tom Berg",
                message_seq=4,
                relevance=2,
                challenged=False,
                stance="agree",
                thread="answers",
                moved=False,
                tone="calm",
            )
        )
        == "    Tom Berg heard #4: relevance 2, agree, answers, calm"
    )
    assert (
        format_update(status("agent_state", agent_id=1, agent_name="Ida Holm", state="dozing"))
        == "    Ida Holm dozed off"
    )
    assert (
        format_update(
            status("agent_state", agent_id=1, agent_name="Tom Berg", state="sharpening_ears")
        )
        == "    Tom Berg is sharpening ears"
    )
    assert (
        format_update(status("agent_state", agent_id=1, agent_name="Tom Berg", state="listening"))
        is None
    )
    assert (
        format_update(
            status("interjected", agent_id=2, agent_name="Tom Berg", beat=2, message_seq=2)
        )
        == "    Tom Berg cuts in on #2"
    )
    assert (
        format_update(status("burst_out", agent_id=2, agent_name="Tom Berg", message_seq=5))
        == "    Tom Berg is provoked by #5"
    )
    assert (
        format_update(
            status(
                "tokens",
                agent_id=1,
                agent_name="Ida Holm",
                kind="speaking",
                prompt_tokens=100,
                cached_tokens=60,
                completion_tokens=20,
                reasoning_tokens=5,
                seconds=0.0,
            )
        )
        == "    tokens: Ida Holm speaking: 100 in (60 cached), 20 out (5 reasoning), 0.0 s"
    )
    assert (
        format_update(
            status(
                "tokens",
                agent_id=1,
                agent_name="Ida Holm",
                kind="speaking",
                prompt_tokens=100,
                cached_tokens=60,
                completion_tokens=20,
                reasoning_tokens=5,
                seconds=3.42,
            )
        )
        == "    tokens: Ida Holm speaking: 100 in (60 cached), 20 out (5 reasoning), 3.4 s"
    )
    assert (
        format_update(
            status(
                "no_report",
                agent_id=2,
                agent_name="Tom Berg",
                message_seqs=[1, 2],
                reported_on=[],
            )
        )
        == "    Tom Berg gave no report on #1, #2"
    )
    assert (
        format_update(
            status(
                "no_report",
                agent_id=2,
                agent_name="Tom Berg",
                message_seqs=[7],
                reported_on=[6],
            )
        )
        == "    Tom Berg gave no report on #7 (reported on #6)"
    )
    assert format_update(Toast("error", "Ida Holm skipped a turn: the model call failed.")) == (
        "[error] Ida Holm skipped a turn: the model call failed."
    )


def test_the_cast_has_one_blunt_contrarian() -> None:
    d = DirectorSettings()
    blunt = [
        persona
        for persona in PERSONAS
        if int(persona["politeness"]) <= d.interject_politeness_max
        and int(persona["contrarianism"]) >= d.interject_contrarianism_min
    ]

    assert len(blunt) == 1
    assert blunt[0]["role"] == "software architect"
    assert int(blunt[0]["intensity"]) >= d.outburst_intensity_min


async def test_run_demo_prints_the_salon() -> None:
    out = io.StringIO()
    client = FakeModelClient([json.dumps({"message": "Shall we begin?", "hand": "up"})])
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    args = parse_args(["--model", "some-model", "--beats", "3"])

    await run_demo(args, parts, random.Random(4), out)

    text = out.getvalue()
    lines = text.splitlines()
    names = [
        a.name
        for a in Agent.select().where(Agent.kind == AgentKind.MEMBER.value).order_by(Agent.id)
    ]
    assert lines[0] == f"Salon: {DEFAULT_TOPIC}"
    assert lines[1] == (
        f"Cast: {names[0]} (semiotician), {names[1]} (software architect), "
        f"{names[2]} (primary school teacher)"
    )
    assert len(set(names)) == 3
    assert "#1 " in text
    assert ": Shall we begin?" in text
    assert "raised a hand" in text
    assert all(r.model == "some-model" for r in client.requests)
    assert f"Tokens used: {120 * len(client.all_requests)} of 30000" in text


async def test_the_demo_shows_listening() -> None:
    out = io.StringIO()
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))
    args = parse_args(["--model", "some-model", "--beats", "1"])

    await run_demo(args, parts, random.Random(4), out)

    text = out.getvalue()
    names = [
        a.name
        for a in Agent.select().where(Agent.kind == AgentKind.MEMBER.value).order_by(Agent.id)
    ]
    messages = parts.salons.messages(Salon.get().id)
    assert len(messages) == 1
    speaker = messages[0].author_name
    assert speaker == names[0]
    assert f"    {speaker}: 120 (speaking 120, listening 0, guard 0)" in text
    for name in names[1:]:
        assert f"    {name} heard #1: relevance 5, neither, answers, calm" in text
        assert f"    {name}: 120 (speaking 0, listening 120, guard 0)" in text


async def test_the_demo_uses_the_guard_model() -> None:
    out = io.StringIO()
    client = FakeModelClient()
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    args = parse_args(["--model", "some-model", "--guard-model", "small", "--beats", "1"])

    await run_demo(args, parts, random.Random(4), out)

    assert client.guard_requests
    assert all(request.model == "small" for request in client.guard_requests)


async def test_the_demo_shows_a_withheld_message() -> None:
    out = io.StringIO()
    client = FakeModelClient(guard_script=['{"verdict": "withhold", "category": "hate"}'])
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    args = parse_args(["--model", "some-model", "--beats", "1"])

    await run_demo(args, parts, random.Random(4), out)

    name = agent_name(client.requests[0])
    assert f"[warning] A message from {name} was withheld (guardrail: hate)." in out.getvalue()


async def test_run_demo_stops_at_the_cap() -> None:
    out = io.StringIO()
    parts = build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))
    args = parse_args(["--model", "m", "--cap", "300", "--beats", "50"])

    await run_demo(args, parts, random.Random(4), out)

    assert "Salon paused." in out.getvalue()
    assert "[warning] " in out.getvalue()


async def test_the_demo_prints_each_calls_tokens() -> None:
    out = io.StringIO()
    parts = build_in_memory(FakeModelClient(cached_tokens=60), FakeClock(), random.Random(0))
    args = parse_args(["--model", "some-model", "--beats", "1"])

    await run_demo(args, parts, random.Random(4), out)

    messages = parts.salons.messages(Salon.get().id)
    assert messages
    for message in messages:
        assert (
            f"    tokens: {message.author_name} speaking: 100 in (60 cached), 20 out (0 reasoning)"
            in out.getvalue()
        )


def test_the_module_runs_as_a_command() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "causeurs.cli.demo", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "usage: causeurs.sh demo" in result.stdout
    assert "--guard-model" in result.stdout


def test_main_needs_the_model_endpoint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CAUSEURS_MODEL_BASE_URL", raising=False)

    assert main(["--model", "m"]) == 2
    assert capsys.readouterr().err == "causeurs demo: CAUSEURS_MODEL_BASE_URL is not set\n"


def test_an_interrupted_demo_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("causeurs.cli.demo.build", lambda *args, **kwargs: None)

    def interrupted(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("causeurs.cli.demo.run_demo", interrupted)

    assert main(["--model", "m"]) == 130
    assert capsys.readouterr().err == "Stopped.\n"
