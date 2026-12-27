"""Schema migrations: numbered steps, each run once, each in its own transaction.

The app never changes a step once released. Step 1 is raw SQL frozen from the tables as they
were first written, so a later change to a table cannot change the schema an old database
already has. This is the one place the app writes SQL by hand: Peewee can express a table but
not a frozen copy of it.
"""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

from peewee import (
    BooleanField,
    CharField,
    FloatField,
    IntegerField,
    Model,
    SqliteDatabase,
    TextField,
)
from playhouse.migrate import SqliteMigrator  # type: ignore[import-untyped]  # no stubs
from playhouse.migrate import migrate as run_operations

from causeurs.facts.records import START_ENGAGEMENT
from causeurs.store.db import database
from causeurs.texts.errors import DATABASE_NEWER, DATABASE_UNVERSIONED, STEP_BROKE_A_KEY


def _execute(db: SqliteDatabase, sql: str) -> None:
    db.execute_sql(sql)  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints


def _fetchall(db: SqliteDatabase, sql: str) -> list[tuple[Any, ...]]:
    cursor = db.execute_sql(sql)  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
    return cast(list[tuple[Any, ...]], cursor.fetchall())


class MigrationError(Exception):
    """The database cannot be brought to this app's schema version."""


class SchemaVersion(Model):
    version = IntegerField()

    class Meta:
        database = database


STEP_1_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "agent" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"name" VARCHAR(255) NOT NULL, "role" VARCHAR(255) NOT NULL, '
        '"company" VARCHAR(255) NOT NULL, "politeness" INTEGER NOT NULL, '
        '"intensity" INTEGER NOT NULL, "verbosity" INTEGER NOT NULL, '
        '"curiosity" INTEGER NOT NULL, "contrarianism" INTEGER NOT NULL, '
        '"knowledge" TEXT NOT NULL, "positions" TEXT NOT NULL, '
        '"model" VARCHAR(255) NOT NULL, "temperature" REAL NOT NULL, '
        '"max_tokens" INTEGER NOT NULL, "reasoning_effort" VARCHAR(255) NOT NULL, '
        '"token_cap" INTEGER NOT NULL, "kind" VARCHAR(255) NOT NULL, '
        '"created_at" TEXT NOT NULL)'
    ),
    (
        'CREATE TABLE "salon" ("id" INTEGER NOT NULL PRIMARY KEY, "topic" TEXT NOT NULL, '
        '"mode" VARCHAR(255) NOT NULL, "state" VARCHAR(255) NOT NULL, '
        '"token_cap" INTEGER NOT NULL, "beat" INTEGER NOT NULL, "floor_agent_id" INTEGER, '
        '"stretch_start_seq" INTEGER NOT NULL, "stretch_topic" TEXT NOT NULL, '
        '"stretch_mode" VARCHAR(255) NOT NULL, "stretch_chair_present" INTEGER NOT NULL, '
        '"created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("floor_agent_id") REFERENCES "agent" ("id") ON DELETE SET NULL)'
    ),
    ('CREATE INDEX "salon_floor_agent_id" ON "salon" ("floor_agent_id")'),
    (
        'CREATE TABLE "invitation" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"salon_id" INTEGER NOT NULL, "agent_id" INTEGER NOT NULL, '
        '"snoozed" INTEGER NOT NULL, "state" VARCHAR(255) NOT NULL, "hand_raised_at" TEXT, '
        '"last_picked_beat" INTEGER NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "invitation_salon_id" ON "invitation" ("salon_id")'),
    ('CREATE INDEX "invitation_agent_id" ON "invitation" ("agent_id")'),
    ('CREATE UNIQUE INDEX "invitation_salon_id_agent_id" ON "invitation" ("salon_id", "agent_id")'),
    (
        'CREATE TABLE "message" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"salon_id" INTEGER NOT NULL, "seq" INTEGER NOT NULL, "author_id" INTEGER, '
        '"author_kind" VARCHAR(255) NOT NULL, "text" TEXT NOT NULL, "quote_seq" INTEGER, '
        '"beat" INTEGER NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("author_id") REFERENCES "agent" ("id"))'
    ),
    ('CREATE INDEX "message_salon_id" ON "message" ("salon_id")'),
    ('CREATE INDEX "message_author_id" ON "message" ("author_id")'),
    ('CREATE UNIQUE INDEX "message_salon_id_seq" ON "message" ("salon_id", "seq")'),
    (
        'CREATE TABLE "mention" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"message_id" INTEGER NOT NULL, "agent_id" INTEGER NOT NULL, '
        'FOREIGN KEY ("message_id") REFERENCES "message" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "mention_message_id" ON "mention" ("message_id")'),
    ('CREATE INDEX "mention_agent_id" ON "mention" ("agent_id")'),
    (
        'CREATE TABLE "reaction" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"message_id" INTEGER NOT NULL, "author_id" INTEGER NOT NULL, '
        '"emoji" VARCHAR(255) NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("message_id") REFERENCES "message" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("author_id") REFERENCES "agent" ("id"))'
    ),
    ('CREATE INDEX "reaction_message_id" ON "reaction" ("message_id")'),
    ('CREATE INDEX "reaction_author_id" ON "reaction" ("author_id")'),
    (
        'CREATE UNIQUE INDEX "reaction_message_id_author_id_emoji" ON "reaction" '
        '("message_id", '
        '"author_id", "emoji")'
    ),
    (
        'CREATE TABLE "salonevent" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"salon_id" INTEGER NOT NULL, "seq" INTEGER NOT NULL, "kind" VARCHAR(255) NOT NULL, '
        ""
        '"payload" TEXT NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "salonevent_salon_id" ON "salonevent" ("salon_id")'),
    ('CREATE UNIQUE INDEX "salonevent_salon_id_seq" ON "salonevent" ("salon_id", "seq")'),
    (
        'CREATE TABLE "streamentry" ("id" INTEGER NOT NULL PRIMARY KEY, "salon_id" INTEGER, '
        ""
        '"agent_id" INTEGER, "kind" VARCHAR(255) NOT NULL, "data" TEXT NOT NULL, '
        '"created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "streamentry_salon_id" ON "streamentry" ("salon_id")'),
    ('CREATE INDEX "streamentry_agent_id" ON "streamentry" ("agent_id")'),
    (
        'CREATE TABLE "tokenusage" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"salon_id" INTEGER NOT NULL, "agent_id" INTEGER NOT NULL, '
        '"kind" VARCHAR(255) NOT NULL, "prompt_tokens" INTEGER NOT NULL, '
        '"cached_tokens" INTEGER NOT NULL, "completion_tokens" INTEGER NOT NULL, '
        '"created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "tokenusage_salon_id" ON "tokenusage" ("salon_id")'),
    ('CREATE INDEX "tokenusage_agent_id" ON "tokenusage" ("agent_id")'),
)


