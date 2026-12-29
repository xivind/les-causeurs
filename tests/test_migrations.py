"""The migrations: a fresh database gets the tables, an old or newer one is refused."""

import importlib
import json
import pkgutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import pytest
from factories import T0
from peewee import SqliteDatabase

from causeurs import store
from causeurs.catalog.blueprint import BLUEPRINT_FIELDS, blueprint_from
from causeurs.store import open_database
from causeurs.store.db import BaseModel
from causeurs.store.evolution import AgentChange, first_blueprint
from causeurs.store.migrations import (
    SCHEMA_VERSION,
    STEPS,
    MigrationError,
    current_version,
    migrate,
)


def _run(db: SqliteDatabase, sql: str) -> None:
    db.execute_sql(sql)  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints


def _fetch(db: SqliteDatabase, sql: str) -> list[tuple[Any, ...]]:
    cursor = db.execute_sql(sql)  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
    return cast(list[tuple[Any, ...]], cursor.fetchall())


def schema(db: SqliteDatabase) -> list[tuple[str, str, str]]:
    rows = _fetch(
        db,
        "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL "
        "AND name != 'schemaversion' ORDER BY name",
    )
    return [(str(row[0]), str(row[1]), str(row[2])) for row in rows]


def test_migrating_an_empty_database_matches_the_tables() -> None:
    for module in pkgutil.iter_modules(store.__path__):
        importlib.import_module(f"causeurs.store.{module.name}")
    tables = BaseModel.__subclasses__()
    migrated = SqliteDatabase(":memory:")
    migrate(migrated, T0)
    fresh = SqliteDatabase(":memory:")
    with fresh.bind_ctx(tables):
        fresh.create_tables(tables)
    assert schema(migrated) == schema(fresh)
    assert current_version(migrated) == SCHEMA_VERSION


def test_running_the_migrations_again_changes_nothing() -> None:
    db = SqliteDatabase(":memory:")
    migrate(db, T0)
    first = schema(db)

    assert migrate(db, T0) == SCHEMA_VERSION
    assert schema(db) == first
    assert _fetch(db, "SELECT COUNT(*) FROM agent") == [(2,)]


def test_a_failing_step_rolls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(db: SqliteDatabase, now: datetime) -> None:
        _run(db, "CREATE TABLE half_done (id INTEGER PRIMARY KEY)")
        raise RuntimeError("boom")

    monkeypatch.setattr("causeurs.store.migrations.STEPS", (STEPS[0], failing))
    monkeypatch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 2)
    db = SqliteDatabase(":memory:")

    with pytest.raises(RuntimeError):
        migrate(db, T0)

    assert current_version(db) == 1
    names = {row[0] for row in _fetch(db, "SELECT name FROM sqlite_master")}
    assert "half_done" not in names


def test_a_phase_1_database_is_refused() -> None:
    db = SqliteDatabase(":memory:")
    _run(db, "CREATE TABLE salon (id INTEGER PRIMARY KEY)")

    with pytest.raises(MigrationError) as info:
        migrate(db, T0)

    assert str(info.value) == (
        "The database has tables but no schema version: it was made before phase 2a. "
        "Move the file aside and start again."
    )


def test_a_newer_database_is_refused() -> None:
    db = SqliteDatabase(":memory:")
    _run(
        db,
        "CREATE TABLE schemaversion (id INTEGER PRIMARY KEY, version INTEGER NOT NULL)",
    )
    _run(db, "INSERT INTO schemaversion (version) VALUES (13)")

    with pytest.raises(MigrationError) as info:
        migrate(db, T0)

    assert str(info.value) == (
        "The database is at schema version 13, newer than this app (12). "
        "Use a newer version of the app."
    )


