"""The diagnosis of a salon: what it counts, what it prints, and that nothing is changed."""

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.cli.diagnose import format_diagnosis
from causeurs.facts.enums import (
    ChangeAuthor,
    ChangeRefusal,
    GuardCategory,
    Phase,
    Problem,
    SalonState,
    Stance,
    StreamKind,
    Thread,
    Tone,
    UsageKind,
)
from causeurs.facts.records import Cause, FieldChange, ReportFacts, SalonFacts, Stamp, UsageLine
from causeurs.services.diagnosis import DiagnosisRefused, SalonDiagnoser
from causeurs.store import init_db
from causeurs.store.agents import agent_facts
from causeurs.store.db import database
from causeurs.store.evolution import add_note, change_agent, tidy_notes
from causeurs.store.salon import (
    NewMessage,
    NewUsage,
    add_message,
    add_report,
    get_salon,
    record_usage,
)
from causeurs.store.streams import add_entry

REPORT = """\
Salon 1: The triangle of meaning
Free floor, paused. 2 messages in 1 min 25 s, begun 2026-12-05 00:00:00.
2,600 of 500,000 tokens, 1,300 a message. 1,000 of them were read from the cache.
All times are UTC, as in the log.

Agents (the model and the reasoning effort are as they are now)
Agent         Sent  Reports  No report  Moved  Changes  Refused  Notes  Tidied  Model       Effort
Sally Fisher     2        0          2      0        0        0      0       0  slow-model  Model default
Tom Berg         0        2          0      1        1        1      2       1  slow-model  Model default

Tokens
Agent         For        Calls   Read  Cached  Written  Reasoning
Sally Fisher  speaking       1  1,000     400      200         50
Tom Berg      listening      2  1,200     600      200         20

Course
#1 Exploring, #2 Debate
#2 circling

Changes
00:00:05 You, for Tom Berg: Model
  - quick-model
  + slow-model
00:00:40 Tom Berg: Positions, moved by #2 Sally Fisher
  - Signs are given
  + Signs are read
  Reason: Sally's example held.

What went wrong
00:00:30 A message from Sally Fisher was withheld (guardrail: hate).
  It wrote: A bad [31mline.
00:02:05 The salon paused: its token cap is reached.
"""  # noqa: E501  # the report's lines are as wide as its tables


def at(seconds: int) -> FakeClock:
    return FakeClock(T0 + timedelta(seconds=seconds))


def a_salon_held() -> SalonFacts:
    """Sally spoke twice and was withheld once; Tom was moved, changed and took notes."""
    sally = make_agent("Sally Fisher", model="slow-model")
    tom = make_agent("Tom Berg", model="quick-model", positions="Signs are given\nTrust is earned")
    salon = make_salon(sally, tom, state=SalonState.PAUSED.value)

    def entry(agent_id: int | None, kind: StreamKind, seconds: int, **data: object) -> None:
        add_entry(salon.id, agent_id, kind, data, T0 + timedelta(seconds=seconds))

    def usage(agent_id: int, kind: UsageKind, tokens: tuple[int, int, int, int]) -> None:
        prompt, cached, completion, reasoning = tokens
        record_usage(
            salon.id,
            NewUsage(
                agent_id=agent_id,
                kind=kind,
                prompt_tokens=prompt,
                cached_tokens=cached,
                completion_tokens=completion,
                reasoning_tokens=reasoning,
                now=T0,
            ),
        )

    entry(None, StreamKind.SALON_STATE, 0, state="running")
    for number in (1, 2):
        text = f"Line {number}"
        add_message(salon.id, NewMessage(agent_facts(sally), text, None, (), 0, T0))
        report = ReportFacts(
            number, tom.id, 7, False, Stance.AGREE, Thread.ANSWERS, number == 2, Tone.CALM
        )
        add_report(salon.id, report, T0)
    entry(None, StreamKind.PHASE, 10, phase=Phase.EXPLORING.value, message_seq=1)
    entry(None, StreamKind.PHASE, 20, phase=Phase.DEBATE.value, message_seq=2)
    entry(
        None,
        StreamKind.PROBLEM,
        20,
        problem=Problem.CIRCLING.value,
        began=True,
        message_seq=2,
    )
    entry(
        sally.id,
        StreamKind.WITHHELD,
        30,
        text="A bad\n\x1b[31mline.",
        category=GuardCategory.HATE.value,
        after_seq=2,
    )
    entry(sally.id, StreamKind.NO_REPORT, 31, message_seqs=[1, 2], reported_on=[])
    entry(tom.id, StreamKind.CHANGE_REFUSED, 32, why=ChangeRefusal.TOO_SOON.value, after_seq=2)
    entry(None, StreamKind.SALON_STATE, 60, state="paused")
    entry(None, StreamKind.SALON_STATE, 100, state="running")
    entry(None, StreamKind.SALON_STATE, 125, state="paused", reason="salon_cap")

    own = Stamp(ChangeAuthor.AGENT, T0 + timedelta(seconds=40), salon.id)
    yours = Stamp(ChangeAuthor.YOU, T0 + timedelta(seconds=5), salon.id)
    change_agent(tom.id, [FieldChange("model", "quick-model", "slow-model")], yours)
    change_agent(
        tom.id,
        [
            FieldChange(
                "positions", "Signs are given\nTrust is earned", "Signs are read\nTrust is earned"
            )
        ],
        own,
        Cause("Sally's\nexample held.", 2, "Sally Fisher"),
    )
    add_note(tom.id, "memory_notes", "Sally gave way.", own)
    add_note(tom.id, "knowledge_notes", "Signs need readers.", own)
    tidy_notes(
        tom.id,
        [
            FieldChange("memory_notes", "- Sally gave way.", "- Sally yielded."),
            FieldChange("knowledge_notes", "- Signs need readers.", "- Readers."),
        ],
        own,
    )
    usage(sally.id, UsageKind.SPEAKING, (1000, 400, 200, 50))
    usage(tom.id, UsageKind.LISTENING, (500, 0, 100, 0))
    usage(tom.id, UsageKind.LISTENING, (700, 600, 100, 20))
    return get_salon(salon.id)