def _step_1(db: SqliteDatabase, now: datetime) -> None:
    for statement in STEP_1_SQL:
        _execute(db, statement)


STEP_2_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "report" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"salon_id" INTEGER NOT NULL, "message_seq" INTEGER NOT NULL, '
        '"agent_id" INTEGER NOT NULL, "relevance" INTEGER NOT NULL, '
        '"challenged" INTEGER NOT NULL, "stance" VARCHAR(255) NOT NULL, '
        '"thread" VARCHAR(255) NOT NULL, "moved" INTEGER NOT NULL, '
        '"tone" VARCHAR(255) NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "report_salon_id" ON "report" ("salon_id")'),
    ('CREATE INDEX "report_agent_id" ON "report" ("agent_id")'),
    (
        'CREATE UNIQUE INDEX "report_salon_id_message_seq_agent_id" ON "report" '
        '("salon_id", "message_seq", "agent_id")'
    ),
)


STEP_2_HEARD_SQL = (
    'UPDATE "invitation" SET "heard_seq" = (SELECT COALESCE(MAX("message"."seq"), 0) '
    'FROM "message" WHERE "message"."salon_id" = "invitation"."salon_id")'
)


def _step_2(db: SqliteDatabase, now: datetime) -> None:
    migrator = SqliteMigrator(db)
    run_operations(
        migrator.add_column("agent", "motivation", TextField(default="")),
        migrator.add_column("agent", "assumptions", TextField(default="")),
        migrator.add_column("salon", "goal", TextField(default="")),
        migrator.add_column("salon", "stretch_goal", TextField(default="")),
        migrator.add_column("invitation", "engagement", FloatField(default=START_ENGAGEMENT)),
        migrator.add_column("invitation", "low_streak", IntegerField(default=0)),
        migrator.add_column("invitation", "heard_seq", IntegerField(default=0)),
        migrator.add_column("tokenusage", "reasoning_tokens", IntegerField(default=0)),
    )
    for statement in STEP_2_SQL:
        _execute(db, statement)
    _execute(db, STEP_2_HEARD_SQL)