def _a_version_1_database() -> SqliteDatabase:
    """A database at schema version 1 holding one row in every table."""
    db = SqliteDatabase(":memory:")
    db.pragma("foreign_keys", 1)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", (STEPS[0],))
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 1)
        migrate(db, T0)
    now = "2026-12-05T00:00:00.000000+00:00"
    _run(
        db,
        "INSERT INTO agent (id, name, role, company, politeness, intensity, verbosity, "
        "curiosity, contrarianism, knowledge, positions, model, temperature, max_tokens, "
        "reasoning_effort, token_cap, kind, created_at) VALUES "
        f"(1, 'Sally Fisher', '', '', 5, 5, 5, 5, 5, '', '', 'm', 0.8, 300, "
        f"'model_default', 100000, 'member', '{now}')",
    )
    _run(
        db,
        "INSERT INTO salon (id, topic, mode, state, token_cap, beat, floor_agent_id, "
        "stretch_start_seq, stretch_topic, stretch_mode, stretch_chair_present, created_at) "
        f"VALUES (1, 'The triangle', 'free_floor', 'running', 500000, 0, NULL, 1, "
        f"'The triangle', 'free_floor', 1, '{now}')",
    )
    _run(
        db,
        "INSERT INTO invitation (id, salon_id, agent_id, snoozed, state, hand_raised_at, "
        "last_picked_beat) VALUES (1, 1, 1, 0, 'listening', NULL, 0)",
    )
    for seq in (1, 2):
        _run(
            db,
            "INSERT INTO message (id, salon_id, seq, author_id, author_kind, text, quote_seq, "
            f"beat, created_at) VALUES ({seq}, 1, {seq}, 1, 'agent', 'm{seq}', NULL, 1, '{now}')",
        )
    _run(db, "INSERT INTO mention (id, message_id, agent_id) VALUES (1, 1, 1)")
    _run(
        db,
        "INSERT INTO reaction (id, message_id, author_id, emoji, created_at) "
        f"VALUES (1, 1, 1, 'x', '{now}')",
    )
    _run(
        db,
        "INSERT INTO salonevent (id, salon_id, seq, kind, payload, created_at) "
        f"VALUES (1, 1, 1, 'message', '{{}}', '{now}')",
    )
    _run(
        db,
        "INSERT INTO tokenusage (id, salon_id, agent_id, kind, prompt_tokens, cached_tokens, "
        f"completion_tokens, created_at) VALUES (1, 1, 1, 'speaking', 100, 0, 20, '{now}')",
    )
    return db


def test_step_2_gives_each_invitation_its_own_salons_last_message() -> None:
    db = _a_version_1_database()
    now = "2026-12-05T00:00:00.000000+00:00"
    _run(
        db,
        "INSERT INTO salon (id, topic, mode, state, token_cap, beat, floor_agent_id, "
        "stretch_start_seq, stretch_topic, stretch_mode, stretch_chair_present, created_at) "
        f"VALUES (2, 'A second salon', 'free_floor', 'running', 500000, 0, NULL, 1, "
        f"'A second salon', 'free_floor', 1, '{now}')",
    )
    _run(
        db,
        "INSERT INTO invitation (id, salon_id, agent_id, snoozed, state, hand_raised_at, "
        "last_picked_beat) VALUES (2, 2, 1, 0, 'listening', NULL, 0)",
    )

    migrate(db, T0)

    assert _fetch(db, "SELECT id, heard_seq FROM invitation ORDER BY id") == [(1, 2), (2, 0)]


def test_step_2_keeps_every_row() -> None:
    db = _a_version_1_database()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:2])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 2)
        assert migrate(db, T0) == 2

    tables = ("agent", "salon", "invitation", "mention", "reaction", "salonevent", "tokenusage")
    for table in tables:
        assert _fetch(db, f"SELECT COUNT(*) FROM {table}") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM message") == [(2,)]
    assert _fetch(db, "SELECT motivation, assumptions FROM agent") == [("", "")]
    assert _fetch(db, "SELECT goal, stretch_goal FROM salon") == [("", "")]
    assert _fetch(db, "SELECT engagement, low_streak, heard_seq FROM invitation") == [(5.0, 0, 2)]
    assert _fetch(db, "SELECT reasoning_tokens FROM tokenusage") == [(0,)]
    assert db.pragma("foreign_keys") == 1