def test_it_counts_what_each_agent_did(db: SqliteDatabase) -> None:
    salon = a_salon_held()

    found = SalonDiagnoser(at(500)).diagnose(salon.id)

    sally, tom = found.agents
    assert (sally.agent.name, sally.sent, sally.heard, sally.moved) == ("Sally Fisher", 2, 0, 0)
    assert sally.unreported == 2
    assert (tom.sent, tom.heard, tom.moved) == (0, 2, 1)
    assert (tom.changed, tom.refused, tom.notes, tom.tidied) == (1, 1, 2, 1)
    assert found.messages == 2
    assert found.usage_lines == (
        UsageLine(sally.agent.id, UsageKind.SPEAKING, 1, 1000, 400, 200, 50),
        UsageLine(tom.agent.id, UsageKind.LISTENING, 2, 1200, 600, 200, 20),
    )


def test_only_the_time_it_ran_is_counted(db: SqliteDatabase) -> None:
    salon = a_salon_held()
    assert SalonDiagnoser(at(500)).diagnose(salon.id).seconds == 85

    add_entry(
        salon.id, None, StreamKind.SALON_STATE, {"state": "running"}, T0 + timedelta(seconds=490)
    )

    assert SalonDiagnoser(at(500)).diagnose(salon.id).seconds == 95


def test_the_newest_salon_is_the_one_when_none_is_named(db: SqliteDatabase) -> None:
    a_salon_held()
    newest = make_salon(topic="Newest")

    found = SalonDiagnoser(at(0)).diagnose()

    assert found.salon.id == newest.id
    assert (found.messages, found.seconds, found.agents, found.troubles) == (0, 0, (), ())
    assert "Newest" in format_diagnosis(found)


def test_what_is_not_there_is_refused(db: SqliteDatabase) -> None:
    with pytest.raises(DiagnosisRefused, match="there is no salon yet"):
        SalonDiagnoser(at(0)).diagnose()
    with pytest.raises(DiagnosisRefused, match="no salon has the number 7"):
        SalonDiagnoser(at(0)).diagnose(7)


def test_every_trouble_is_found_beyond_the_streams_first_page(db: SqliteDatabase) -> None:
    salon = a_salon_held()
    sally = make_agent("Ida Holm")
    for number in range(150):
        add_entry(
            salon.id,
            sally.id,
            StreamKind.TOO_LONG,
            {"text": f"Long {number}", "tokens": 125, "limit": 90, "outburst": True},
            T0 + timedelta(seconds=200 + number),
        )

    troubles = SalonDiagnoser(at(500)).diagnose(salon.id).troubles

    assert len(troubles) == 152
    assert [trouble.written for trouble in troubles[2:]] == [f"Long {n}" for n in range(150)]


def test_the_report_reads_as_it_should(db: SqliteDatabase) -> None:
    salon = a_salon_held()

    printed = format_diagnosis(SalonDiagnoser(at(500)).diagnose(salon.id))

    assert printed == REPORT
    assert "\x1b" not in printed


def test_the_command_leaves_the_app_and_its_salon_alone(tmp_path: Path) -> None:
    """It needs the data folder only: no secret, no model."""
    path = tmp_path / "causeurs.db"
    init_db(path, T0)
    try:
        salon = a_salon_held()
        before = path.stat().st_mtime_ns, path.stat().st_size

        result = a_run(tmp_path)

        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith(f"Salon {salon.id}: The triangle of meaning\n")
        assert result.stdout == a_run(tmp_path, str(salon.id)).stdout
        assert get_salon(salon.id) == salon
        assert (path.stat().st_mtime_ns, path.stat().st_size) == before
    finally:
        database.close()


def test_the_command_says_why_it_cannot(tmp_path: Path) -> None:
    missing = a_run(tmp_path)
    init_db(tmp_path / "causeurs.db", T0)
    database.close()
    unknown = a_run(tmp_path, "7")

    assert (missing.returncode, unknown.returncode) == (1, 1)
    assert missing.stderr.startswith("causeurs diagnose: no database at ")
    assert unknown.stderr == "causeurs diagnose: no salon has the number 7\n"


def a_run(data_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "causeurs.cli.diagnose", *args],
        env={"PATH": os.environ["PATH"], "CAUSEURS_DATA_DIR": str(data_dir)},
        capture_output=True,
        text=True,
        check=False,
    )