STEP_3_MAX_AGENTS = 6

STEP_3_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "setting" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"key" VARCHAR(255) NOT NULL, "value" TEXT NOT NULL, "updated_at" TEXT NOT NULL)'
    ),
    ('CREATE UNIQUE INDEX "setting_key" ON "setting" ("key")'),
)

STEP_3_AGENT_SQL = (
    "INSERT INTO agent (name, role, company, politeness, intensity, verbosity, "
    "curiosity, contrarianism, knowledge, positions, model, temperature, max_tokens, "
    "reasoning_effort, token_cap, kind, motivation, assumptions, created_at) VALUES "
    "(?, '', '', 5, 5, 5, 5, 5, '', '', '', 0.8, 300, 'model_default', 100000, ?, '', '', ?)"
)


def _step_3(db: SqliteDatabase, now: datetime) -> None:
    migrator = SqliteMigrator(db)
    run_operations(
        migrator.add_column("salon", "max_agents", IntegerField(default=STEP_3_MAX_AGENTS)),
    )
    for statement in STEP_3_SQL:
        _execute(db, statement)
    stamp = now.isoformat(timespec="microseconds")
    for name, kind in (("The Rapporteur", "rapporteur"), ("The auto Chair", "chair")):
        db.execute_sql(  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
            STEP_3_AGENT_SQL, (name, kind, stamp)
        )


STEP_4_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "arcstate" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"salon_id" INTEGER NOT NULL, "message_seq" INTEGER NOT NULL, '
        '"phase" VARCHAR(255) NOT NULL, "taking_sides" REAL NOT NULL, '
        '"disagreement" REAL NOT NULL, "heat" REAL NOT NULL, "stage" INTEGER NOT NULL, '
        '"moved_since_debate" INTEGER NOT NULL, "answers" REAL NOT NULL, '
        '"forks" REAL NOT NULL, "repeats" REAL NOT NULL, "ignores" REAL NOT NULL, '
        '"servile" INTEGER NOT NULL, "episodes" TEXT NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE CASCADE)'
    ),
    ('CREATE INDEX "arcstate_salon_id" ON "arcstate" ("salon_id")'),
    (
        'CREATE UNIQUE INDEX "arcstate_salon_id_message_seq" ON "arcstate" '
        '("salon_id", "message_seq")'
    ),
)


def _step_4(db: SqliteDatabase, now: datetime) -> None:
    for statement in STEP_4_SQL:
        _execute(db, statement)


STEP_5_HUES = ("rose", "ember", "ochre", "moss", "teal", "ocean", "iris", "plum")

STEP_5_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "agentchange" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"agent_id" INTEGER NOT NULL, "kind" VARCHAR(255) NOT NULL, '
        '"field" VARCHAR(255) NOT NULL, "before" TEXT, "after" TEXT, '
        '"snapshot" TEXT NOT NULL, "author" VARCHAR(255) NOT NULL, "salon_id" INTEGER, '
        '"reason" TEXT NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE SET NULL)'
    ),
    ('CREATE INDEX "agentchange_agent_id" ON "agentchange" ("agent_id")'),
    ('CREATE INDEX "agentchange_salon_id" ON "agentchange" ("salon_id")'),
)
STEP_5_MEMBER_IDS_SQL = "SELECT id FROM agent WHERE kind = 'member' ORDER BY id"
STEP_5_HUE_SQL = "UPDATE agent SET hue = ? WHERE id = ?"
STEP_5_MEMBERS_SQL = (
    "SELECT id, name, hue, role, company, politeness, intensity, verbosity, curiosity, "
    "contrarianism, knowledge, positions, motivation, assumptions, model, temperature, "
    "max_tokens, reasoning_effort, token_cap, created_at FROM agent "
    "WHERE kind = 'member' ORDER BY id"
)
STEP_5_FIELDS = (
    "name", "hue", "role", "company", "politeness", "intensity", "verbosity", "curiosity",
    "contrarianism", "knowledge", "positions", "motivation", "assumptions", "model",
    "temperature", "max_tokens", "reasoning_effort", "token_cap",
)  # fmt: skip
STEP_5_CHANGE_SQL = (
    "INSERT INTO agentchange (agent_id, kind, field, before, after, snapshot, author, "
    "salon_id, reason, created_at) VALUES (?, 'created', '', NULL, NULL, ?, 'you', NULL, '', ?)"
)