def _a_version_2_database() -> SqliteDatabase:
    """A database at schema version 2 holding one salon and one member."""
    db = SqliteDatabase(":memory:")
    db.pragma("foreign_keys", 1)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:2])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 2)
        migrate(db, T0)
    now = "2026-12-05T00:00:00.000000+00:00"
    _run(
        db,
        "INSERT INTO agent (id, name, role, company, politeness, intensity, verbosity, "
        "curiosity, contrarianism, knowledge, positions, model, temperature, max_tokens, "
        "reasoning_effort, token_cap, kind, created_at, motivation, assumptions) VALUES "
        f"(1, 'Sally Fisher', '', '', 5, 5, 5, 5, 5, '', '', 'm', 0.8, 300, "
        f"'model_default', 100000, 'member', '{now}', '', '')",
    )
    _run(
        db,
        "INSERT INTO salon (id, topic, mode, state, token_cap, beat, floor_agent_id, "
        "stretch_start_seq, stretch_topic, stretch_mode, stretch_chair_present, created_at, "
        "goal, stretch_goal) VALUES (1, 'The triangle', 'free_floor', 'running', 500000, 0, "
        f"NULL, 1, 'The triangle', 'free_floor', 1, '{now}', '', '')",
    )
    _run(
        db,
        "INSERT INTO invitation (id, salon_id, agent_id, snoozed, state, hand_raised_at, "
        "last_picked_beat, engagement, low_streak, heard_seq) "
        "VALUES (1, 1, 1, 0, 'listening', NULL, 0, 5.0, 0, 0)",
    )
    return db


def test_step_3_adds_settings_max_agents_and_the_built_in_agents() -> None:
    db = _a_version_2_database()

    assert migrate(db, T0) == SCHEMA_VERSION

    assert _fetch(db, "SELECT max_agents FROM salon") == [(6,)]
    assert _fetch(db, "SELECT COUNT(*) FROM salon") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM invitation") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM setting") == [(0,)]
    assert _fetch(
        db,
        "SELECT name, kind, model, temperature, max_tokens, reasoning_effort, token_cap "
        "FROM agent WHERE kind != 'member' ORDER BY id",
    ) == [
        ("The Rapporteur", "rapporteur", "", 0.3, 300, "model_default", 100000),
        ("The auto Chair", "chair", "", 0.8, 300, "model_default", 100000),
    ]
    assert _fetch(db, "SELECT COUNT(*) FROM agent WHERE kind = 'member'") == [(1,)]
    assert _fetch(db, "SELECT DISTINCT created_at FROM agent WHERE kind != 'member'") == [
        ("2026-12-05T00:00:00.000000+00:00",)
    ]


def test_a_step_that_breaks_a_foreign_key_rolls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def breaks(db: SqliteDatabase, now: datetime) -> None:
        _run(
            db,
            "INSERT INTO invitation (salon_id, agent_id, snoozed, state, hand_raised_at, "
            "last_picked_beat) VALUES (999, 999, 0, 'listening', NULL, 0)",
        )

    monkeypatch.setattr("causeurs.store.migrations.STEPS", (STEPS[0], breaks))
    monkeypatch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 2)
    db = SqliteDatabase(":memory:")
    db.pragma("foreign_keys", 1)

    with pytest.raises(MigrationError) as info:
        migrate(db, T0)

    assert str(info.value).startswith("Step 2 broke a foreign key")
    assert current_version(db) == 1
    assert _fetch(db, "SELECT COUNT(*) FROM invitation") == [(0,)]


def _phase_1_file(path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE salon (id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()
    return path.stat().st_size


def test_open_database_backs_up_before_migrating(tmp_path: Path) -> None:
    path = tmp_path / "data" / "causeurs.db"
    path.parent.mkdir(parents=True)
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE schemaversion (id INTEGER PRIMARY KEY, version INTEGER NOT NULL)"
    )
    connection.execute("INSERT INTO schemaversion (version) VALUES (0)")
    connection.commit()
    connection.close()

    open_database(tmp_path / "data", T0)

    assert (tmp_path / "data" / "causeurs.db.backup-v0").exists()


def test_open_database_backs_up_only_an_older_file(tmp_path: Path) -> None:
    path = tmp_path / "causeurs.db"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:3])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 3)
        old = SqliteDatabase(str(path))
        migrate(old, T0)
        old.close()

    open_database(tmp_path, T0)
    assert [file.name for file in tmp_path.glob("*.backup-*")] == ["causeurs.db.backup-v3"]

    (tmp_path / "causeurs.db.backup-v3").unlink()
    open_database(tmp_path, T0)
    assert list(tmp_path.glob("*.backup-*")) == []


