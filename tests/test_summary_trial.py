"""Trying the Rapporteur on a stored conversation: what it asks, and that nothing is changed."""

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient
from peewee import SqliteDatabase

from causeurs.cli.summary import parse_args, run
from causeurs.facts.chat import ChatResult
from causeurs.facts.enums import AgentKind
from causeurs.facts.records import SalonFacts
from causeurs.services.summary_trial import SummaryTrial, TrialPart, TrialRefused, TrialSummary
from causeurs.store import init_db
from causeurs.store.agents import agent_facts, built_in, set_model
from causeurs.store.db import database
from causeurs.store.salon import NewMessage, add_message, get_salon, set_summary
from causeurs.texts.summary import SUMMARY_NONE_YET

SECRETS = {
    "CAUSEURS_MODEL_BASE_URL": "http://127.0.0.1:9/v1",
    "CAUSEURS_MODEL_API_KEY": "k",
    "CAUSEURS_PASSWORD": "a-test-password",
    "CAUSEURS_SESSION_SECRET": "s" * 64,
}


def a_conversation(lines: int = 6, model: str = "record-model") -> SalonFacts:
    """A salon where each message takes about 100 tokens and two fit a part."""
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, conversation_max_tokens=250)
    for number in range(1, lines + 1):
        text = f"Line {number} " + "x" * 400
        add_message(salon.id, NewMessage(agent_facts(sally), text, None, (), 0, T0))
    set_model(built_in(AgentKind.RAPPORTEUR).id, model)
    return get_salon(salon.id)


async def tried(
    client: FakeModelClient, salon_id: int, parts: int = 2, **given: str | int
) -> list[TrialSummary]:
    clock = FakeClock()
    client.clock = clock
    model, length = given.get("model"), given.get("length")
    assert model is None or isinstance(model, str)
    assert length is None or isinstance(length, int)
    items = SummaryTrial(client, clock).run(salon_id, parts, model, length)
    return [item async for item in items if isinstance(item, TrialSummary)]


async def test_each_summary_covers_the_next_part_and_builds_on_the_last(db: SqliteDatabase) -> None:
    salon = a_conversation()
    set_summary(salon.id, "The stored summary", 4)
    before = get_salon(salon.id)
    client = FakeModelClient()

    first, second = await tried(client, salon.id)

    assert (first.part.first_seq, first.part.last_seq) == (1, 2)
    assert (second.part.first_seq, second.part.last_seq) == (3, 4)
    assert (first.text, first.lost, first.part.model) == ("Summary 1", "", "record-model")
    one, two = (request.messages[1].content for request in client.summary_requests)
    assert SUMMARY_NONE_YET in one
    assert "The stored summary" not in one
    assert "Summary 1" in two
    assert get_salon(salon.id) == before


async def test_it_stops_when_the_conversation_ends(db: SqliteDatabase) -> None:
    salon = a_conversation(lines=3)

    summaries = await tried(FakeModelClient(), salon.id, parts=5)

    assert [summary.part.last_seq for summary in summaries] == [2, 3]


async def test_a_given_model_and_length_stand_in_for_the_stored_ones(db: SqliteDatabase) -> None:
    salon = a_conversation(model="")
    client = FakeModelClient(summary_script=["x" * 1240])

    (summary,) = await tried(client, salon.id, parts=1, model="other-model", length=200)

    assert client.summary_requests[0].model == summary.part.model == "other-model"
    assert "at most 133 words" in client.summary_requests[0].messages[0].content
    assert summary.lost == "it was 310 tokens, over the limit of 300"
    assert built_in(AgentKind.RAPPORTEUR).model == ""


async def test_a_lost_summary_is_shown_and_not_built_on(db: SqliteDatabase) -> None:
    salon = a_conversation()
    client = FakeModelClient(
        summary_script=[ChatResult("Half", 900, 2600, 0, 2590, finish_reason="length"), "Whole"]
    )
    out = io.StringIO()

    await run(parse_args([str(salon.id)]), SummaryTrial(client, FakeClock()), out)

    assert SUMMARY_NONE_YET in client.summary_requests[1].messages[1].content
    printed = out.getvalue()
    assert printed.startswith("Summary 1, of #1 to #2, by record-model. This can take")
    assert (
        "The app would not keep this one: "
        "it was cut off at 2600 tokens, 2590 of them reasoning (cut off).\n"
        "900 tokens in, 2600 out (2590 of them reasoning), 0.0 s"
    ) in printed
    assert "by record-model. This can take a minute or more.\n\nWhole\n" in printed


async def test_a_part_is_told_before_its_call(db: SqliteDatabase) -> None:
    salon = a_conversation()
    client = FakeModelClient()

    told = await anext(SummaryTrial(client, FakeClock()).run(salon.id, 1))

    assert told == TrialPart("record-model", 1, 2)
    assert client.summary_requests == []


@pytest.mark.parametrize(
    ("lines", "model", "why"),
    [
        (2, "", "the Rapporteur has no model; name one with --model"),
        (0, "m", "nothing has been said in that salon"),
    ],
)
async def test_what_cannot_be_tried_is_refused(
    db: SqliteDatabase, lines: int, model: str, why: str
) -> None:
    salon = a_conversation(lines, model)

    with pytest.raises(TrialRefused, match=why):
        await tried(FakeModelClient(), salon.id)


def test_an_unknown_salon_is_refused_by_the_command(tmp_path: Path) -> None:
    init_db(tmp_path / "causeurs.db", T0)
    database.close()

    result = a_run(tmp_path, "7")

    assert result.returncode == 1
    assert result.stderr == "causeurs summary: no salon has the number 7\n"


def test_the_command_leaves_the_app_and_its_salon_alone(tmp_path: Path) -> None:
    """The endpoint is not there, so the call fails; the running salon must still be running."""
    path = tmp_path / "causeurs.db"
    init_db(path, T0)
    try:
        salon = a_conversation()
        before = path.stat().st_mtime_ns, path.stat().st_size

        result = a_run(tmp_path, str(salon.id), "--parts", "1")

        assert result.returncode == 0, result.stderr
        assert "The app would not keep this one: the model call failed (" in result.stdout
        assert get_salon(salon.id) == salon
        assert (path.stat().st_mtime_ns, path.stat().st_size) == before
    finally:
        database.close()


def a_run(data_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "causeurs.cli.summary", *args],
        env={**os.environ, **SECRETS, "CAUSEURS_DATA_DIR": str(data_dir)},
        capture_output=True,
        text=True,
        check=False,
    )