def _step_5(db: SqliteDatabase, now: datetime) -> None:
    migrator = SqliteMigrator(db)
    run_operations(migrator.add_column("agent", "hue", CharField(default=STEP_5_HUES[0])))
    for statement in STEP_5_SQL:
        _execute(db, statement)
    member_ids = [cast(int, row[0]) for row in _fetchall(db, STEP_5_MEMBER_IDS_SQL)]
    for index, agent_id in enumerate(member_ids):
        hue = STEP_5_HUES[index % len(STEP_5_HUES)]
        db.execute_sql(STEP_5_HUE_SQL, (hue, agent_id))  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
    for row in _fetchall(db, STEP_5_MEMBERS_SQL):
        snapshot = dict(zip(STEP_5_FIELDS, row[1:-1], strict=True))
        db.execute_sql(  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
            STEP_5_CHANGE_SQL, (row[0], json.dumps(snapshot, ensure_ascii=False), row[-1])
        )


STEP_6_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "reaction_new" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"message_id" INTEGER NOT NULL, "author_id" INTEGER, '
        '"emoji" VARCHAR(255) NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("message_id") REFERENCES "message" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("author_id") REFERENCES "agent" ("id"))'
    ),
    (
        'INSERT INTO "reaction_new" ("id", "message_id", "author_id", "emoji", "created_at") '
        'SELECT "id", "message_id", "author_id", "emoji", "created_at" FROM "reaction"'
    ),
    ('DROP TABLE "reaction"'),
    ('ALTER TABLE "reaction_new" RENAME TO "reaction"'),
    ('CREATE INDEX "reaction_message_id" ON "reaction" ("message_id")'),
    ('CREATE INDEX "reaction_author_id" ON "reaction" ("author_id")'),
    (
        'CREATE UNIQUE INDEX "reaction_message_id_author_id_emoji" ON "reaction" '
        '("message_id", "author_id", "emoji")'
    ),
)


def _step_6(db: SqliteDatabase, now: datetime) -> None:
    for statement in STEP_6_SQL:
        _execute(db, statement)
    migrator = SqliteMigrator(db)
    run_operations(migrator.add_column("salon", "stretch_cast", TextField(default="[]")))


STEP_7_SQL = (
    'UPDATE "invitation" SET "turn_seq" = COALESCE((SELECT MAX("seq") FROM "message" '
    'WHERE "message"."salon_id" = "invitation"."salon_id"), 0)'
)


def _step_7(db: SqliteDatabase, now: datetime) -> None:
    """Every agent has read its salon so far: no old mention comes back to life."""
    migrator = SqliteMigrator(db)
    run_operations(migrator.add_column("invitation", "turn_seq", IntegerField(default=0)))
    _execute(db, STEP_7_SQL)


STEP_8_SQL = (
    'CREATE INDEX "streamentry_salon_id_created_at_id" ON "streamentry" '
    '("salon_id", "created_at", "id")',
    'CREATE INDEX "salonevent_salon_id_created_at_id" ON "salonevent" '
    '("salon_id", "created_at", "id")',
    'CREATE INDEX "agentchange_agent_id_created_at_id" ON "agentchange" '
    '("agent_id", "created_at", "id")',
)


def _step_8(db: SqliteDatabase, now: datetime) -> None:
    """Indexes for reading the Salon stream a page at a time."""
    for statement in STEP_8_SQL:
        _execute(db, statement)


STEP_9_CONVERSATION_MAX_TOKENS = 3000
STEP_9_SUMMARY_MAX_TOKENS = 600


def _step_9(db: SqliteDatabase, now: datetime) -> None:
    """The running summary, the last event it covers, and each salon's two lengths."""
    migrator = SqliteMigrator(db)
    run_operations(
        migrator.add_column("salon", "stretch_summary", TextField(default="")),
        migrator.add_column("salon", "stretch_summary_seq", IntegerField(default=0)),
        migrator.add_column(
            "salon",
            "conversation_max_tokens",
            IntegerField(default=STEP_9_CONVERSATION_MAX_TOKENS),
        ),
        migrator.add_column(
            "salon",
            "summary_max_tokens",
            IntegerField(default=STEP_9_SUMMARY_MAX_TOKENS),
        ),
    )