def test_open_database_refuses_and_deletes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "data" / "causeurs.db"
    size = _phase_1_file(path)

    with pytest.raises(MigrationError) as info:
        open_database(tmp_path / "data", T0)

    assert str(info.value).startswith(str(path))
    assert path.exists()
    assert path.stat().st_size == size


def _a_version_3_database() -> SqliteDatabase:
    """A database at schema version 3 holding one salon and one member."""
    db = _a_version_2_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:3])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 3)
        assert migrate(db, T0) == 3
    return db


def test_step_4_adds_the_arcstate_table() -> None:
    db = _a_version_3_database()

    assert migrate(db, T0) == SCHEMA_VERSION

    names = {row[0] for row in _fetch(db, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "arcstate" in names
    assert _fetch(db, "SELECT COUNT(*) FROM salon") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM invitation") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM agent WHERE kind = 'member'") == [(1,)]


def _a_version_4_database() -> SqliteDatabase:
    """A database at schema version 4: Sally in a salon with tokens spent, Tom in none."""
    db = _a_version_3_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:4])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 4)
        assert migrate(db, T0) == 4
    later = "2026-12-06T00:00:00.000000+00:00"
    _run(
        db,
        "INSERT INTO agent (id, name, role, company, politeness, intensity, verbosity, "
        "curiosity, contrarianism, knowledge, positions, model, temperature, max_tokens, "
        "reasoning_effort, token_cap, kind, created_at, motivation, assumptions) VALUES "
        f"(9, 'Tom Berg', 'économiste', 'Brix', 2, 7, 4, 9, 8, 'k', 'p', 'm2', 1.1, 500, "
        f"'low', 50000, 'member', '{later}', 'mo', 'as')",
    )
    _run(
        db,
        "INSERT INTO tokenusage (salon_id, agent_id, kind, prompt_tokens, cached_tokens, "
        "completion_tokens, created_at, reasoning_tokens) "
        f"VALUES (1, 1, 'speaking', 100, 0, 20, '{later}', 0)",
    )
    return db


def test_step_5_gives_members_a_hue_and_a_first_record() -> None:
    db = _a_version_4_database()
    db.pragma("foreign_keys", 1)

    assert migrate(db, T0) == SCHEMA_VERSION

    assert _fetch(db, "SELECT id, hue FROM agent ORDER BY id") == [
        (1, "rose"), (2, "rose"), (3, "rose"), (9, "ember"),
    ]  # fmt: skip
    rows = _fetch(
        db,
        "SELECT agent_id, kind, field, before, after, snapshot, author, salon_id, reason, "
        "created_at FROM agentchange ORDER BY id",
    )
    assert [row[:5] + row[6:] for row in rows] == [
        (1, "created", "", None, None, "you", None, "", "2026-12-05T00:00:00.000000+00:00"),
        (9, "created", "", None, None, "you", None, "", "2026-12-06T00:00:00.000000+00:00"),
    ]
    assert json.loads(rows[1][5]) == {
        "name": "Tom Berg", "hue": "ember", "role": "économiste", "company": "Brix",
        "politeness": 2, "intensity": 7, "verbosity": 4, "curiosity": 9, "contrarianism": 8,
        "knowledge": "k", "positions": "p", "motivation": "mo", "assumptions": "as",
        "model": "m2", "temperature": 1.1, "max_tokens": 500, "reasoning_effort": "low",
        "token_cap": 50000, "takes_notes": True, "changes_itself": True,
    }  # fmt: skip
    assert list(json.loads(rows[1][5])) == list(json.loads(rows[0][5]))
    assert "économiste" in rows[1][5]
    assert _fetch(db, "SELECT COUNT(*) FROM invitation") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM tokenusage") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM salon") == [(1,)]