def _step_10(db: SqliteDatabase, now: datetime) -> None:
    """The highest number a salon was given, so that no number is given twice."""
    _execute(
        db,
        'CREATE TABLE "salonnumber" ("id" INTEGER NOT NULL PRIMARY KEY, "last" INTEGER NOT NULL)',
    )
    _execute(db, 'INSERT INTO "salonnumber" ("last") SELECT COALESCE(MAX("id"), 0) FROM "salon"')


def _step_11(db: SqliteDatabase, now: datetime) -> None:
    """The Rapporteur's own temperature, which it wrote at before it could be set."""
    _execute(db, "UPDATE agent SET temperature = 0.3 WHERE kind = 'rapporteur'")


STEP_12_SWITCHES = ("takes_notes", "changes_itself")


def _step_12(db: SqliteDatabase, now: datetime) -> None:
    """The user's part of an agent's memory, its own notes, its two switches, and what moved it."""
    migrator = SqliteMigrator(db)
    run_operations(
        migrator.add_column("agent", "takes_notes", BooleanField(default=True)),
        migrator.add_column("agent", "changes_itself", BooleanField(default=True)),
        migrator.add_column("agent", "memory", TextField(default="")),
        migrator.add_column("agent", "memory_notes", TextField(default="")),
        migrator.add_column("agent", "knowledge_notes", TextField(default="")),
        migrator.add_column("agentchange", "moved_by_seq", IntegerField(null=True)),
        migrator.add_column("agentchange", "moved_by", CharField(default="")),
    )
    rows = _fetchall(db, "SELECT id, snapshot FROM agentchange WHERE kind IN ('created', 'reset')")
    for row_id, text in rows:
        snapshot = json.loads(text)
        for switch in STEP_12_SWITCHES:
            snapshot[switch] = True
        db.execute_sql(  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
            "UPDATE agentchange SET snapshot = ? WHERE id = ?",
            (json.dumps(snapshot, ensure_ascii=False), row_id),
        )


STEPS: tuple[Callable[[SqliteDatabase, datetime], None], ...] = (
    _step_1,
    _step_2,
    _step_3,
    _step_4,
    _step_5,
    _step_6,
    _step_7,
    _step_8,
    _step_9,
    _step_10,
    _step_11,
    _step_12,
)
SCHEMA_VERSION = len(STEPS)


def _table_names(db: SqliteDatabase) -> set[str]:
    rows = _fetchall(db, "SELECT name FROM sqlite_master WHERE type = 'table'")
    return {cast(str, row[0]) for row in rows}


def current_version(db: SqliteDatabase) -> int | None:
    """The stored schema version, or None when the database has no version row."""
    if "schemaversion" not in _table_names(db):
        return None
    rows = _fetchall(db, "SELECT version FROM schemaversion LIMIT 1")
    return None if not rows else cast(int, rows[0][0])


def migrate(db: SqliteDatabase, now: datetime) -> int:
    """Bring the database to this app's schema version, one step at a time."""
    names = _table_names(db)
    if "schemaversion" not in names and any(not name.startswith("sqlite_") for name in names):
        raise MigrationError(DATABASE_UNVERSIONED)
    with db.bind_ctx([SchemaVersion]):
        if "schemaversion" not in names:
            db.create_tables([SchemaVersion])
        stored = current_version(db)
        version = stored or 0
        if version > SCHEMA_VERSION:
            raise MigrationError(DATABASE_NEWER.format(version=version, known=SCHEMA_VERSION))
        has_row = stored is not None
        foreign_keys = db.pragma("foreign_keys")
        db.pragma("foreign_keys", 0)
        try:
            for index in range(version, SCHEMA_VERSION):
                with db.atomic():
                    STEPS[index](db, now)
                    broken = _fetchall(db, "PRAGMA foreign_key_check")
                    if broken:
                        raise MigrationError(STEP_BROKE_A_KEY.format(step=index + 1, rows=broken))
                    if has_row:
                        SchemaVersion.update(version=index + 1).execute()
                    else:
                        SchemaVersion.insert(version=index + 1).execute()
                        has_row = True
        finally:
            db.pragma("foreign_keys", foreign_keys)
        return SCHEMA_VERSION