def test_step_5_matches_the_blueprint() -> None:
    db = _a_version_4_database()

    assert migrate(db, T0) == SCHEMA_VERSION

    rows = _fetch(db, "SELECT snapshot FROM agentchange ORDER BY id")
    assert list(json.loads(rows[0][0])) == list(BLUEPRINT_FIELDS)


def test_step_6_keeps_reactions_and_lets_the_chair_react() -> None:
    db = _a_version_4_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:5])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 5)
        assert migrate(db, T0) == 5
    now = "2026-12-06T00:00:00.000000+00:00"
    _run(
        db,
        "INSERT INTO message (id, salon_id, seq, author_id, author_kind, text, quote_seq, "
        f"beat, created_at) VALUES (1, 1, 1, 1, 'agent', 'm1', NULL, 1, '{now}')",
    )
    _run(
        db,
        "INSERT INTO reaction (id, message_id, author_id, emoji, created_at) "
        f"VALUES (7, 1, 9, '👏', '{now}')",
    )
    db.pragma("foreign_keys", 1)

    assert migrate(db, T0) == SCHEMA_VERSION

    assert _fetch(db, "SELECT * FROM reaction") == [(7, 1, 9, "👏", now)]
    assert _fetch(db, "SELECT stretch_cast FROM salon") == [("[]",)]
    _run(
        db,
        "INSERT INTO reaction (id, message_id, author_id, emoji, created_at) "
        f"VALUES (8, 1, NULL, '👍', '{now}')",
    )
    assert _fetch(db, "SELECT COUNT(*) FROM reaction") == [(2,)]
    _run(db, "DELETE FROM message WHERE id = 1")
    assert _fetch(db, "SELECT COUNT(*) FROM reaction") == [(0,)]


def test_step_7_counts_every_old_message_as_read() -> None:
    db = _a_version_4_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:6])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 6)
        assert migrate(db, T0) == 6
    _run(
        db,
        "INSERT INTO salon SELECT 2, topic, mode, state, token_cap, beat, "
        "floor_agent_id, stretch_start_seq, stretch_topic, stretch_mode, stretch_chair_present, "
        "created_at, goal, stretch_goal, max_agents, stretch_cast FROM salon WHERE id = 1",
    )
    _run(
        db,
        "INSERT INTO invitation SELECT 2, 2, agent_id, snoozed, state, hand_raised_at, "
        "last_picked_beat, engagement, low_streak, heard_seq FROM invitation WHERE id = 1",
    )
    for seq in (1, 2, 3):
        _run(
            db,
            "INSERT INTO message (salon_id, seq, author_id, author_kind, text, quote_seq, beat, "
            f"created_at) VALUES (1, {seq}, 1, 'agent', 'm', NULL, 1, "
            "'2026-12-06T00:00:00.000000+00:00')",
        )

    assert migrate(db, T0) == SCHEMA_VERSION

    assert _fetch(db, "SELECT salon_id, turn_seq FROM invitation ORDER BY id") == [(1, 3), (2, 0)]


def test_step_8_adds_the_indexes() -> None:
    db = SqliteDatabase(":memory:")

    assert migrate(db, T0) == SCHEMA_VERSION

    names = {row[0] for row in _fetch(db, "SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {
        "streamentry_salon_id_created_at_id",
        "salonevent_salon_id_created_at_id",
        "agentchange_agent_id_created_at_id",
    } <= names


def test_step_9_adds_the_running_summary() -> None:
    db = _a_version_4_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:8])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 8)
        assert migrate(db, T0) == 8
    _run(
        db,
        "INSERT INTO salon SELECT 2, topic, mode, state, token_cap, beat, "
        "floor_agent_id, stretch_start_seq, stretch_topic, stretch_mode, stretch_chair_present, "
        "created_at, goal, stretch_goal, max_agents, stretch_cast FROM salon WHERE id = 1",
    )
    columns = (
        "id, topic, mode, state, token_cap, beat, floor_agent_id, stretch_start_seq, "
        "stretch_topic, stretch_mode, stretch_chair_present, created_at, goal, stretch_goal, "
        "max_agents, stretch_cast"
    )
    before = _fetch(db, f"SELECT {columns} FROM salon ORDER BY id")

    assert migrate(db, T0) == SCHEMA_VERSION

    assert _fetch(
        db,
        "SELECT stretch_summary, stretch_summary_seq, conversation_max_tokens, "
        "summary_max_tokens FROM salon ORDER BY id",
    ) == [("", 0, 3000, 600), ("", 0, 3000, 600)]
    assert _fetch(db, f"SELECT {columns} FROM salon ORDER BY id") == before


def test_step_10_goes_on_from_the_highest_salon() -> None:
    db = _a_version_4_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:9])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 9)
        migrate(db, T0)
    others = [row[1] for row in _fetch(db, "PRAGMA table_info(salon)") if row[1] != "id"]
    names = ", ".join(others)
    _run(db, f"INSERT INTO salon (id, {names}) SELECT 12, {names} FROM salon LIMIT 1")

    assert migrate(db, T0) == SCHEMA_VERSION

    assert _fetch(db, "SELECT last FROM salonnumber") == [(12,)]
    empty = SqliteDatabase(":memory:")
    migrate(empty, T0)
    assert _fetch(empty, "SELECT last FROM salonnumber") == [(0,)]


def test_step_11_gives_the_rapporteur_its_temperature() -> None:
    db = _a_version_4_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:10])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 10)
        migrate(db, T0)
    others = "SELECT id, temperature FROM agent WHERE kind != 'rapporteur' ORDER BY id"
    before = _fetch(db, others)

    assert migrate(db, T0) == 12

    assert _fetch(db, "SELECT temperature FROM agent WHERE kind = 'rapporteur'") == [(0.3,)]
    assert before
    assert _fetch(db, others) == before


def _a_version_11_database() -> SqliteDatabase:
    """A database at schema version 11, with a created record for each member."""
    db = _a_version_4_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:11])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 11)
        assert migrate(db, T0) == 11
    return db


def test_step_12_gives_every_agent_its_notes_and_switches(db: SqliteDatabase) -> None:
    db = _a_version_11_database()
    created_snapshot = _fetch(
        db, "SELECT snapshot FROM agentchange WHERE agent_id = 9 AND kind = 'created'"
    )[0][0]
    reset_snapshot = {**json.loads(created_snapshot), "politeness": 4}
    _run(
        db,
        "INSERT INTO agentchange (agent_id, kind, field, before, after, snapshot, author, "
        "salon_id, reason, created_at) VALUES (9, 'reset', '', NULL, NULL, "
        f"'{json.dumps(reset_snapshot)}', 'you', NULL, '', '2026-12-06T00:00:00.000000+00:00')",
    )

    assert migrate(db, T0) == 12

    assert (
        _fetch(
            db,
            "SELECT takes_notes, changes_itself, memory, memory_notes, knowledge_notes "
            "FROM agent ORDER BY id",
        )
        == [(1, 1, "", "", "")] * 4
    )
    rows = _fetch(
        db,
        "SELECT kind, snapshot, moved_by_seq, moved_by FROM agentchange "
        "WHERE agent_id = 9 ORDER BY id",
    )
    assert [row[0] for row in rows] == ["created", "reset"]
    for row, before in zip(rows, (json.loads(created_snapshot), reset_snapshot), strict=True):
        snapshot = json.loads(row[1])
        assert snapshot == {**before, "takes_notes": True, "changes_itself": True}
        assert list(snapshot) == list(BLUEPRINT_FIELDS)
        assert (row[2], row[3]) == (None, "")
    with db.bind_ctx([AgentChange]):
        assert first_blueprint(9) == blueprint_from(
            {**json.loads(created_snapshot), "takes_notes": True, "changes_itself": True}
        )
