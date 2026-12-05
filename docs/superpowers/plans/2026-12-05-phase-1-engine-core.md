# Phase 1: The Engine Core — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, section *How the builder works*. Do the tasks in order, one commit each, on the branch `phase-1-engine-core`. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** The salon's engine without any UI: agents with traits take the floor by the Director's rules, compose through one model client in a fixed prompt order, reply in validated JSON, and are stored, counted and capped in SQLite. Proven by simulations; the Director's numbers gathered in one settings object and tried from the terminal at no cost; seen working in a terminal demo against the real endpoint.

**Architecture:** Plain modules under `src/causeurs/`, each with one job. A `Room` reads and writes one salon (every write is stored, then published to an in-process `Hub`). A `SalonEngine` runs beats: the `RulesDirector` picks speakers from a `RoomView`, the prompt builder turns each pick into a `ChatRequest`, the model client answers under a ceiling, `get_reply` validates (one repair), and action handlers apply the reply through the `Room`. Time and randomness come in from outside (`Clock`, `random.Random`). Nothing in the web app changes in this phase.

**Tech Stack:** Python 3.11, Peewee 4 (SQLite, WAL), `openai` (AsyncOpenAI against any OpenAI-compatible base URL), Pydantic 2 for the reply schema, pytest with pytest-asyncio (auto mode), `httpx2` (already a dev dependency) for a mock HTTP transport.

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (the product), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (binding decisions 1, 2, 6, 7, 8 (beat only), 9 (rules only), 10, 12, 13), `docs/roadmap.md` (phase 1).

## Global Constraints

Every task's requirements include these. Values are exact.

- Python 3.11. `./causeurs.sh check` (ruff lint and format, mypy strict, shellcheck, pytest) passes before every commit.
- Runtime dependencies added in this phase: `peewee`, `openai`, `pydantic`, all three in Task 1 with `uv add peewee openai pydantic`. Nothing else. Tests use `httpx2` (already in the dev group); never `import httpx`.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors, and an `httpx2.MockTransport`.
- Engine and Director code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly. It uses the `Clock` and the `random.Random` it is given. The only real-time code is `SystemClock` (Task 4) and `demo.main` (Task 15).
- Datetimes are timezone-aware UTC. Peewee stores them through `UtcDateTimeField` (Task 2).
- Write first, then publish: a message, state change or counter is stored, together with its `RoomEvent` row, before the `Hub` gets the update.
- Room updates and toasts stay apart: different types (`RoomUpdate`, `Toast`); a toast's text never contains message text.
- The prompt order is fixed: ground rules and reply format → who the agent is, temperament, positions → knowledge → (memory, phase 5) → this salon → the conversation. `test_prompt_sections_keep_the_cache_order` pins it.
- Tokens only. No prices or money anywhere.
- Personality traits are integers from 0 to 10; default 5.
- An agent's token cap counts its tokens **in one salon**. Caps count **prompt + completion** tokens.
- Structured replies use `response_format={"type": "json_object"}`; the JSON shape is described in the prompt.
- The Director's "waiting" is the number of messages posted since the agent last spoke.
- Defaults (owner, 2026-12-05): ceiling on calls in flight 3; agent token cap 100,000 per salon; room token cap 500,000; model call timeout 90 s; rest between beats 2 s; last 30 messages in the prompt; agent temperature 0.8, max length 600 tokens, reasoning effort unset; at most 3 agents in a burst.
- Exact texts (prompt text, toasts, logs, names, payload keys) are exact, character for character.
- Logs use `logging.getLogger(__name__)`; no emojis; never log prompts or secrets.
- Every function, including tests, has type hints (`-> None` on tests). A docstring for every module, and for any function whose purpose is not obvious from its name.
- `# type: ignore` and `# noqa` only with a reason on the same line. Ruff's pylint rules are on: at most 5 arguments per function (not counting `self`), which is why `SalonEngine` takes an `EngineOptions`.
- Peewee and mypy: every model inherits `id = AutoField()` from `BaseModel`. Do not use backrefs (mypy cannot see them); query the related model instead. Peewee's `.tuples()` is untyped: wrap its result in `typing.cast(Iterable[tuple[...]], ...)`. `UtcDateTimeField` attributes read as `Any`; that is expected.
- Test helpers live in `tests/fakes.py` and `tests/factories.py` and are imported as `from fakes import ...` and `from factories import ...` (pytest puts `tests/` on the path; mypy finds them). No test code goes into `src/`.
- The database schema may change freely until phase 3: there is no real data yet and no migrations.

## Settled with the owner for this phase (2026-12-05)

Recorded here so the reviewer can check the code against them; the builder needs nothing beyond the constraints above.

1. Traits 0–10. 2. Agent caps per salon. 3. `json_object` plus the shape in the prompt. 4. Waiting in messages, not seconds. 5. The fixed instructions come first in the prompt, before the persona (the most cache-friendly place). 6. Caps count prompt + completion. 7. The defaults above. 8. The demo takes one `--model` for all agents, uses an in-memory database, and stops at 30,000 tokens or 12 beats by default.
9. Every number that shapes the Director lives in one `DirectorSettings` object, so phase 2 can store it in global settings and phase 3 can show it in the settings screen. A `./causeurs.sh simulate` command tries other values against a stand-in model, at no cost.

Decisions the reviewer made inside those (the owner may veto in review): the Director's formula and its default settings (Task 9), checked by a simulation of 23 seeds before writing this plan; "just spoke" means *picked in the previous beat*, so an agent who passed or failed also yields the floor once; when the Chair has given someone the floor (`give_floor`), that agent speaks next, alone, in every mode; @-mentions match a full name or a first name; an agent's cap is checked after each of its turns and at the start of each beat; the room cap at the start of each beat, so one beat can overshoot it by at most its own calls.

## File structure

| File | Responsibility |
|---|---|
| `src/causeurs/settings.py` | `Settings` from the environment; phase 1 defaults as constants |
| `src/causeurs/models.py` | Enums, `UtcDateTimeField`, the Peewee models, the `database` object |
| `src/causeurs/db.py` | `init_db()` and `open_database()` (data folder, WAL) |
| `src/causeurs/names.py` | Built-in neutral names; `generate_name()` |
| `src/causeurs/clock.py` | `Clock` protocol, `SystemClock` |
| `src/causeurs/model_client.py` | `ChatRequest`/`ChatResult`, `ModelClient` protocol, `ModelCallError`, `OpenAIModelClient` with our retry rule |
| `src/causeurs/reply.py` | The `Reply` schema, `parse_reply()`, `get_reply()` with one repair attempt |
| `src/causeurs/hub.py` | `RoomUpdate`, `Toast`, the in-process `Hub` |
| `src/causeurs/director.py` | `DirectorSettings`, `Candidate`, `RoomView`, `Director` protocol, `RulesDirector` |
| `src/causeurs/prompt.py` | Prompt texts, `Transcript`, `build_request()` in the fixed order |
| `src/causeurs/room.py` | `Room`: reads for the Director and the prompt; store-then-publish writes |
| `src/causeurs/actions.py` | One handler per reply field; `apply_reply()` |
| `src/causeurs/engine.py` | `EngineOptions`, `SalonEngine`: beats, ceiling, caps, failures |
| `src/causeurs/simulate.py` | The simulate command: Director settings against a stand-in model, with figures |
| `src/causeurs/demo.py` | The terminal demo |
| `tests/conftest.py` | The `db` fixture (fresh in-memory database) |
| `tests/factories.py` | `make_agent()`, `make_salon()` |
| `tests/fakes.py` | `FakeClock`, `FakeModelClient`, `RecordingHub`, `ScriptedDirector`, `EveryoneDirector` |
| `causeurs.sh`, `README.md` | The `simulate` and `demo` commands and their documentation |

## Review Focus

Inputs and conditions the spec implies but does not spell out, most likely to bite first. Each has its test in the task that owns the code.

1. A model wraps its JSON in a Markdown code fence or adds a sentence around it: the reply is still read, without a repair call. (Task 6: `test_strips_a_code_fence`, `test_ignores_prose_around_the_object`.)
2. A model writes `null` for a list, `"Up"` for the hand, or adds a field of its own: accepted as meant, not failed. (Task 6: `test_forgiving_about_null_lists_hand_case_and_extra_fields`.)
3. The gateway returns no `usage`: tokens are estimated from text length, so caps still bind. (Task 5: `test_missing_usage_is_estimated_from_text_length`.)
4. A reply @-mentions someone not in the room, or itself, or quotes a message number that does not exist: those references are dropped and the message is still posted. (Task 11: `test_unknown_quotes_and_names_are_dropped_but_the_message_stays`.)
5. The user raises the cap of a Spent agent: it comes back at the next beat. (Task 12: `test_raising_the_cap_brings_a_spent_agent_back`.)

---

### Task 1: Dependencies and settings

**Files:**
- Modify: `pyproject.toml`, `uv.lock` (through `uv add` only)
- Create: `src/causeurs/settings.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Settings(data_dir: Path, model_base_url: str, model_api_key: str)` (frozen dataclass); `SettingsError(Exception)`; `load_settings(env: Mapping[str, str]) -> Settings`; constants `CALL_CEILING`, `AGENT_TOKEN_CAP`, `ROOM_TOKEN_CAP`, `MODEL_TIMEOUT_SECONDS`, `BEAT_REST_SECONDS`, `RECENT_MESSAGES`, `AGENT_TEMPERATURE`, `AGENT_MAX_TOKENS`.

- [ ] **Step 1: Create the branch and add the dependencies**

```bash
git checkout -b phase-1-engine-core
uv add peewee openai pydantic
```

Expected: `pyproject.toml` lists `openai`, `peewee` and `pydantic` under `dependencies`; `uv.lock` changed.

- [ ] **Step 2: Write the failing test** — `tests/test_settings.py`:

```python
"""Settings from the environment."""

from pathlib import Path

import pytest

from causeurs.settings import SettingsError, load_settings

ENV = {
    "CAUSEURS_MODEL_BASE_URL": "http://gateway:4000/v1",
    "CAUSEURS_MODEL_API_KEY": "key",
}


def test_reads_the_model_endpoint() -> None:
    settings = load_settings(ENV)

    assert settings.model_base_url == "http://gateway:4000/v1"
    assert settings.model_api_key == "key"


def test_data_dir_defaults_to_data() -> None:
    assert load_settings(ENV).data_dir == Path("data")


def test_data_dir_comes_from_the_environment() -> None:
    settings = load_settings({**ENV, "CAUSEURS_DATA_DIR": "/srv/causeurs"})

    assert settings.data_dir == Path("/srv/causeurs")


@pytest.mark.parametrize("name", ["CAUSEURS_MODEL_BASE_URL", "CAUSEURS_MODEL_API_KEY"])
def test_a_missing_value_fails_loudly(name: str) -> None:
    with pytest.raises(SettingsError, match=f"{name} is not set"):
        load_settings({**ENV, name: ""})
```

- [ ] **Step 3: Run it to see it fail**

Run: `uv run pytest tests/test_settings.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.settings'`.

- [ ] **Step 4: Write `src/causeurs/settings.py`**

Module docstring: `"""Settings from the environment, and the defaults that phase 2 moves into the database."""`

These constants, exactly:

```python
CALL_CEILING = 3
AGENT_TOKEN_CAP = 100_000
ROOM_TOKEN_CAP = 500_000
MODEL_TIMEOUT_SECONDS = 90.0
BEAT_REST_SECONDS = 2.0
RECENT_MESSAGES = 30
AGENT_TEMPERATURE = 0.8
AGENT_MAX_TOKENS = 600
```

`SettingsError(Exception)`; `Settings` as a frozen dataclass with the three fields above; `load_settings(env)`:
- `CAUSEURS_MODEL_BASE_URL`, then `CAUSEURS_MODEL_API_KEY`: missing or empty raises `SettingsError(f"{name} is not set")`, checked in that order.
- `data_dir` is `Path(env["CAUSEURS_DATA_DIR"])` when set and not empty, else `Path("data")`. (In the container the variable is not passed, so the app uses `/app/data`, the mounted folder.)

- [ ] **Step 5: Run the test to see it pass**

Run: `uv run pytest tests/test_settings.py -v`
Expected: 5 passed.

- [ ] **Step 6: Run the check and commit**

```bash
./causeurs.sh check
git add pyproject.toml uv.lock src/causeurs/settings.py tests/test_settings.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add settings from the environment and the engine's dependencies"
```

---

### Task 2: The database and the data models

**Files:**
- Create: `src/causeurs/models.py`, `src/causeurs/db.py`, `tests/conftest.py`, `tests/factories.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Consumes: `Settings` and the default constants (Task 1).
- Produces: `database` (a `peewee.SqliteDatabase(None)`, in `models.py`); enums `Mode`, `SalonState`, `AgentState`, `UsageKind`; models `Agent`, `Salon`, `Invitation`, `Message`, `Mention`, `Reaction`, `RoomEvent`, `TokenUsage`; `MODELS` (list of the eight); `init_db(path: str | Path) -> SqliteDatabase`; `open_database(settings: Settings) -> SqliteDatabase`. Test helpers: the `db` fixture; `T0`, `make_agent(name: str = "Sally Fisher", **fields: Any) -> Agent`, `make_salon(*agents: Agent, **fields: Any) -> Salon`.

- [ ] **Step 1: Write the test helpers** — `tests/conftest.py`:

```python
"""Shared fixtures."""

from collections.abc import Iterator

import pytest
from peewee import SqliteDatabase

from causeurs.db import init_db


@pytest.fixture
def db() -> Iterator[SqliteDatabase]:
    """A fresh in-memory database for one test."""
    database = init_db(":memory:")
    yield database
    database.close()
```

`tests/factories.py`:

```python
"""Builders for test data. Import with `from factories import ...`."""

from datetime import UTC, datetime
from typing import Any

from causeurs.models import Agent, Invitation, Salon, SalonState

T0 = datetime(2026, 12, 5, tzinfo=UTC)


def make_agent(name: str = "Sally Fisher", **fields: Any) -> Agent:
    values: dict[str, Any] = {"role": "semiotician", "model": "test-model", "created_at": T0}
    values.update(fields)
    return Agent.create(name=name, **values)


def make_salon(*agents: Agent, **fields: Any) -> Salon:
    """A running salon with the given agents invited."""
    values: dict[str, Any] = {
        "topic": "The triangle of meaning",
        "state": SalonState.RUNNING.value,
        "created_at": T0,
    }
    values.update(fields)
    salon = Salon.create(**values)
    for agent in agents:
        Invitation.create(salon=salon, agent=agent)
    return salon
```

- [ ] **Step 2: Write the failing test** — `tests/test_models.py`:

```python
"""The database and the data models."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from factories import T0, make_agent, make_salon
from peewee import IntegrityError, SqliteDatabase

from causeurs.db import open_database
from causeurs.models import (
    Agent,
    AgentState,
    Invitation,
    Message,
    Mode,
    Salon,
    SalonState,
    database,
)
from causeurs.settings import Settings


def test_open_database_creates_the_file_in_wal_mode(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", model_base_url="u", model_api_key="k")

    open_database(settings)
    try:
        assert (tmp_path / "data" / "causeurs.db").exists()
        assert database.pragma("journal_mode") == "wal"
        assert database.pragma("foreign_keys") == 1
    finally:
        database.close()


def test_datetimes_round_trip_as_aware_utc(db: SqliteDatabase) -> None:
    oslo = timezone(timedelta(hours=1))
    agent = make_agent(created_at=datetime(2026, 12, 5, 1, 37, 19, tzinfo=oslo))

    stored = Agent.get_by_id(agent.id)

    assert stored.created_at == datetime(2026, 12, 5, 0, 37, 19, tzinfo=UTC)
    assert stored.created_at.tzinfo is not None


def test_naive_datetimes_are_refused(db: SqliteDatabase) -> None:
    with pytest.raises(ValueError, match="naive datetime"):
        make_agent(created_at=datetime(2026, 12, 5))  # noqa: DTZ001  # the point of the test


def test_new_records_get_the_planned_defaults(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(agent)
    invitation = Invitation.get(Invitation.salon == salon, Invitation.agent == agent)

    assert (agent.politeness, agent.intensity, agent.verbosity) == (5, 5, 5)
    assert (agent.curiosity, agent.contrarianism) == (5, 5)
    assert agent.temperature == 0.8
    assert agent.max_tokens == 600
    assert agent.reasoning_effort == ""
    assert agent.token_cap == 100_000
    fresh = Salon.create(created_at=T0)
    assert fresh.mode == Mode.FREE_FLOOR
    assert fresh.state == SalonState.PAUSED
    assert fresh.token_cap == 500_000
    assert fresh.beat == 0
    assert invitation.state == AgentState.LISTENING
    assert invitation.snoozed is False
    assert invitation.hand_raised_at is None
    assert invitation.last_picked_beat == 0


def test_message_seq_is_unique_per_salon(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(agent)
    Message.create(salon=salon, seq=1, author=agent, text="a", beat=1, created_at=T0)

    with pytest.raises(IntegrityError):
        Message.create(salon=salon, seq=1, author=agent, text="b", beat=1, created_at=T0)
```

- [ ] **Step 3: Run it to see it fail**

Run: `uv run pytest tests/test_models.py -v`
Expected: FAIL at collection, `ModuleNotFoundError: No module named 'causeurs.db'` (or `causeurs.models`).

- [ ] **Step 4: Write `src/causeurs/models.py`**

The schema is the decision here, so the file is given whole. Stored enum values are their `.value` strings; reading a field gives a plain `str`, which compares equal to the `StrEnum` member.

```python
"""The data models, stored with Peewee. Datetimes are timezone-aware UTC."""

from datetime import UTC, datetime
from enum import StrEnum

from peewee import (
    AutoField,
    BooleanField,
    CharField,
    DateTimeField,
    FloatField,
    ForeignKeyField,
    IntegerField,
    Model,
    SqliteDatabase,
    TextField,
)

from causeurs.settings import (
    AGENT_MAX_TOKENS,
    AGENT_TEMPERATURE,
    AGENT_TOKEN_CAP,
    ROOM_TOKEN_CAP,
)

database = SqliteDatabase(None)


class Mode(StrEnum):
    FREE_FLOOR = "free_floor"
    TOWN_HALL = "town_hall"
    CHAIR_LED = "chair_led"


class SalonState(StrEnum):
    RUNNING = "running"
    RUNNING_UNATTENDED = "running_unattended"
    PAUSED = "paused"
    CLOSED = "closed"


class AgentState(StrEnum):
    LISTENING = "listening"
    COMPOSING = "composing"
    SPENT = "spent"


class UsageKind(StrEnum):
    SPEAKING = "speaking"
    LISTENING = "listening"


class UtcDateTimeField(DateTimeField):
    """A timezone-aware datetime, stored as UTC ISO 8601 text that sorts correctly."""

    field_type = "TEXT"

    def db_value(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime; use a timezone-aware UTC datetime")
        return value.astimezone(UTC).isoformat(timespec="microseconds")

    def python_value(self, value: str | None) -> datetime | None:
        return None if value is None else datetime.fromisoformat(value)


class BaseModel(Model):
    id = AutoField()

    class Meta:
        database = database


class Agent(BaseModel):
    name = CharField()
    role = CharField(default="")
    company = CharField(default="")
    politeness = IntegerField(default=5)
    intensity = IntegerField(default=5)
    verbosity = IntegerField(default=5)
    curiosity = IntegerField(default=5)
    contrarianism = IntegerField(default=5)
    knowledge = TextField(default="")
    positions = TextField(default="")
    model = CharField()
    temperature = FloatField(default=AGENT_TEMPERATURE)
    max_tokens = IntegerField(default=AGENT_MAX_TOKENS)
    reasoning_effort = CharField(default="")
    token_cap = IntegerField(default=AGENT_TOKEN_CAP)
    created_at = UtcDateTimeField()


class Salon(BaseModel):
    topic = TextField(default="")
    mode = CharField(default=Mode.FREE_FLOOR.value)
    state = CharField(default=SalonState.PAUSED.value)
    token_cap = IntegerField(default=ROOM_TOKEN_CAP)
    beat = IntegerField(default=0)
    floor_agent = ForeignKeyField(Agent, null=True, on_delete="SET NULL")
    created_at = UtcDateTimeField()


class Invitation(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    snoozed = BooleanField(default=False)
    state = CharField(default=AgentState.LISTENING.value)
    hand_raised_at = UtcDateTimeField(null=True)
    last_picked_beat = IntegerField(default=0)

    class Meta:
        indexes = ((("salon", "agent"), True),)


class Message(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    seq = IntegerField()
    author = ForeignKeyField(Agent)
    text = TextField()
    quote_seq = IntegerField(null=True)
    beat = IntegerField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "seq"), True),)


class Mention(BaseModel):
    message = ForeignKeyField(Message, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")


class Reaction(BaseModel):
    message = ForeignKeyField(Message, on_delete="CASCADE")
    author = ForeignKeyField(Agent)
    emoji = CharField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("message", "author", "emoji"), True),)


class RoomEvent(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    seq = IntegerField()
    kind = CharField()
    payload = TextField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "seq"), True),)


class TokenUsage(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    kind = CharField()
    prompt_tokens = IntegerField()
    completion_tokens = IntegerField()
    created_at = UtcDateTimeField()


MODELS = [Agent, Salon, Invitation, Message, Mention, Reaction, RoomEvent, TokenUsage]
```

Field notes for later tasks: `Agent.positions` holds one position per line; `Agent.reasoning_effort == ""` means "not sent"; `Salon.beat` counts beats; `Salon.floor_agent` is the agent the Chair called on; `Invitation.last_picked_beat` is the last beat the agent was given the floor; `Message.seq` and `RoomEvent.seq` each count from 1 per salon; `Message.quote_seq` is the `seq` of the quoted message.

- [ ] **Step 5: Write `src/causeurs/db.py`**

Module docstring: `"""Opening the SQLite database: one file in the data folder, WAL mode, foreign keys on."""`

- `init_db(path: str | Path) -> SqliteDatabase` — docstring `"""Open the database at path (":memory:" in tests) and create any missing tables."""`. Calls `database.init(str(path), pragmas={"journal_mode": "wal", "foreign_keys": 1})`, then `database.connect(reuse_if_open=True)`, then `database.create_tables(MODELS)`, and returns `database`.
- `open_database(settings: Settings) -> SqliteDatabase` — docstring `"""Create the data folder if needed and open causeurs.db in it."""`. `settings.data_dir.mkdir(parents=True, exist_ok=True)`, then `init_db(settings.data_dir / "causeurs.db")`.

`db.py` imports `MODELS` and `database` from `causeurs.models` (not the other way round, so there is no import cycle).

- [ ] **Step 6: Run the test to see it pass**

Run: `uv run pytest tests/test_models.py -v`
Expected: 5 passed.

- [ ] **Step 7: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/models.py src/causeurs/db.py tests/conftest.py tests/factories.py tests/test_models.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the SQLite database and the engine's data models"
```

---

### Task 3: The name generator

**Files:**
- Create: `src/causeurs/names.py`
- Test: `tests/test_names.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `FIRST_NAMES: tuple[str, ...]`, `LAST_NAMES: tuple[str, ...]`, `generate_name(rng: random.Random, avoid: Collection[str] = ()) -> str`.

- [ ] **Step 1: Write the failing test** — `tests/test_names.py`:

```python
"""The name generator."""

import random

from causeurs.names import FIRST_NAMES, LAST_NAMES, generate_name


def test_lists_are_long_and_free_of_duplicates() -> None:
    assert len(FIRST_NAMES) == 48
    assert len(LAST_NAMES) == 48
    assert len(set(FIRST_NAMES)) == len(FIRST_NAMES)
    assert len(set(LAST_NAMES)) == len(LAST_NAMES)


def test_a_name_is_a_first_and_a_last_name() -> None:
    first, last = generate_name(random.Random(1)).split(" ")

    assert first in FIRST_NAMES
    assert last in LAST_NAMES


def test_the_same_seed_gives_the_same_name() -> None:
    assert generate_name(random.Random(7)) == generate_name(random.Random(7))


def test_avoids_names_already_taken() -> None:
    taken = generate_name(random.Random(3))

    assert generate_name(random.Random(3), avoid={taken}) != taken


def test_gives_up_avoiding_after_twenty_tries() -> None:
    every_name = {f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES}

    assert generate_name(random.Random(3), avoid=every_name) in every_name
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_names.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.names'`.

- [ ] **Step 3: Write `src/causeurs/names.py`**

The whole file; the lists are exact:

```python
"""Neutral names for new agents, from built-in lists: free, instant and never "Furious Fred"."""

import random
from collections.abc import Collection

FIRST_NAMES = (
    "Ada", "Alma", "Anders", "Anna", "Arne", "Ben", "Bianca", "Carl",
    "Clara", "Dara", "David", "Edith", "Elena", "Emil", "Eva", "Felix",
    "Fred", "Greta", "Hana", "Hugo", "Ida", "Ines", "Ivan", "Jonas",
    "June", "Karin", "Lars", "Lea", "Leon", "Lina", "Luca", "Maja",
    "Marta", "Max", "Mira", "Nils", "Nina", "Noor", "Omar", "Paula",
    "Ravi", "Rosa", "Sally", "Sam", "Sara", "Tom", "Vera", "Yusuf",
)  # fmt: skip

LAST_NAMES = (
    "Abbott", "Alder", "Bauer", "Berg", "Brandt", "Carver", "Castillo", "Dahl",
    "Ellis", "Fischer", "Foster", "Garcia", "Haas", "Holm", "Iversen", "Jansen",
    "Keller", "Kowalski", "Lindqvist", "Lund", "Marsh", "Moreau", "Nakamura", "Novak",
    "Okafor", "Olsen", "Patel", "Perez", "Quinn", "Reyes", "Ruiz", "Sato",
    "Schmidt", "Silva", "Strand", "Tanaka", "Thorne", "Torres", "Varga", "Vogel",
    "Walsh", "Weber", "Wong", "Yilmaz", "Zimmer", "Hartley", "Mendes", "Rowe",
)  # fmt: skip

_ATTEMPTS = 20


def generate_name(rng: random.Random, avoid: Collection[str] = ()) -> str:
    """Return "First Last", trying up to 20 times to find one not in avoid."""
    name = ""
    for _ in range(_ATTEMPTS):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        if name not in avoid:
            break
    return name
```

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_names.py -v`
Expected: 5 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/names.py tests/test_names.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the name generator"
```

---

### Task 4: The injected clock

**Files:**
- Create: `src/causeurs/clock.py`, `tests/fakes.py`
- Test: `tests/test_clock.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Clock` (Protocol: `now() -> datetime`, `async sleep(seconds: float) -> None`); `SystemClock`. Test helper: `FakeClock(start: datetime = datetime(2026, 12, 5, tzinfo=UTC))` with `now()`, `async sleep(seconds)` and `sleeps: list[float]`.

The random source needs no module: code that needs randomness takes a `random.Random` instance (seeded in tests).

- [ ] **Step 1: Create `tests/fakes.py`** with the module docstring, imports and `FakeClock` only (later tasks add to it):

```python
"""Fakes for tests: a clock that moves only when slept, a scripted model client, directors."""

import asyncio
from datetime import UTC, datetime, timedelta


class FakeClock:
    """Starts at 2026-12-05 00:00 UTC; sleep() advances it at once and records the seconds."""

    def __init__(self, start: datetime = datetime(2026, 12, 5, tzinfo=UTC)) -> None:
        self._now = start
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self._now += timedelta(seconds=seconds)
        await asyncio.sleep(0)
```

- [ ] **Step 2: Write the failing test** — `tests/test_clock.py`:

```python
"""The clocks."""

from datetime import UTC, datetime, timedelta

from fakes import FakeClock

from causeurs.clock import SystemClock


def test_system_clock_is_aware_utc() -> None:
    assert SystemClock().now().tzinfo == UTC


async def test_system_clock_sleeps() -> None:
    await SystemClock().sleep(0)


async def test_fake_clock_moves_only_when_slept() -> None:
    clock = FakeClock()
    start = clock.now()

    await clock.sleep(2.5)

    assert start == datetime(2026, 12, 5, tzinfo=UTC)
    assert clock.now() == start + timedelta(seconds=2.5)
    assert clock.sleeps == [2.5]
```

- [ ] **Step 3: Run it to see it fail**

Run: `uv run pytest tests/test_clock.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.clock'`.

- [ ] **Step 4: Write `src/causeurs/clock.py`** — the whole file:

```python
"""The clock the engine is given, so tests can control time."""

import asyncio
from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...

    async def sleep(self, seconds: float) -> None: ...


class SystemClock:
    """Real time, in UTC."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)
```

- [ ] **Step 5: Run the test to see it pass**

Run: `uv run pytest tests/test_clock.py -v`
Expected: 3 passed.

- [ ] **Step 6: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/clock.py tests/fakes.py tests/test_clock.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the injected clock and a fake one for tests"
```

---

### Task 5: The model client

**Files:**
- Create: `src/causeurs/model_client.py`
- Modify: `tests/fakes.py` (add `FakeModelClient`)
- Test: `tests/test_model_client.py`

**Interfaces:**
- Consumes: `MODEL_TIMEOUT_SECONDS` (Task 1).
- Produces:
  - `ChatMessage(role: Literal["system", "user", "assistant"], content: str)`, `ChatRequest(model: str, messages: tuple[ChatMessage, ...], temperature: float, max_tokens: int, reasoning_effort: str | None = None)`, `ChatResult(text: str, prompt_tokens: int, completion_tokens: int)` — frozen dataclasses.
  - `ModelCallError(reason: str, *, retryable: bool = False)` with attribute `retryable`; `str(error)` is the reason.
  - `ModelClient` (Protocol): `async def chat(self, request: ChatRequest) -> ChatResult`.
  - `estimate_tokens(text: str) -> int`.
  - `OpenAIModelClient(base_url: str, api_key: str, *, timeout: float = MODEL_TIMEOUT_SECONDS, client: AsyncOpenAI | None = None)`.
  - Test helper `FakeModelClient(script: Iterable[str | Exception] = (), *, prompt_tokens: int = 100, completion_tokens: int = 20)` with `requests`, `in_flight`, `max_in_flight`.

- [ ] **Step 1: Add `FakeModelClient` to `tests/fakes.py`**

Add these imports at the top of the file, then run `uv run ruff check --fix tests/fakes.py` so they are in ruff's order:

```python
import json
from collections import deque
from collections.abc import Iterable

from causeurs.model_client import ChatRequest, ChatResult
```

and this class after `FakeClock`:

```python
class FakeModelClient:
    """Returns the scripted items in order (a str is the reply text; an exception is raised),
    then a default reply {"message": "Line <n>"}, n counting every call from 1.
    Each call yields to the event loop a few times, so concurrent calls overlap."""

    def __init__(
        self,
        script: Iterable[str | Exception] = (),
        *,
        prompt_tokens: int = 100,
        completion_tokens: int = 20,
    ) -> None:
        self._script: deque[str | Exception] = deque(script)
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
        self.requests: list[ChatRequest] = []
        self.in_flight = 0
        self.max_in_flight = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.requests.append(request)
        number = len(self.requests)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            for _ in range(3):
                await asyncio.sleep(0)
            item = (
                self._script.popleft()
                if self._script
                else json.dumps({"message": f"Line {number}"})
            )
            if isinstance(item, Exception):
                raise item
            return ChatResult(item, self._prompt_tokens, self._completion_tokens)
        finally:
            self.in_flight -= 1
```

- [ ] **Step 2: Write the failing test** — `tests/test_model_client.py`:

```python
"""The OpenAI-compatible model client, against a mock HTTP transport (no real calls)."""

import json
from typing import Any

import httpx2
import pytest
from fakes import FakeModelClient
from openai import AsyncOpenAI

from causeurs.model_client import (
    ChatMessage,
    ChatRequest,
    ModelCallError,
    OpenAIModelClient,
)

REQUEST = ChatRequest(
    model="test-model",
    messages=(ChatMessage("system", "Be brief. JSON."), ChatMessage("user", "Hello")),
    temperature=0.8,
    max_tokens=600,
)


def completion(content: str | None = '{"message": "Hi"}', usage: bool = True) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
    }
    if usage:
        body["usage"] = {"prompt_tokens": 50, "completion_tokens": 7, "total_tokens": 57}
    return body


class Gateway:
    """A mock endpoint: answers each request with the next scripted response."""

    def __init__(self, *responses: httpx2.Response | Exception) -> None:
        self.responses = list(responses)
        self.bodies: list[dict[str, Any]] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.bodies.append(json.loads(request.content))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def client(self) -> OpenAIModelClient:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle))
        openai_client = AsyncOpenAI(
            base_url="http://gateway/v1", api_key="k", max_retries=0, http_client=http
        )
        return OpenAIModelClient("http://gateway/v1", "k", client=openai_client)


def ok(content: str | None = '{"message": "Hi"}', usage: bool = True) -> httpx2.Response:
    return httpx2.Response(200, json=completion(content, usage))


def status(code: int) -> httpx2.Response:
    return httpx2.Response(code, json={"error": {"message": "nope"}})


async def test_returns_text_and_usage() -> None:
    gateway = Gateway(ok())

    result = await gateway.client().chat(REQUEST)

    assert result.text == '{"message": "Hi"}'
    assert (result.prompt_tokens, result.completion_tokens) == (50, 7)


async def test_sends_the_request_in_json_mode() -> None:
    gateway = Gateway(ok())

    await gateway.client().chat(REQUEST)

    body = gateway.bodies[0]
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": "Be brief. JSON."},
        {"role": "user", "content": "Hello"},
    ]
    assert body["temperature"] == 0.8
    assert body["max_tokens"] == 600
    assert body["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in body


async def test_sends_reasoning_effort_only_when_set() -> None:
    gateway = Gateway(ok())
    request = ChatRequest(
        model="m", messages=REQUEST.messages, temperature=0.8, max_tokens=600,
        reasoning_effort="low",
    )  # fmt: skip

    await gateway.client().chat(request)

    assert gateway.bodies[0]["reasoning_effort"] == "low"


async def test_retries_once_after_a_server_error() -> None:
    gateway = Gateway(status(503), ok())

    result = await gateway.client().chat(REQUEST)

    assert result.text == '{"message": "Hi"}'
    assert len(gateway.bodies) == 2


async def test_retries_once_after_a_timeout() -> None:
    gateway = Gateway(httpx2.ReadTimeout("slow"), ok())

    await gateway.client().chat(REQUEST)

    assert len(gateway.bodies) == 2


async def test_gives_up_after_the_second_server_error() -> None:
    gateway = Gateway(status(500), status(502))

    with pytest.raises(ModelCallError, match="HTTP 502"):
        await gateway.client().chat(REQUEST)
    assert len(gateway.bodies) == 2


@pytest.mark.parametrize("code", [400, 401, 429])
async def test_never_retries_client_budget_or_rate_limit_errors(code: int) -> None:
    gateway = Gateway(status(code))

    with pytest.raises(ModelCallError, match=f"HTTP {code}"):
        await gateway.client().chat(REQUEST)
    assert len(gateway.bodies) == 1


async def test_a_connection_failure_is_not_retried() -> None:
    gateway = Gateway(httpx2.ConnectError("refused"))

    with pytest.raises(ModelCallError, match="connection failed"):
        await gateway.client().chat(REQUEST)
    assert len(gateway.bodies) == 1


async def test_an_empty_response_is_a_failed_call() -> None:
    gateway = Gateway(ok(content=None))

    with pytest.raises(ModelCallError, match="empty response"):
        await gateway.client().chat(REQUEST)


async def test_missing_usage_is_estimated_from_text_length() -> None:
    gateway = Gateway(ok(content="x" * 40, usage=False))

    result = await gateway.client().chat(REQUEST)

    prompt_chars = len("Be brief. JSON.") + len("Hello")
    assert result.prompt_tokens == -(-prompt_chars // 4)
    assert result.completion_tokens == 10


async def test_fake_client_plays_its_script_then_default_lines() -> None:
    fake = FakeModelClient(['{"message": "Scripted"}', ModelCallError("timed out")])

    first = await fake.chat(REQUEST)
    with pytest.raises(ModelCallError):
        await fake.chat(REQUEST)
    third = await fake.chat(REQUEST)

    assert first.text == '{"message": "Scripted"}'
    assert third.text == '{"message": "Line 3"}'
    assert (third.prompt_tokens, third.completion_tokens) == (100, 20)
    assert len(fake.requests) == 3
```

- [ ] **Step 3: Run it to see it fail**

Run: `uv run pytest tests/test_model_client.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.model_client'`.

- [ ] **Step 4: Write `src/causeurs/model_client.py`**

Module docstring: `"""The model client: one interface for every model call, and an OpenAI-compatible client."""`

A module constant `_SERVER_ERROR = 500` follows the logger. (Reviewer's ruling, 2026-12-05: the plan left this constant out; ruff's PLR2004 forbids the bare `500`.)

The three dataclasses, the protocol and the error as in *Interfaces*. `ModelCallError` docstring: `"""A model call failed; str(error) says why, without any prompt text."""`.

`estimate_tokens(text)` returns `math.ceil(len(text) / 4)` (docstring: `"""Rough token count from text length, for responses that report no usage."""`).

The openai types need each message built as a literal dict; use this helper as is:

```python
def _to_param(message: ChatMessage) -> ChatCompletionMessageParam:
    if message.role == "system":
        return {"role": "system", "content": message.content}
    if message.role == "user":
        return {"role": "user", "content": message.content}
    return {"role": "assistant", "content": message.content}
```

`OpenAIModelClient` (docstring `"""Calls an OpenAI-compatible endpoint. Our retry rule: one retry on a timeout or a 5xx."""`):
- `__init__`: keeps `client`, or creates `AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)`. The library's own retries stay off.
- `async chat(request)`: calls `self._call(request)`. On a `ModelCallError` with `retryable` true, logs at INFO `"Retrying model call after: %s"` with the error, and calls `self._call(request)` once more (its error, if any, propagates). A non-retryable error propagates at once.
- `async _call(request)` makes exactly this call:

```python
response = await self._client.chat.completions.create(
    model=request.model,
    messages=[_to_param(message) for message in request.messages],
    temperature=request.temperature,
    max_tokens=request.max_tokens,
    response_format={"type": "json_object"},
    extra_body=(
        {"reasoning_effort": request.reasoning_effort} if request.reasoning_effort else None
    ),
)
```

  and maps errors, in this order of `except` clauses (the timeout error is a subclass of the connection error):

  | Caught | Raised |
  |---|---|
  | `openai.APITimeoutError` | `ModelCallError("timed out", retryable=True)` |
  | `openai.APIStatusError` | `retryable = error.status_code >= _SERVER_ERROR`, then `ModelCallError(f"HTTP {error.status_code}", retryable=retryable)` |
  | `openai.APIConnectionError` | `ModelCallError("connection failed")` |

  Then: the text is `response.choices[0].message.content` (or `None` when there are no choices); a missing or empty text raises `ModelCallError("empty response")`. If `response.usage` is `None`, log at WARNING `"Model response had no usage; tokens estimated"` and return `ChatResult(text, estimate_tokens(<all message contents joined with "">), estimate_tokens(text))`. Otherwise return `ChatResult(text, usage.prompt_tokens, usage.completion_tokens)`.

- [ ] **Step 5: Run the test to see it pass**

Run: `uv run pytest tests/test_model_client.py -v`
Expected: 13 passed.

- [ ] **Step 6: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/model_client.py tests/fakes.py tests/test_model_client.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the model client with our retry rule, and a fake for tests"
```

---

### Task 6: The structured reply

**Files:**
- Create: `src/causeurs/reply.py`
- Test: `tests/test_reply.py`

**Interfaces:**
- Consumes: `ChatMessage`, `ChatRequest`, `ModelCallError`, `ModelClient` (Task 5); `FakeModelClient` in tests.
- Produces: `REPAIR_TEXT: str`; `ReplyError(Exception)`; `ReactionItem(message: int, emoji: str)` and `Reply` (Pydantic models); `extract_json(text: str) -> str`; `parse_reply(text: str) -> Reply`; `ReplyOutcome` (frozen dataclass: `reply: Reply | None`, `prompt_tokens: int`, `completion_tokens: int`, `failure: Literal["call", "invalid"] | None = None`, `detail: str | None = None`); `async get_reply(client: ModelClient, request: ChatRequest) -> ReplyOutcome`.

- [ ] **Step 1: Write the failing test** — `tests/test_reply.py`:

```python
"""The structured reply: schema, validation and the repair attempt."""

import pytest
from fakes import FakeModelClient

from causeurs.model_client import ChatMessage, ChatRequest, ModelCallError
from causeurs.reply import REPAIR_TEXT, ReplyError, get_reply, parse_reply

REQUEST = ChatRequest(
    model="m", messages=(ChatMessage("system", "s"), ChatMessage("user", "u")),
    temperature=0.8, max_tokens=600,
)  # fmt: skip


def test_parses_every_field() -> None:
    reply = parse_reply(
        '{"message": "I disagree.", "quote": 3, "mentions": ["Tom Berg"],'
        ' "reactions": [{"message": 2, "emoji": "👍"}], "hand": "down"}'
    )

    assert reply.message == "I disagree."
    assert reply.quote == 3
    assert reply.mentions == ["Tom Berg"]
    assert [(r.message, r.emoji) for r in reply.reactions] == [(2, "👍")]
    assert reply.hand == "down"


def test_every_field_is_optional() -> None:
    reply = parse_reply("{}")

    assert reply.message is None
    assert reply.quote is None
    assert reply.mentions == []
    assert reply.reactions == []
    assert reply.hand is None


def test_a_blank_message_is_silence_and_text_is_trimmed() -> None:
    assert parse_reply('{"message": "   "}').message is None
    assert parse_reply('{"message": "  Yes.  "}').message == "Yes."


def test_forgiving_about_null_lists_hand_case_and_extra_fields() -> None:
    reply = parse_reply('{"mentions": null, "reactions": null, "hand": " Up ", "mood": "x"}')

    assert reply.mentions == []
    assert reply.reactions == []
    assert reply.hand == "up"


def test_strips_a_code_fence() -> None:
    assert parse_reply('```json\n{"message": "Hi"}\n```').message == "Hi"


def test_ignores_prose_around_the_object() -> None:
    assert parse_reply('Here is my reply: {"message": "Hi"} Thanks.').message == "Hi"


def test_not_json_is_a_reply_error() -> None:
    with pytest.raises(ReplyError, match="Invalid JSON"):
        parse_reply("I would rather not.")


def test_a_wrong_field_is_a_reply_error_naming_the_field() -> None:
    with pytest.raises(ReplyError, match="hand: Input should be 'up' or 'down'"):
        parse_reply('{"hand": "sideways"}')


async def test_a_valid_reply_needs_one_call() -> None:
    client = FakeModelClient(['{"message": "Hi"}'])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is not None
    assert outcome.reply.message == "Hi"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (100, 20)
    assert outcome.failure is None
    assert outcome.detail is None
    assert len(client.requests) == 1


async def test_an_invalid_reply_gets_one_repair_attempt() -> None:
    client = FakeModelClient(["not json", '{"message": "Fixed"}'])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is not None
    assert outcome.reply.message == "Fixed"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (200, 40)
    repair = client.requests[1]
    assert repair.messages[:2] == REQUEST.messages
    assert repair.messages[2] == ChatMessage("assistant", "not json")
    assert repair.messages[3].role == "user"
    assert repair.messages[3].content.startswith(
        "Your reply was not a valid JSON object of the required shape (Invalid JSON"
    )
    assert repair.messages[3].content.endswith("Reply again with only the JSON object.")
    assert REPAIR_TEXT.endswith("Reply again with only the JSON object.")


async def test_a_second_invalid_reply_fails_the_turn() -> None:
    client = FakeModelClient(["not json", "still not json"])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is None
    assert outcome.failure == "invalid"
    assert outcome.detail is not None
    assert outcome.detail.startswith("Invalid JSON")
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (200, 40)
    assert len(client.requests) == 2


async def test_a_failed_call_fails_the_turn_without_tokens() -> None:
    client = FakeModelClient([ModelCallError("timed out")])

    outcome = await get_reply(client, REQUEST)

    assert outcome.reply is None
    assert outcome.failure == "call"
    assert outcome.detail == "timed out"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (0, 0)


async def test_a_failed_repair_call_keeps_the_first_calls_tokens() -> None:
    client = FakeModelClient(["not json", ModelCallError("HTTP 500")])

    outcome = await get_reply(client, REQUEST)

    assert outcome.failure == "call"
    assert (outcome.prompt_tokens, outcome.completion_tokens) == (100, 20)
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_reply.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.reply'`.

- [ ] **Step 3: Write `src/causeurs/reply.py`**

Module docstring: `"""The structured reply an agent returns: its schema, validation, and one repair attempt."""`

The repair text and the schema, exactly:

```python
REPAIR_TEXT = (
    "Your reply was not a valid JSON object of the required shape ({error}). "
    "Reply again with only the JSON object."
)


class ReplyError(Exception):
    """A reply that does not fit the schema; str(error) is a short reason."""


class ReactionItem(BaseModel):
    message: int
    emoji: str


class Reply(BaseModel):
    message: str | None = None
    quote: int | None = None
    mentions: list[str] = Field(default_factory=list)
    reactions: list[ReactionItem] = Field(default_factory=list)
    hand: Literal["up", "down"] | None = None

    @field_validator("mentions", "reactions", mode="before")
    @classmethod
    def _null_is_empty(cls, value: object) -> object:
        return [] if value is None else value

    @field_validator("hand", mode="before")
    @classmethod
    def _hand_ignores_case(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("message")
    @classmethod
    def _blank_is_silence(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()
```

- `extract_json(text)` (docstring `"""Strip a Markdown code fence and any prose around the outermost {...}."""`): strip whitespace; if the text starts with three backticks, drop its first line (everything up to and including the first newline; nothing left if there is none), then drop a trailing three backticks and strip again. Then, if there is a `{` and a later `}`, return the text from the first `{` to the last `}` inclusive; otherwise return the text as it is.
- `parse_reply(text)`: `Reply.model_validate_json(extract_json(text))`. On `pydantic.ValidationError`, take `error.errors()[0]`; `where` is its `loc` parts joined with `"."`; raise `ReplyError(f"{where}: {msg}")`, or `ReplyError(msg)` when `where` is empty.
- `ReplyOutcome` docstring: `"""What one turn produced. reply is None when the turn failed; detail then says why."""`
- `get_reply(client, request)` (docstring `"""Call the model; if the reply does not validate, ask once more with the reason."""`):
  1. Call `client.chat(request)`. If it parses, return `ReplyOutcome(reply, its prompt tokens, its completion tokens)`.
  2. If it raises `ReplyError`, call `client.chat` once more with the same model, temperature, max_tokens and reasoning_effort, and the messages `(*request.messages, ChatMessage("assistant", <first reply text>), ChatMessage("user", REPAIR_TEXT.format(error=<the ReplyError>)))`. Tokens are the sum of both calls. If it parses, return it; if not, return `ReplyOutcome(None, sums, failure="invalid", detail=str(<second ReplyError>))`.
  3. A `ModelCallError` at either call returns `ReplyOutcome(None, <tokens of the calls that completed>, failure="call", detail=str(error))`.

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_reply.py -v`
Expected: 13 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/reply.py tests/test_reply.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the structured reply with validation and one repair attempt"
```

---

### Task 7: The in-process hub

**Files:**
- Create: `src/causeurs/hub.py`
- Test: `tests/test_hub.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `RoomUpdate(salon_id: int, seq: int, kind: str, payload: dict[str, Any])`, `Toast(level: Literal["success", "warning", "error"], text: str)` (frozen dataclasses); `HubItem = RoomUpdate | Toast`; `Hub` with `subscribe() -> asyncio.Queue[HubItem]`, `unsubscribe(queue) -> None`, `publish(item: HubItem) -> None`.

- [ ] **Step 1: Write the failing test** — `tests/test_hub.py`:

```python
"""The in-process hub."""

from causeurs.hub import Hub, RoomUpdate, Toast


async def test_every_subscriber_gets_every_item_in_order() -> None:
    hub = Hub()
    first, second = hub.subscribe(), hub.subscribe()
    update = RoomUpdate(salon_id=1, seq=1, kind="message", payload={"text": "Hi"})
    toast = Toast(level="error", text="Sally Fisher skipped a turn: the model call failed.")

    hub.publish(update)
    hub.publish(toast)

    assert [first.get_nowait(), first.get_nowait()] == [update, toast]
    assert [second.get_nowait(), second.get_nowait()] == [update, toast]


async def test_an_unsubscribed_queue_gets_nothing_more() -> None:
    hub = Hub()
    queue = hub.subscribe()
    hub.unsubscribe(queue)

    hub.publish(Toast(level="success", text="Saved."))

    assert queue.empty()


def test_publishing_with_no_subscribers_is_fine() -> None:
    Hub().publish(Toast(level="warning", text="Nobody listens."))
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_hub.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.hub'`.

- [ ] **Step 3: Write `src/causeurs/hub.py`** — the whole file:

```python
"""The in-process hub: the engine publishes, each connected browser (later) subscribes.

Room updates (what agents see) and toasts (admin feedback) are different types and never mix.
"""

import asyncio
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class RoomUpdate:
    """A stored room event, as published."""

    salon_id: int
    seq: int
    kind: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class Toast:
    """Admin feedback for the user only; never room content."""

    level: Literal["success", "warning", "error"]
    text: str


HubItem = RoomUpdate | Toast


class Hub:
    def __init__(self) -> None:
        self._queues: list[asyncio.Queue[HubItem]] = []

    def subscribe(self) -> asyncio.Queue[HubItem]:
        queue: asyncio.Queue[HubItem] = asyncio.Queue()
        self._queues.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[HubItem]) -> None:
        self._queues.remove(queue)

    def publish(self, item: HubItem) -> None:
        for queue in self._queues:
            queue.put_nowait(item)
```

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_hub.py -v`
Expected: 3 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/hub.py tests/test_hub.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the in-process hub, with room updates and toasts as separate types"
```

---

### Task 8: The prompt builder

**Files:**
- Create: `src/causeurs/prompt.py`
- Test: `tests/test_prompt.py`

**Interfaces:**
- Consumes: `ChatMessage`, `ChatRequest` (Task 5); `Agent`, `Mode`, `Salon`, `SalonState` (Task 2).
- Produces: `TranscriptLine(seq: int, author: str, text: str, quote_seq: int | None, reactions: tuple[tuple[str, str], ...])` and `Transcript(lines: tuple[TranscriptLine, ...], earlier_omitted: bool)` (frozen dataclasses); `PREAMBLE`; `trait_text(value: int, texts: tuple[str, str, str]) -> str`; `position_lines(positions: str) -> list[str]`; `build_request(agent: Agent, salon: Salon, cast: Sequence[Agent], transcript: Transcript) -> ChatRequest`.

- [ ] **Step 1: Write the failing test** — `tests/test_prompt.py`:

```python
"""The prompt builder. The first test pins the order that keeps the provider's cache valid."""

from factories import make_agent, make_salon
from peewee import SqliteDatabase

from causeurs.models import Agent, Mode, SalonState
from causeurs.prompt import (
    PREAMBLE,
    Transcript,
    TranscriptLine,
    build_request,
    position_lines,
    trait_text,
)

EMPTY = Transcript(lines=(), earlier_omitted=False)


def full_agent() -> Agent:
    return make_agent(
        "Sally Fisher",
        role="semiotician",
        company="Institute of Signs",
        politeness=2,
        intensity=5,
        verbosity=9,
        curiosity=4,
        contrarianism=7,
        positions="- Meaning lives in use.\n\n  Words are not things.  ",
        knowledge="  Ogden and Richards, 1923.  ",
        max_tokens=600,
        temperature=0.5,
        reasoning_effort="low",
    )


def test_prompt_sections_keep_the_cache_order(db: SqliteDatabase) -> None:
    agent = full_agent()
    salon = make_salon(agent)

    request = build_request(agent, salon, [agent], EMPTY)

    system, conversation = request.messages
    assert system.role == "system"
    assert conversation.role == "user"
    headers = [
        "# The salon",
        "# How you reply",
        "# Who you are",
        "# Your temperament",
        "# Your positions",
        "# What you know",
        "# This salon",
    ]
    positions = [system.content.index(header) for header in headers]
    assert positions == sorted(positions)
    assert system.content.startswith(PREAMBLE)
    assert conversation.content.startswith("# The conversation so far")


def test_request_carries_the_agents_model_settings(db: SqliteDatabase) -> None:
    agent = full_agent()

    request = build_request(agent, make_salon(agent), [agent], EMPTY)

    assert request.model == "test-model"
    assert request.temperature == 0.5
    assert request.max_tokens == 600
    assert request.reasoning_effort == "low"


def test_unset_reasoning_effort_is_not_sent(db: SqliteDatabase) -> None:
    agent = make_agent()

    assert build_request(agent, make_salon(agent), [agent], EMPTY).reasoning_effort is None


def test_persona_temperament_positions_and_knowledge_texts(db: SqliteDatabase) -> None:
    agent = full_agent()

    system = build_request(agent, make_salon(agent), [agent], EMPTY).messages[0].content

    assert (
        "# Who you are\nName: Sally Fisher\nRole: semiotician\nCompany: Institute of Signs\n"
        "Keep your whole reply under 600 tokens; anything longer is cut off."
    ) in system
    assert (
        "# Your temperament\nEach trait is on a scale from 0 to 10.\n"
        "- Politeness 2/10: You are blunt. You interrupt, and you do not soften disagreement.\n"
        "- Intensity 5/10: You speak with conviction when a point matters to you.\n"
        "- Verbosity 9/10: You develop your thoughts at length.\n"
        "- Curiosity 4/10: You ask a question when something interests you.\n"
        "- Contrarianism 7/10: You like to argue the other side and test every claim."
    ) in system
    assert (
        "# Your positions\nStances you hold and defend:\n"
        "- Meaning lives in use.\n- Words are not things."
    ) in system
    assert "# What you know\nOgden and Richards, 1923." in system


def test_empty_role_company_positions_and_knowledge_are_left_out(db: SqliteDatabase) -> None:
    agent = make_agent(role="")

    system = build_request(agent, make_salon(agent), [agent], EMPTY).messages[0].content

    assert "Role:" not in system
    assert "Company:" not in system
    assert "# Your positions" not in system
    assert "# What you know" not in system


def test_trait_bands() -> None:
    texts = ("low", "middle", "high")

    assert [trait_text(v, texts) for v in range(11)] == ["low"] * 4 + ["middle"] * 3 + ["high"] * 4


def test_position_lines() -> None:
    assert position_lines("- One\n\n Two \n-  Three") == ["One", "Two", "Three"]


def test_salon_section_lists_the_others_topic_mode_and_chair(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", role="linguist")
    ida = make_agent("Ida Holm", role="")
    salon = make_salon(sally, tom, ida, mode=Mode.TOWN_HALL.value)

    system = build_request(sally, salon, [sally, tom, ida], EMPTY).messages[0].content

    assert system.endswith(
        "# This salon\nTopic: The triangle of meaning\n"
        "Mode: Town hall. One main speaker at a time; raised hands set the order.\n"
        "The Chair is in the room.\n"
        "In the room: Tom Berg (linguist), Ida Holm, and you."
    )


def test_salon_section_without_topic_alone_and_unattended(db: SqliteDatabase) -> None:
    agent = make_agent()
    salon = make_salon(
        agent, topic="", mode=Mode.CHAIR_LED.value, state=SalonState.RUNNING_UNATTENDED.value
    )

    system = build_request(agent, salon, [agent], EMPTY).messages[0].content

    assert system.endswith(
        "# This salon\n"
        "No topic has been set. Pick one together, or follow where the talk goes.\n"
        "Mode: Chair-led. Speak only when the Chair gives you the floor; "
        "raise your hand to ask for it.\n"
        "The Chair has left; the salon carries on without them.\n"
        "In the room: only you."
    )


def test_free_floor_text(db: SqliteDatabase) -> None:
    agent = make_agent()

    system = build_request(agent, make_salon(agent), [agent], EMPTY).messages[0].content

    assert "Mode: Free floor. Anyone may speak when provoked; several may speak at once." in system


def test_conversation_with_quotes_reactions_and_omitted_start(db: SqliteDatabase) -> None:
    agent = make_agent()
    transcript = Transcript(
        lines=(
            TranscriptLine(4, "Tom Berg", "Words point at thoughts.", None, (("👍", "Ida Holm"),)),
            TranscriptLine(5, "Ida Holm", "Not always.", 4, ()),
        ),
        earlier_omitted=True,
    )

    conversation = build_request(agent, make_salon(agent), [agent], transcript).messages[1]

    assert conversation.content == (
        "# The conversation so far\n"
        "(Earlier messages are not shown.)\n"
        "#4 Tom Berg: Words point at thoughts.\n"
        "    reactions: 👍 Ida Holm\n"
        "#5 Ida Holm (quoting #4): Not always.\n"
        "\n"
        "You have the floor, Sally Fisher. Reply with the JSON object."
    )


def test_conversation_before_anyone_spoke(db: SqliteDatabase) -> None:
    agent = make_agent()

    conversation = build_request(agent, make_salon(agent), [agent], EMPTY).messages[1]

    assert conversation.content == (
        "# The conversation so far\n"
        "No one has spoken yet.\n"
        "\n"
        "You have the floor, Sally Fisher. Reply with the JSON object."
    )


def test_the_preamble_asks_for_json() -> None:
    assert "JSON" in PREAMBLE
    assert PREAMBLE.startswith("# The salon\nYou are a guest in a salon")
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_prompt.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.prompt'`.

- [ ] **Step 3: Write `src/causeurs/prompt.py`**

Module docstring, exactly:

```python
"""Turns an agent and its salon into a model request, in the fixed order that keeps caching valid.

Order (least-changing first): the salon's ground rules and reply format → who the agent is,
its temperament and positions → its knowledge → (memory, phase 5) → this salon → the
conversation. A test pins it; do not change it without the reviewer.
"""
```

The texts, exactly:

```python
PREAMBLE = """\
# The salon
You are a guest in a salon: a conversation between several people about a subject, \
in the spirit of Montaigne. The aim is to shed as much light on the subject as possible, \
and perhaps to reach a new insight. It is not a debate to win or a task to finish. \
You are not an assistant. Speak as yourself, in character, with your own views.

The Chair is the human who hosts the salon. The Chair may be silent, only watching, or steering.

Messages in the room are numbered, like "#12 Sally Fisher: ...". \
Address someone directly with @ and their name.

# How you reply
Reply with one JSON object and nothing else, in this shape:
{
  "message": "what you say to the room, or null to stay silent",
  "quote": the number of a message you quote, or null,
  "mentions": ["names of the people you address with @"],
  "reactions": [{"message": the number of a message, "emoji": "one emoji"}],
  "hand": "up" to ask for the floor later, "down" to lower your hand, or null
}
Every field is optional. Write your message as plain text, without your name in front. \
A message may be emoji only."""

TRAIT_TEXTS: dict[str, tuple[str, str, str]] = {
    "Politeness": (
        "You are blunt. You interrupt, and you do not soften disagreement.",
        "You are civil, and direct when it matters.",
        "You are courteous. You let others finish and soften your disagreements.",
    ),
    "Intensity": (
        "You speak calmly and hold your views lightly.",
        "You speak with conviction when a point matters to you.",
        "You speak forcefully and press your points hard.",
    ),
    "Verbosity": (
        "You are brief: a sentence or two.",
        "You speak in short paragraphs.",
        "You develop your thoughts at length.",
    ),
    "Curiosity": (
        "You stay on the point at hand.",
        "You ask a question when something interests you.",
        "You ask questions, follow tangents and draw others out.",
    ),
    "Contrarianism": (
        "You look for common ground.",
        "You challenge claims you think are wrong.",
        "You like to argue the other side and test every claim.",
    ),
}

MODE_TEXTS = {
    Mode.FREE_FLOOR: "Free floor. Anyone may speak when provoked; several may speak at once.",
    Mode.TOWN_HALL: "Town hall. One main speaker at a time; raised hands set the order.",
    Mode.CHAIR_LED: (
        "Chair-led. Speak only when the Chair gives you the floor; raise your hand to ask for it."
    ),
}

CHAIR_PRESENT = "The Chair is in the room."
CHAIR_LEFT = "The Chair has left; the salon carries on without them."
NO_TOPIC = "No topic has been set. Pick one together, or follow where the talk goes."
EARLIER_OMITTED = "(Earlier messages are not shown.)"
NOBODY_YET = "No one has spoken yet."
```

The two dataclasses as in *Interfaces* (`reactions` holds `(emoji, name of who reacted)` pairs). Then these functions; the tests pin every character of their output:

- `trait_text(value, texts)` (docstring `"""0-3 low, 4-6 middle, 7-10 high."""`): module constants `_LOW_MAX = 3` and `_MIDDLE_MAX = 6`; returns `texts[0]` when `value <= _LOW_MAX`, `texts[1]` when `value <= _MIDDLE_MAX`, else `texts[2]`. (Reviewer's ruling, 2026-12-05: the plan left these constants out; ruff's PLR2004 forbids the bare literals.)
- `position_lines(positions)` (docstring `"""One position per non-blank line; a leading "- " is dropped."""`): each line stripped; blank lines skipped; a leading `"- "` removed, then stripped again.
- `persona_section(agent) -> str`: lines `# Who you are`, `Name: {name}`, `Role: {role}` (only if not empty), `Company: {company}` (only if not empty), `Keep your whole reply under {max_tokens} tokens; anything longer is cut off.`; joined with `\n`.
- `temperament_section(agent) -> str`: `# Your temperament`, `Each trait is on a scale from 0 to 10.`, then for Politeness, Intensity, Verbosity, Curiosity, Contrarianism in that order: `- {Trait} {value}/10: {trait_text(value, TRAIT_TEXTS[Trait])}`.
- `positions_section(agent) -> str | None`: `None` when `position_lines` is empty; else `# Your positions`, `Stances you hold and defend:`, then `- {position}` for each.
- `knowledge_section(agent) -> str | None`: `None` when the knowledge is blank; else `# What you know` + `\n` + the knowledge stripped.
- `salon_section(salon, others: Sequence[Agent]) -> str`: `# This salon`; `Topic: {topic}` or `NO_TOPIC` when the topic is empty; `Mode: {MODE_TEXTS[Mode(salon.mode)]}`; `CHAIR_LEFT` when the state is `running_unattended`, else `CHAIR_PRESENT`; then `In the room: {names}, and you.` where names are `Name (role)` (or just `Name` when the role is empty) joined with `", "`, or `In the room: only you.` when there are no others.
- `format_line(line: TranscriptLine) -> str`: `#{seq} {author}: {text}`, or `#{seq} {author} (quoting #{quote_seq}): {text}`; if there are reactions, a second line `    reactions: {emoji} {name}, {emoji} {name}` (four spaces).
- `conversation_message(agent, transcript) -> str`: `# The conversation so far`; `EARLIER_OMITTED` if `earlier_omitted`; each formatted line, or `NOBODY_YET` when there are none; all joined with `\n`; then a blank line and `You have the floor, {name}. Reply with the JSON object.`
- `build_request(agent, salon, cast, transcript)` (docstring `"""cast is everyone in the room (the agent itself is left out of the list it sees)."""`): `others` is `cast` without the agent (by id). The system message is these sections, in this order, skipping `None`, joined with a blank line (`"\n\n"`): `PREAMBLE`, persona, temperament, positions, knowledge, salon. Returns `ChatRequest(model=agent.model, messages=(ChatMessage("system", system), ChatMessage("user", conversation_message(...))), temperature=agent.temperature, max_tokens=agent.max_tokens, reasoning_effort=agent.reasoning_effort or None)`.

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_prompt.py -v`
Expected: 13 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/prompt.py tests/test_prompt.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the prompt builder, its order pinned by a test"
```

---

### Task 9: The Director (rules)

**Files:**
- Create: `src/causeurs/director.py`
- Test: `tests/test_director.py`

**Interfaces:**
- Consumes: `Mode` (Task 2).
- Produces: `DirectorSettings` (frozen dataclass, below); `Candidate(agent_id: int, intensity: int, waited: int, hand_raised_at: datetime | None, mentioned: bool, just_spoke: bool)` and `RoomView(mode: Mode, candidates: tuple[Candidate, ...], floor_agent_id: int | None)` (frozen dataclasses); `Director` (Protocol: `pick(self, view: RoomView) -> list[int]`); `RulesDirector(rng: random.Random, settings: DirectorSettings | None = None)` with attribute `settings` (the defaults when `None`), `score(candidate: Candidate) -> float` and `pick(view: RoomView) -> list[int]`.

- [ ] **Step 1: Write the failing test** — `tests/test_director.py`:

```python
"""The rules Director. jitter=0 makes picks exact; the simulations cover the random part."""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from causeurs.director import Candidate, DirectorSettings, RoomView, RulesDirector
from causeurs.models import Mode

T0 = datetime(2026, 12, 5, tzinfo=UTC)


def candidate(agent_id: int, **fields: Any) -> Candidate:
    """A candidate with intensity 5, waited 1, no hand, not mentioned, not just spoken."""
    plain = Candidate(agent_id, intensity=5, waited=1, hand_raised_at=None,
                      mentioned=False, just_spoke=False)  # fmt: skip
    return replace(plain, **fields)


EXACT = DirectorSettings(jitter=0)


def pick(mode: Mode, *candidates: Candidate, floor: int | None = None) -> list[int]:
    director = RulesDirector(random.Random(0), EXACT)
    return director.pick(RoomView(mode=mode, candidates=candidates, floor_agent_id=floor))


def test_default_settings() -> None:
    assert DirectorSettings() == DirectorSettings(
        wait_weight=1.0, intensity_weight=2.0, hand_bonus=1.5, mention_bonus=20.0,
        just_spoke_penalty=10.0, jitter=1.0, burst_margin=0.25, burst_max=3,
    )  # fmt: skip
    assert RulesDirector(random.Random(0)).settings == DirectorSettings()


def test_score_follows_the_formula() -> None:
    director = RulesDirector(random.Random(0), EXACT)
    c = candidate(1, intensity=7, waited=3, hand_raised_at=T0, mentioned=True, just_spoke=True)

    assert director.score(c) == 3 * 1.0 + 2.0 * 0.7 + 1.5 + 20.0 - 10.0


def test_jitter_adds_at_most_one_point() -> None:
    director = RulesDirector(random.Random(5))
    plain = 1.0 + 2.0 * 0.5

    scores = [director.score(candidate(1)) for _ in range(200)]

    assert all(plain <= s <= plain + 1.0 for s in scores)
    assert len(set(scores)) > 1


def test_nobody_to_pick() -> None:
    assert pick(Mode.FREE_FLOOR) == []
    assert pick(Mode.TOWN_HALL) == []


def test_free_floor_favours_who_has_waited_longest() -> None:
    assert pick(Mode.FREE_FLOOR, candidate(1, waited=1), candidate(2, waited=4)) == [2]


def test_free_floor_penalises_who_just_spoke() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=5, intensity=10, just_spoke=True),
        candidate(2, waited=1, intensity=0),
    )

    assert chosen == [2]


def test_free_floor_sends_the_mentioned_agent_to_the_front() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=9),
        candidate(2, waited=0, mentioned=True, just_spoke=True),
    )

    assert chosen == [2]


def test_free_floor_counts_a_raised_hand_as_a_hint() -> None:
    chosen = pick(
        Mode.FREE_FLOOR, candidate(1, waited=2), candidate(2, waited=1, hand_raised_at=T0)
    )

    assert chosen == [2]


def test_free_floor_bursts_when_scores_are_within_the_margin() -> None:
    chosen = pick(
        Mode.FREE_FLOOR,
        candidate(1, waited=3, intensity=5),
        candidate(2, waited=3, intensity=4),
        candidate(3, waited=1),
    )

    assert chosen == [1, 2]


def test_free_floor_bursts_are_capped_at_three() -> None:
    chosen = pick(Mode.FREE_FLOOR, *(candidate(i, waited=2) for i in range(1, 6)))

    assert chosen == [1, 2, 3]


def test_score_uses_the_settings_given() -> None:
    settings = DirectorSettings(
        wait_weight=2.0, intensity_weight=1.0, hand_bonus=3.0, mention_bonus=5.0,
        just_spoke_penalty=4.0, jitter=0,
    )  # fmt: skip
    director = RulesDirector(random.Random(0), settings)
    c = candidate(1, intensity=10, waited=3, hand_raised_at=T0, mentioned=True, just_spoke=True)

    assert director.score(c) == 2.0 * 3 + 1.0 * 1.0 + 3.0 + 5.0 - 4.0


def test_burst_size_and_margin_come_from_the_settings() -> None:
    candidates = (candidate(i, waited=2) for i in range(1, 6))
    director = RulesDirector(random.Random(0), DirectorSettings(jitter=0, burst_max=2))
    view = RoomView(mode=Mode.FREE_FLOOR, candidates=tuple(candidates), floor_agent_id=None)

    assert director.pick(view) == [1, 2]
    no_bursts = RulesDirector(random.Random(0), DirectorSettings(jitter=0, burst_margin=-1))
    assert no_bursts.pick(view) == [1]


def test_the_floor_goes_to_whom_the_chair_called_on_in_every_mode() -> None:
    for mode in Mode:
        chosen = pick(mode, candidate(1, waited=9, mentioned=True), candidate(2), floor=2)
        assert chosen == [2]


def test_a_floor_given_to_a_non_candidate_is_ignored() -> None:
    assert pick(Mode.FREE_FLOOR, candidate(1), floor=7) == [1]
    assert pick(Mode.CHAIR_LED, candidate(1), floor=7) == []


def test_chair_led_waits_for_the_chair() -> None:
    chosen = pick(Mode.CHAIR_LED, candidate(1, waited=9, mentioned=True, hand_raised_at=T0))

    assert chosen == []


def test_town_hall_takes_hands_in_the_order_raised() -> None:
    chosen = pick(
        Mode.TOWN_HALL,
        candidate(1, waited=9),
        candidate(2, hand_raised_at=T0 + timedelta(seconds=5)),
        candidate(3, hand_raised_at=T0),
    )

    assert chosen == [3]


def test_town_hall_lets_a_mention_jump_the_hand_queue() -> None:
    chosen = pick(
        Mode.TOWN_HALL,
        candidate(1, hand_raised_at=T0),
        candidate(2, mentioned=True, just_spoke=True),
    )

    assert chosen == [2]


def test_town_hall_without_hands_or_mentions_takes_the_top_score_alone() -> None:
    chosen = pick(Mode.TOWN_HALL, candidate(1, waited=2), candidate(2, waited=2))

    assert chosen == [1]
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_director.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.director'`.

- [ ] **Step 3: Write `src/causeurs/director.py`**

Module docstring: `"""The Director hands out the floor. Phase 1 has the rules only; the decision model comes later."""`

Every number that shapes the Director lives in this dataclass, exactly as given: phase 2 stores it in global settings, and Task 14's simulate command makes each field an option. The defaults were checked by simulation; do not tune them to make a test pass — stop and log instead.

```python
@dataclass(frozen=True)
class DirectorSettings:
    """The numbers that shape the group's dynamics. Phase 2 stores them in global settings.

    The defaults were checked by simulation (./causeurs.sh simulate). They depend on each
    other: the penalty for having just spoken must stay larger than what intensity, a raised
    hand and jitter can add together, or one agent can hold the floor.
    """

    wait_weight: float = 1.0
    intensity_weight: float = 2.0
    hand_bonus: float = 1.5
    mention_bonus: float = 20.0
    just_spoke_penalty: float = 10.0
    jitter: float = 1.0
    burst_margin: float = 0.25
    burst_max: int = 3
```

`Candidate` (docstring `"""An agent who could take the floor: invited, not snoozed, not spent."""`), `RoomView` and `Director` as in *Interfaces*. `RulesDirector` (docstring `"""Picks speakers from waiting time, intensity, hands, @-mentions and the mode."""`):

`__init__` keeps the rng and sets `self.settings = settings or DirectorSettings()`. No module-level constants: every number comes from `self.settings`.

`score(candidate)` = `wait_weight * waited + intensity_weight * intensity / 10`, plus `hand_bonus` if a hand is raised, plus `mention_bonus` if mentioned, minus `just_spoke_penalty` if it just spoke, plus `self._rng.uniform(0, jitter)` (all from `self.settings`). Each call draws exactly one random number.

`pick(view)`, in this order (the order of random draws matters for reproducible simulations):
1. Sort the candidates by `agent_id` and score **every** candidate once, in that order, before deciding anything.
2. If `floor_agent_id` is one of the candidates, return `[floor_agent_id]` (every mode).
3. In Chair-led, or with no candidates, return `[]`.
4. Rank the candidates by score, highest first; ties go to the lower `agent_id`.
5. Town hall: if any candidate is mentioned, return the highest-ranked mentioned one. Else, if any hand is raised, return the candidate with the earliest `hand_raised_at` (ties: lower `agent_id`). Else return the top-ranked one. Always one.
6. Free floor: start with the top-ranked; then walk down the ranking, adding each next candidate while fewer than `burst_max` are chosen and its score is at least `top score - burst_margin`; stop at the first that fails. Return the chosen ids in rank order.

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_director.py -v`
Expected: 18 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/director.py tests/test_director.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the rules Director, its numbers gathered in DirectorSettings"
```

---

### Task 10: The room

**Files:**
- Create: `src/causeurs/room.py`
- Test: `tests/test_room.py`

**Interfaces:**
- Consumes: `Clock` (Task 4); `Hub`, `RoomUpdate` (Task 7); `Candidate`, `RoomView` (Task 9); `Transcript`, `TranscriptLine` (Task 8); the models (Task 2).
- Produces: `salon_label(salon: Salon) -> str`; `Room(salon_id: int, hub: Hub, clock: Clock)` with attributes `salon_id`, `hub`, `clock` and:
  - reads: property `salon -> Salon`; `invitation(agent: Agent) -> Invitation`; `invitations() -> list[Invitation]`; `cast() -> list[Agent]`; `find_message(seq: int) -> Message | None`; `agent_tokens(agent: Agent) -> int`; `room_tokens() -> int`; `transcript(limit: int) -> Transcript`; `view() -> RoomView`.
  - writes: `start_beat() -> int`; `post_message(author: Agent, text: str, quote_seq: int | None, mentions: Sequence[Agent], beat: int) -> Message`; `add_reaction(message: Message, author: Agent, emoji: str) -> bool`; `set_hand(agent: Agent, raised: bool) -> None`; `set_agent_state(agent: Agent, state: AgentState) -> None`; `record_usage(agent: Agent, kind: UsageKind, prompt_tokens: int, completion_tokens: int) -> None`; `set_salon_state(state: SalonState) -> None`; `set_floor(agent: Agent | None) -> None`; `mark_picked(agent: Agent, beat: int) -> None`.

- [ ] **Step 1: Write the failing test** — `tests/test_room.py`:

```python
"""The room: writes are stored before they are published; reads feed the Director and prompt."""

import json

from factories import make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.hub import Hub, HubItem, RoomUpdate
from causeurs.models import (
    AgentState,
    Invitation,
    Message,
    Mode,
    RoomEvent,
    Salon,
    SalonState,
    UsageKind,
)
from causeurs.room import Room, salon_label


class CheckingHub(Hub):
    """Records what is published, and asserts that each room event is already stored."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[RoomUpdate] = []

    def publish(self, item: HubItem) -> None:
        assert isinstance(item, RoomUpdate)
        stored = RoomEvent.get(RoomEvent.salon == item.salon_id, RoomEvent.seq == item.seq)
        assert stored.kind == item.kind
        assert json.loads(stored.payload) == item.payload
        self.published.append(item)
        super().publish(item)


def room_for(salon: Salon) -> tuple[Room, list[RoomUpdate]]:
    hub = CheckingHub()
    return Room(salon.id, hub, FakeClock()), hub.published


def test_post_message_stores_then_publishes(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    room, published = room_for(salon)

    first = room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)
    second = room.post_message(tom, "@Sally Fisher yes.", quote_seq=1, mentions=[sally], beat=1)

    assert (first.seq, second.seq) == (1, 2)
    assert second.quote_seq == 1
    assert [(u.seq, u.kind) for u in published] == [(1, "message"), (2, "message")]
    assert published[1].payload == {
        "seq": 2,
        "author_id": tom.id,
        "author_name": "Tom Berg",
        "text": "@Sally Fisher yes.",
        "quote_seq": 1,
        "mention_ids": [sally.id],
        "beat": 1,
    }


def test_sequences_are_per_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    room_a, _ = room_for(make_salon(sally))
    room_b, _ = room_for(make_salon(sally))

    room_a.post_message(sally, "A", quote_seq=None, mentions=[], beat=1)

    assert room_b.post_message(sally, "B", quote_seq=None, mentions=[], beat=1).seq == 1
    assert RoomEvent.select().where(RoomEvent.salon == room_b.salon_id).count() == 1


def test_a_reaction_is_stored_once(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room, published = room_for(make_salon(sally, tom))
    message = room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)

    assert room.add_reaction(message, tom, "👍") is True
    assert room.add_reaction(message, tom, "👍") is False

    assert [u.kind for u in published] == ["message", "reaction"]
    assert published[1].payload == {
        "message_seq": 1, "author_id": tom.id, "author_name": "Tom Berg", "emoji": "👍",
    }  # fmt: skip


def test_hands_go_up_and_down_once(db: SqliteDatabase) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))

    room.set_hand(sally, raised=True)
    room.set_hand(sally, raised=True)
    raised_at = room.invitation(sally).hand_raised_at
    room.set_hand(sally, raised=False)

    assert raised_at == room.clock.now()
    assert room.invitation(sally).hand_raised_at is None
    assert [u.payload for u in published] == [
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "raised": True},
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "raised": False},
    ]


def test_agent_state_changes_are_published_once(db: SqliteDatabase) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))

    room.set_agent_state(sally, AgentState.COMPOSING)
    room.set_agent_state(sally, AgentState.COMPOSING)

    assert room.invitation(sally).state == AgentState.COMPOSING
    assert [u.payload for u in published] == [{"agent_id": sally.id, "state": "composing"}]


def test_usage_adds_up_per_agent_and_per_room(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room, published = room_for(make_salon(sally, tom))

    room.record_usage(sally, UsageKind.SPEAKING, 100, 20)
    room.record_usage(tom, UsageKind.SPEAKING, 50, 5)
    room.record_usage(sally, UsageKind.SPEAKING, 10, 2)

    assert room.agent_tokens(sally) == 132
    assert room.agent_tokens(tom) == 55
    assert room.room_tokens() == 187
    assert published[-1].payload == {
        "agent_id": sally.id, "kind": "speaking", "agent_tokens": 132, "room_tokens": 187,
    }  # fmt: skip


def test_tokens_are_counted_per_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    room_a, _ = room_for(make_salon(sally))
    room_b, _ = room_for(make_salon(sally))

    room_a.record_usage(sally, UsageKind.SPEAKING, 100, 20)

    assert room_b.agent_tokens(sally) == 0
    assert room_b.room_tokens() == 0


def test_salon_state_floor_and_beat(db: SqliteDatabase) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))

    room.set_salon_state(SalonState.PAUSED)
    room.set_floor(sally)
    beat = room.start_beat()

    assert room.salon.state == SalonState.PAUSED
    assert room.salon.floor_agent == sally
    assert beat == 1
    assert room.salon.beat == 1
    assert [(u.kind, u.payload) for u in published] == [
        ("salon_state", {"state": "paused"}),
        ("floor", {"agent_id": sally.id}),
    ]


def test_mark_picked_notes_the_beat_lowers_the_hand_and_uses_up_the_floor(
    db: SqliteDatabase,
) -> None:
    sally = make_agent()
    room, published = room_for(make_salon(sally))
    room.set_hand(sally, raised=True)
    room.set_floor(sally)

    room.mark_picked(sally, beat=4)

    invitation = room.invitation(sally)
    assert invitation.last_picked_beat == 4
    assert invitation.hand_raised_at is None
    assert room.salon.floor_agent is None
    assert [u.kind for u in published][-2:] == ["hand", "floor"]


def test_cast_leaves_out_snoozed_agents(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    Invitation.update(snoozed=True).where(Invitation.agent == tom).execute()

    assert Room(salon.id, Hub(), FakeClock()).cast() == [sally, ida]


def test_transcript_keeps_the_last_messages_with_reactions(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room = Room(make_salon(sally, tom).id, Hub(), FakeClock())
    for n in range(1, 5):
        room.post_message(sally if n % 2 else tom, f"Line {n}", quote_seq=None, mentions=[], beat=n)
    third = room.find_message(3)
    assert third is not None
    room.add_reaction(third, tom, "🤔")

    transcript = room.transcript(limit=2)

    assert transcript.earlier_omitted is True
    assert [(line.seq, line.author, line.text) for line in transcript.lines] == [
        (3, "Sally Fisher", "Line 3"),
        (4, "Tom Berg", "Line 4"),
    ]
    assert transcript.lines[0].reactions == (("🤔", "Tom Berg"),)
    assert room.transcript(limit=4).earlier_omitted is False


def test_find_message_by_seq(db: SqliteDatabase) -> None:
    sally = make_agent()
    room = Room(make_salon(sally).id, Hub(), FakeClock())
    room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)

    found = room.find_message(1)

    assert found is not None
    assert found.text == "Hello."
    assert room.find_message(2) is None


def test_view_before_anyone_spoke(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher", intensity=8), make_agent("Tom Berg")
    room = Room(make_salon(sally, tom, mode=Mode.TOWN_HALL.value).id, Hub(), FakeClock())

    view = room.view()

    assert view.mode == Mode.TOWN_HALL
    assert view.floor_agent_id is None
    assert [(c.agent_id, c.intensity, c.waited) for c in view.candidates] == [
        (sally.id, 8, 1),
        (tom.id, 5, 1),
    ]
    assert not any(c.mentioned or c.just_spoke or c.hand_raised_at for c in view.candidates)


def test_view_counts_waiting_mentions_and_who_just_spoke(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    room = Room(make_salon(sally, tom, ida).id, Hub(), FakeClock())
    beat = room.start_beat()
    room.mark_picked(sally, beat)
    room.post_message(sally, "One", quote_seq=None, mentions=[tom], beat=beat)
    room.post_message(sally, "Two", quote_seq=None, mentions=[], beat=beat)
    room.set_hand(ida, raised=True)

    by_id = {c.agent_id: c for c in room.view().candidates}

    assert (by_id[sally.id].waited, by_id[sally.id].just_spoke) == (0, True)
    assert (by_id[tom.id].waited, by_id[tom.id].mentioned) == (3, True)
    assert by_id[ida.id].waited == 3
    assert by_id[ida.id].mentioned is False
    assert by_id[ida.id].hand_raised_at == room.clock.now()


def test_a_mention_is_answered_once_the_agent_speaks(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    room = Room(make_salon(sally, tom).id, Hub(), FakeClock())
    room.post_message(sally, "@Tom Berg?", quote_seq=None, mentions=[tom], beat=1)
    room.post_message(tom, "Yes.", quote_seq=None, mentions=[], beat=2)

    by_id = {c.agent_id: c for c in room.view().candidates}

    assert by_id[tom.id].mentioned is False
    assert by_id[tom.id].waited == 0
    assert by_id[sally.id].waited == 1


def test_view_leaves_out_snoozed_and_spent_agents_and_shows_the_floor(
    db: SqliteDatabase,
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida, floor_agent=ida)
    Invitation.update(snoozed=True).where(Invitation.agent == tom).execute()
    Invitation.update(state=AgentState.SPENT.value).where(Invitation.agent == sally).execute()

    view = Room(salon.id, Hub(), FakeClock()).view()

    assert [c.agent_id for c in view.candidates] == [ida.id]
    assert view.floor_agent_id == ida.id


def test_just_spoke_lasts_one_beat(db: SqliteDatabase) -> None:
    sally = make_agent()
    room = Room(make_salon(sally).id, Hub(), FakeClock())
    room.mark_picked(sally, room.start_beat())
    room.start_beat()

    assert room.view().candidates[0].just_spoke is False


def test_salon_label_is_the_topic_or_the_id(db: SqliteDatabase) -> None:
    agent = make_agent()

    assert salon_label(make_salon(agent)) == "The triangle of meaning"
    untitled = make_salon(agent, topic="")
    assert salon_label(untitled) == f"Salon {untitled.id}"


async def test_timestamps_come_from_the_clock(db: SqliteDatabase) -> None:
    sally = make_agent()
    clock = FakeClock()
    room = Room(make_salon(sally).id, Hub(), clock)
    await clock.sleep(3600)

    message = room.post_message(sally, "Hello.", quote_seq=None, mentions=[], beat=1)

    assert Message.get_by_id(message.id).created_at == clock.now()
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_room.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.room'`.

- [ ] **Step 3: Write `src/causeurs/room.py`**

Module docstring: `"""One salon's room: reads for the Director and the prompt, and writes that are stored in the database first and published to the hub second."""` (wrap it to fit 100 columns).

`salon_label(salon)`: the topic, or `f"Salon {salon.id}"` when the topic is empty.

**Reads.** Peewee builds SQL slowly (about 1 ms a query), so each read uses few queries; the simulations depend on it.
- `salon`: `Salon.get_by_id(self.salon_id)`, a fresh read each time (docstring `"""The salon as stored now (a fresh read each time)."""`).
- `invitation(agent)`: the invitation for this salon and agent.
- `invitations()`: every invitation of the salon, snoozed or not, ordered by agent id, in one query that also loads the agent: `Invitation.select(Invitation, Agent).join(Agent).where(...).order_by(Agent.id)`.
- `cast()`: the agents of `invitations()` that are not snoozed.
- `find_message(seq)`: `Message.get_or_none(...)` in this salon.
- `agent_tokens(agent)` / `room_tokens()`: the `SUM` of `prompt_tokens + completion_tokens` over `TokenUsage` for this salon (and agent); `0` when there is none.
- `transcript(limit)` (docstring `"""The last `limit` messages, oldest first, with their reactions (three queries)."""`): select the newest `limit + 1` messages of the salon with their authors joined (`Message.select(Message, Agent).join(Agent)`, `seq` descending); `earlier_omitted` is whether more than `limit` came back; keep `limit` and reverse them. Fetch all their reactions in **one** query, ordered by reaction id, selecting `Reaction.message`, `Reaction.emoji`, `Agent.name` joined on the reaction's author, as `.tuples()` wrapped in `cast(Iterable[tuple[int, str, str]], ...)`.
- `view()` (docstring `"""What the Director sees: the candidates (not snoozed, not spent) and the floor."""`): in a fixed number of queries, not one per agent:
  - `total`: the number of messages in the salon.
  - `last_seq`: per author, the highest `seq` they wrote: one `GROUP BY Message.author` query with `fn.MAX(Message.seq)`, as `.tuples()` cast to `Iterable[tuple[int, int]]`, made into a dict.
  - mentions: one query of `(Mention.agent, Message.seq, Message.author)` joined to `Message`, for this salon, cast to `Iterable[tuple[int, int, int]]`.
  - For each invitation from `invitations()` that is not snoozed and not `spent`: `waited` is `total + 1` if the agent never spoke, else `total - last_seq`; `mentioned` is whether any mention names this agent in a message with `seq` greater than its own last `seq` (0 if it never spoke) written by someone else; `just_spoke` is `salon.beat > 0 and invitation.last_picked_beat == salon.beat`; `intensity` and `hand_raised_at` from the agent and invitation.
  - `RoomView(mode=Mode(salon.mode), candidates=tuple(...), floor_agent_id=<the floor agent's id or None>)`.

**Writes.** Each write stores its rows, then calls a private `_event(kind, payload)` which stores a `RoomEvent` (next `seq` for this salon: the current maximum plus 1, starting at 1; `payload` as `json.dumps(payload, ensure_ascii=False)`; `created_at` from the clock) and only then publishes `RoomUpdate(salon_id, seq, kind, payload)`. Every timestamp comes from `self.clock.now()`.

| Method | Stores | Event kind | Payload, exactly these keys |
|---|---|---|---|
| `start_beat()` | `Salon.beat + 1`; returns it | none | — |
| `post_message(...)` | `Message` (next `seq` for this salon), one `Mention` per mentioned agent | `message` | `seq`, `author_id`, `author_name`, `text`, `quote_seq`, `mention_ids` (list of ids), `beat` |
| `add_reaction(message, author, emoji)` | `Reaction`; returns `False` and stores nothing if the same author already reacted with the same emoji to that message | `reaction` | `message_seq`, `author_id`, `author_name`, `emoji` |
| `set_hand(agent, raised)` | `hand_raised_at` = now, or `None`; does nothing if already so | `hand` | `agent_id`, `agent_name`, `raised` |
| `set_agent_state(agent, state)` | `Invitation.state`; does nothing if unchanged | `agent_state` | `agent_id`, `state` (the value string) |
| `record_usage(agent, kind, p, c)` | `TokenUsage` | `tokens` | `agent_id`, `kind` (value string), `agent_tokens`, `room_tokens` (totals after this row) |
| `set_salon_state(state)` | `Salon.state` | `salon_state` | `state` |
| `set_floor(agent)` | `Salon.floor_agent` | `floor` | `agent_id` (or `None`) |

`mark_picked(agent, beat)` (docstring `"""The agent has the floor: note the beat, lower its hand, and use up a floor given."""`): sets `Invitation.last_picked_beat = beat` (no event), then `set_hand(agent, raised=False)`, then `set_floor(None)` if the floor agent is this agent.

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_room.py -v`
Expected: 19 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/room.py tests/test_room.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the room: reads for the Director and the prompt, writes stored before they are published"
```

---

### Task 11: The action handlers

**Files:**
- Create: `src/causeurs/actions.py`
- Test: `tests/test_actions.py`

**Interfaces:**
- Consumes: `Reply` (Task 6); `Room` (Task 10); `Agent`, `Mode` (Task 2).
- Produces: `resolve_mentions(names: Sequence[str], cast: Sequence[Agent], author: Agent) -> list[Agent]`; `is_emoji(text: str) -> bool`; `handle_message`, `handle_reactions`, `handle_hand`, each `(room: Room, agent: Agent, reply: Reply, beat: int) -> None`; `Handler = Callable[[Room, Agent, Reply, int], None]`; `HANDLERS: tuple[Handler, ...]`; `apply_reply(room: Room, agent: Agent, reply: Reply, beat: int) -> None`.

- [ ] **Step 1: Write the failing test** — `tests/test_actions.py`:

```python
"""Action handlers: speaking, quoting, @-mentions, reacting and raising a hand."""

from factories import make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.actions import HANDLERS, apply_reply, is_emoji, resolve_mentions
from causeurs.hub import Hub
from causeurs.models import Agent, Mention, Message, Mode, Reaction
from causeurs.reply import parse_reply
from causeurs.room import Room


def setup(mode: Mode = Mode.FREE_FLOOR) -> tuple[Room, Agent, Agent, Agent]:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    room = Room(make_salon(sally, tom, ida, mode=mode.value).id, Hub(), FakeClock())
    return room, sally, tom, ida


def test_handlers_run_message_then_reactions_then_hand() -> None:
    assert [h.__name__ for h in HANDLERS] == ["handle_message", "handle_reactions", "handle_hand"]


def test_resolves_full_and_first_names_ignoring_case_and_at(db: SqliteDatabase) -> None:
    room, sally, tom, ida = setup()

    found = resolve_mentions(["@tom berg", " IDA ", "Nobody"], room.cast(), sally)

    assert found == [tom, ida]


def test_an_agent_cannot_mention_itself(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    assert resolve_mentions(["Sally Fisher", "Sally"], room.cast(), sally) == []


def test_is_emoji() -> None:
    assert is_emoji("👍")
    assert is_emoji("❤️")
    assert is_emoji("👨‍👩‍👧")
    assert not is_emoji("")
    assert not is_emoji("lol")
    assert not is_emoji("👍 yes")
    assert not is_emoji("🎉" * 17)


def test_speaking_posts_a_message_with_quote_and_mentions(db: SqliteDatabase) -> None:
    room, sally, tom, _ = setup()
    room.post_message(tom, "Words are labels.", quote_seq=None, mentions=[], beat=1)

    reply = parse_reply('{"message": "Not quite, @Tom.", "quote": 1, "mentions": ["Tom"]}')
    apply_reply(room, sally, reply, beat=2)

    message = Message.get(Message.seq == 2)
    assert (message.author, message.text, message.quote_seq, message.beat) == (
        sally, "Not quite, @Tom.", 1, 2,
    )  # fmt: skip
    assert [m.agent for m in Mention.select().where(Mention.message == message)] == [tom]


def test_silence_posts_nothing(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    apply_reply(room, sally, parse_reply('{"message": null, "mentions": ["Tom"]}'), beat=1)

    assert Message.select().count() == 0


def test_unknown_quotes_and_names_are_dropped_but_the_message_stays(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    reply = parse_reply('{"message": "Hm.", "quote": 99, "mentions": ["Nobody", "Sally"]}')
    apply_reply(room, sally, reply, beat=1)

    message = Message.get(Message.seq == 1)
    assert message.quote_seq is None
    assert Mention.select().count() == 0


def test_in_chair_led_a_mention_raises_the_named_agents_hand(db: SqliteDatabase) -> None:
    room, sally, tom, ida = setup(Mode.CHAIR_LED)

    apply_reply(room, sally, parse_reply('{"message": "Tom?", "mentions": ["Tom Berg"]}'), beat=1)

    assert room.invitation(tom).hand_raised_at is not None
    assert room.invitation(ida).hand_raised_at is None


def test_outside_chair_led_a_mention_raises_no_hand(db: SqliteDatabase) -> None:
    room, sally, tom, _ = setup(Mode.TOWN_HALL)

    apply_reply(room, sally, parse_reply('{"message": "Tom?", "mentions": ["Tom Berg"]}'), beat=1)

    assert room.invitation(tom).hand_raised_at is None


def test_reactions_skip_unknown_messages_and_words(db: SqliteDatabase) -> None:
    room, sally, tom, _ = setup()
    room.post_message(tom, "A claim.", quote_seq=None, mentions=[], beat=1)

    reply = parse_reply(
        '{"reactions": [{"message": 1, "emoji": "🤔"}, {"message": 1, "emoji": "wow"},'
        ' {"message": 7, "emoji": "👍"}]}'
    )
    apply_reply(room, sally, reply, beat=2)

    assert [(r.author, r.emoji) for r in Reaction.select()] == [(sally, "🤔")]


def test_a_reaction_to_the_agents_own_new_message_works(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    reply = parse_reply('{"message": "Ha.", "reactions": [{"message": 1, "emoji": "😄"}]}')
    apply_reply(room, sally, reply, beat=1)

    assert Reaction.select().count() == 1


def test_hand_up_and_down(db: SqliteDatabase) -> None:
    room, sally, _, _ = setup()

    apply_reply(room, sally, parse_reply('{"hand": "up"}'), beat=1)
    raised = room.invitation(sally).hand_raised_at
    apply_reply(room, sally, parse_reply('{"hand": "down"}'), beat=2)

    assert raised is not None
    assert room.invitation(sally).hand_raised_at is None
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_actions.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.actions'`.

- [ ] **Step 3: Write `src/causeurs/actions.py`**

Module docstring: `"""Action handlers: each field of the structured reply maps to one handler.\n\nAdding an action is one field in Reply and one handler here.\n"""`

- `resolve_mentions` (docstring: agents whose full name or first name matches, ignoring case and a leading "@"; unknown names and the author are left out; the result follows the cast's order): each wanted name is stripped, a leading `@` removed, stripped again, and casefolded. An agent matches when its full name casefolded, or its first name (the part before the first space) casefolded, is among the wanted names, and it is not the author (by id). No duplicates: walk the cast once.
- `is_emoji(text)` (docstring `"""1 to 16 characters, none of them ASCII. Enough to keep words out of reactions."""`): module constants `_MAX_EMOJI_LENGTH = 16` and `_ASCII_LIMIT = 128`; returns `0 < len(text) <= _MAX_EMOJI_LENGTH` and `all(ord(ch) >= _ASCII_LIMIT for ch in text)`. (Reviewer's ruling, 2026-12-05: the plan left these constants out; ruff's PLR2004 forbids the bare literals.)
- `handle_message` (docstring `"""Post the message with its quote and @-mentions. In Chair-led, a mention raises a hand."""`): nothing if `reply.message` is `None`. The quote is kept only if `room.find_message(reply.quote)` finds it; else `None`. Mentions are `resolve_mentions(reply.mentions, room.cast(), agent)`. Calls `room.post_message(agent, reply.message, quote_seq=..., mentions=..., beat=beat)`. Then, if the salon's mode is Chair-led, `room.set_hand(other, raised=True)` for each mentioned agent.
- `handle_reactions` (docstring `"""React to existing messages; unknown messages and non-emoji are skipped."""`): for each item, find the message by `seq`; if found and `is_emoji(item.emoji)`, `room.add_reaction(message, agent, item.emoji)`.
- `handle_hand`: if `reply.hand` is not `None`, `room.set_hand(agent, raised=reply.hand == "up")`.
- `HANDLERS = (handle_message, handle_reactions, handle_hand)`; `apply_reply` calls each in that order. (The message goes first, so a reply can react to its own new message.)

- [ ] **Step 4: Run the test to see it pass**

Run: `uv run pytest tests/test_actions.py -v`
Expected: 12 passed.

- [ ] **Step 5: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/actions.py tests/test_actions.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the action handlers for speaking, quoting, mentioning, reacting and raising a hand"
```

---

### Task 12: The beat loop

**Files:**
- Create: `src/causeurs/engine.py`
- Modify: `tests/fakes.py` (add `ScriptedDirector`, `EveryoneDirector`, `RecordingHub`)
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: everything above: `apply_reply` (Task 11), `Director` (Task 9), `Toast` (Task 7), `ChatRequest`, `ModelClient` (Task 5), `build_request` (Task 8), `get_reply` (Task 6), `Room`, `salon_label` (Task 10), the defaults (Task 1).
- Produces: `RUNNING_STATES = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)`; `EngineOptions(ceiling: int = CALL_CEILING, rest_seconds: float = BEAT_REST_SECONDS, recent_messages: int = RECENT_MESSAGES)` (frozen dataclass); `SalonEngine(room: Room, client: ModelClient, director: Director, options: EngineOptions | None = None)` with attributes `room`, `client`, `director`, `options`, and `async run(max_beats: int | None = None) -> None`, `async run_beat() -> list[int]`, `give_floor(agent_id: int) -> None`. Test helpers `ScriptedDirector(picks: Iterable[list[int]])` (with `views`), `EveryoneDirector()`, `RecordingHub()` (with `published`).

- [ ] **Step 1: Add the helpers to `tests/fakes.py`**

Add these imports, then run `uv run ruff check --fix tests/fakes.py` so they are in ruff's order:

```python
from causeurs.director import RoomView
from causeurs.hub import Hub, HubItem
```

and these classes at the end of the file:

```python
class ScriptedDirector:
    """Returns the scripted picks in order, then nobody."""

    def __init__(self, picks: Iterable[list[int]]) -> None:
        self._picks = deque(picks)
        self.views: list[RoomView] = []

    def pick(self, view: RoomView) -> list[int]:
        self.views.append(view)
        return self._picks.popleft() if self._picks else []


class EveryoneDirector:
    """Gives the floor to every candidate at once (to test the ceiling)."""

    def pick(self, view: RoomView) -> list[int]:
        return [candidate.agent_id for candidate in view.candidates]


class RecordingHub(Hub):
    """A hub that also keeps everything published, in order."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[HubItem] = []

    def publish(self, item: HubItem) -> None:
        self.published.append(item)
        super().publish(item)
```

- [ ] **Step 2: Write the failing test** — `tests/test_engine.py`:

```python
"""The beat loop for one salon, with a fake model client, a fake clock and scripted directors."""

import json
import logging
from dataclasses import dataclass

import pytest
from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine import EngineOptions, SalonEngine
from causeurs.hub import RoomUpdate, Toast
from causeurs.model_client import ModelCallError
from causeurs.models import (
    Agent,
    AgentState,
    Invitation,
    Message,
    RoomEvent,
    Salon,
    SalonState,
)
from causeurs.room import Room


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub
    clock: FakeClock

    @property
    def room(self) -> Room:
        return self.engine.room

    def toasts(self) -> list[Toast]:
        return [item for item in self.hub.published if isinstance(item, Toast)]

    def kinds(self) -> list[str]:
        return [item.kind for item in self.hub.published if isinstance(item, RoomUpdate)]


def rig(
    salon: Salon,
    client: FakeModelClient,
    director: ScriptedDirector,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    return Rig(SalonEngine(Room(salon.id, hub, clock), client, director, options), hub, clock)


async def test_a_beat_stores_the_message_and_counts_tokens(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(['{"message": "Hello, room."}'])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    picked = await r.engine.run_beat()

    assert picked == [sally.id]
    message = Message.get()
    assert (message.author, message.text, message.seq, message.beat) == (
        sally, "Hello, room.", 1, 1,
    )  # fmt: skip
    assert r.room.agent_tokens(sally) == 120
    assert r.room.invitation(sally).state == AgentState.LISTENING
    assert r.room.invitation(sally).last_picked_beat == 1
    assert r.kinds() == ["agent_state", "tokens", "message", "agent_state"]
    assert r.toasts() == []


async def test_the_request_is_built_from_the_room(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[tom.id], [sally.id]]))

    await r.engine.run_beat()
    await r.engine.run_beat()

    request = client.requests[1]
    assert request.model == "test-model"
    assert "Name: Sally Fisher" in request.messages[0].content
    assert "In the room: Tom Berg (semiotician), and you." in request.messages[0].content
    assert "#1 Tom Berg: Line 1" in request.messages[1].content


async def test_nobody_picked_means_no_calls(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient()
    r = rig(make_salon(sally), client, ScriptedDirector([[]]))

    assert await r.engine.run_beat() == []
    assert client.requests == []
    assert r.room.salon.beat == 1


async def test_a_failed_call_skips_the_turn_with_an_error_toast(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    client = FakeModelClient([ModelCallError("HTTP 429")])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert r.toasts() == [Toast("error", "Sally Fisher skipped a turn: the model call failed.")]
    assert "Model call failed for Sally Fisher: HTTP 429" in caplog.text
    assert r.room.invitation(sally).state == AgentState.LISTENING
    assert r.room.agent_tokens(sally) == 0


async def test_an_invalid_reply_after_repair_skips_the_turn(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    client = FakeModelClient(["nope", "still nope"])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert r.toasts() == [Toast("error", "Sally Fisher skipped a turn: the reply was not valid.")]
    assert "Invalid reply from Sally Fisher after one repair attempt: Invalid JSON" in caplog.text
    assert r.room.agent_tokens(sally) == 240


async def test_a_repaired_reply_is_used(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient(["nope", '{"message": "Better."}'])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert Message.get().text == "Better."
    assert r.toasts() == []


async def test_toasts_never_carry_room_content(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    client = FakeModelClient(['{"message": "A secret thought."}', ModelCallError("timed out")])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]] * 2))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert r.toasts()
    assert all("secret" not in toast.text for toast in r.toasts())


async def test_being_picked_lowers_the_hand_and_uses_up_the_floor(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally, floor_agent=sally)
    Invitation.update(hand_raised_at=salon.created_at).execute()
    r = rig(salon, FakeModelClient(), ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert r.room.invitation(sally).hand_raised_at is None
    assert r.room.salon.floor_agent is None


async def test_a_reply_can_raise_the_hand_again(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient(['{"message": "One more thing later.", "hand": "up"}'])
    r = rig(make_salon(sally), client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert r.room.invitation(sally).hand_raised_at is not None


async def test_give_floor_sets_the_floor_agent(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    r = rig(make_salon(sally, tom), FakeModelClient(), ScriptedDirector([]))

    r.engine.give_floor(tom.id)

    assert r.room.salon.floor_agent == tom
    assert r.room.view().floor_agent_id == tom.id
    assert r.kinds() == ["floor"]


async def test_reaching_the_agent_cap_makes_it_spent(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher", token_cap=200)
    r = rig(make_salon(sally), FakeModelClient(), ScriptedDirector([[sally.id]] * 2))

    await r.engine.run_beat()
    assert r.room.invitation(sally).state == AgentState.LISTENING
    with caplog.at_level(logging.INFO):
        await r.engine.run_beat()

    assert r.room.invitation(sally).state == AgentState.SPENT
    assert r.toasts() == [Toast("warning", "Sally Fisher is spent: its token cap is reached.")]
    assert "Agent spent: Sally Fisher in The triangle of meaning" in caplog.text
    assert r.room.view().candidates == ()


async def test_raising_the_cap_brings_a_spent_agent_back(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", token_cap=100)
    director = ScriptedDirector([[sally.id], []])
    r = rig(make_salon(sally), FakeModelClient(), director)
    await r.engine.run_beat()
    assert r.room.invitation(sally).state == AgentState.SPENT

    Agent.update(token_cap=1000).execute()
    await r.engine.run_beat()

    assert r.room.invitation(sally).state == AgentState.LISTENING
    assert [c.agent_id for c in director.views[1].candidates] == [sally.id]


async def test_reaching_the_room_cap_pauses_the_salon(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, token_cap=200)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[sally.id]] * 5))

    with caplog.at_level(logging.INFO):
        await r.engine.run()

    assert r.room.salon.state == SalonState.PAUSED
    assert len(client.requests) == 2
    assert r.toasts() == [
        Toast("warning", "The triangle of meaning paused: the room's token cap is reached.")
    ]
    assert "Salon paused: The triangle of meaning (room token cap reached)" in caplog.text
    assert r.kinds()[-1] == "salon_state"


async def test_run_rests_between_beats_and_stops_after_max_beats(db: SqliteDatabase) -> None:
    sally = make_agent()
    r = rig(
        make_salon(sally),
        FakeModelClient(),
        ScriptedDirector([[sally.id]] * 9),
        EngineOptions(rest_seconds=2.0),
    )

    await r.engine.run(max_beats=3)

    assert Message.select().count() == 3
    assert r.clock.sleeps == [2.0, 2.0, 2.0]


async def test_run_does_nothing_in_a_paused_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    client = FakeModelClient()
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=3)

    assert client.requests == []


async def test_burst_members_compose_from_the_same_moment(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    client = FakeModelClient()
    director = ScriptedDirector([[sally.id, tom.id], [sally.id]])
    r = rig(make_salon(sally, tom), client, director)

    await r.engine.run_beat()
    await r.engine.run_beat()

    first, second, third = (r.messages[1].content for r in client.requests)
    assert "No one has spoken yet." in first
    assert "No one has spoken yet." in second
    assert "#1 Sally Fisher: Line 1" in third
    assert "#2 Tom Berg: Line 2" in third
    assert [m.beat for m in Message.select().order_by(Message.seq)] == [1, 1, 2]


async def test_room_events_in_the_database_match_what_was_published(db: SqliteDatabase) -> None:
    sally = make_agent()
    r = rig(make_salon(sally), FakeModelClient(), ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    stored = [(e.seq, e.kind, json.loads(e.payload)) for e in RoomEvent.select()]
    published = [(u.seq, u.kind, u.payload) for u in r.hub.published if isinstance(u, RoomUpdate)]
    assert stored == published
```

- [ ] **Step 3: Run it to see it fail**

Run: `uv run pytest tests/test_engine.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.engine'`.

- [ ] **Step 4: Write `src/causeurs/engine.py`**

Module docstring: `"""The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish."""`

`SalonEngine.__init__` stores its arguments (`options or EngineOptions()`) and creates `self._ceiling = asyncio.Semaphore(self.options.ceiling)`.

`async run(max_beats=None)` (docstring `"""Run beats, resting between them, until the salon stops running or max_beats is hit."""`): while the salon's state is in `RUNNING_STATES`: return if `max_beats` beats have run; run a beat; then, if the salon is still running, `await self.room.clock.sleep(self.options.rest_seconds)`.

`async run_beat()` (docstring `"""One beat. Returns the ids of the agents who were given the floor."""`), in this order:
1. Refresh Spent for every invitation of the salon (`_refresh_spent`, below).
2. If `room_tokens() >= salon.token_cap`: pause at the cap (below) and return `[]`.
3. `picked = director.pick(room.view())`; `beat = room.start_beat()` (a beat is counted even when nobody is picked).
4. For each picked agent: `room.mark_picked(agent, beat)`.
5. Build **every** picked agent's request now, before any call starts, from one snapshot: `build_request(agent, room.salon, room.cast(), room.transcript(options.recent_messages))`. This is what makes agents in a burst unable to see each other's lines until the next beat.
6. `await asyncio.gather(...)` one turn per picked agent; return `picked`.

A turn (`_turn(agent, request, beat)`):
1. `set_agent_state(agent, COMPOSING)`.
2. `async with self._ceiling:` `outcome = await get_reply(self.client, request)` (the repair call, if any, happens inside the same slot).
3. If the outcome has any tokens: `room.record_usage(agent, UsageKind.SPEAKING, outcome.prompt_tokens, outcome.completion_tokens)`.
4. With a reply: `apply_reply(room, agent, reply, beat)`. With `failure == "call"`: log WARNING `"Model call failed for %s: %s"` (name, detail) and publish `Toast("error", f"{agent.name} skipped a turn: the model call failed.")`. With `failure == "invalid"`: log WARNING `"Invalid reply from %s after one repair attempt: %s"` (name, detail) and publish `Toast("error", f"{agent.name} skipped a turn: the reply was not valid.")`.
5. If `room.agent_tokens(agent) >= agent.token_cap`: make it Spent (below); else `set_agent_state(agent, LISTENING)`.

`_refresh_spent()` (docstring `"""Spent follows the cap: a raised cap brings an agent back, a lowered one benches it."""`): for each invitation: at or over its agent's cap and not yet `spent` → make it Spent; under the cap and `spent` → `set_agent_state(agent, LISTENING)`.

Making an agent Spent: `set_agent_state(agent, SPENT)`; log INFO `"Agent spent: %s in %s"` (name, `salon_label(salon)`); publish `Toast("warning", f"{agent.name} is spent: its token cap is reached.")`.

Pausing at the cap: `label = salon_label(salon)`; `set_salon_state(PAUSED)`; log INFO `"Salon paused: %s (room token cap reached)"` (label); publish `Toast("warning", f"{label} paused: the room's token cap is reached.")`.

`give_floor(agent_id)` (docstring `"""The Chair calls on an agent: it speaks next, alone, in any mode."""`): `room.set_floor(Agent.get_by_id(agent_id))`. (The Chair's controls arrive in phase 4; the simulations need this now.)

- [ ] **Step 5: Run the test to see it pass**

Run: `uv run pytest tests/test_engine.py -v`
Expected: 17 passed.

- [ ] **Step 6: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/engine.py tests/fakes.py tests/test_engine.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the beat loop: pick, compose under the ceiling, store, publish, and cap"
```

---

### Task 13: The simulations

**Files:**
- Test: `tests/test_simulations.py`

**Interfaces:**
- Consumes: `RulesDirector` (Task 9), `SalonEngine`, `EngineOptions` (Task 12), `Room` (Task 10), the fakes.
- Produces: nothing new. This task adds tests only. If one fails, the engine or Director differs from this plan: find where and fix the code to match the plan. Never change a bound or a `DirectorSettings` default to make a simulation pass; if the code matches the plan and a simulation still fails, log it and stop.

- [ ] **Step 1: Write the test** — `tests/test_simulations.py`:

```python
"""Engine simulations: many beats in milliseconds, asserting the invariants of architecture 13."""

import json
import random
from collections import Counter, defaultdict

import pytest
from factories import make_agent, make_salon
from fakes import EveryoneDirector, FakeClock, FakeModelClient, RecordingHub
from peewee import SqliteDatabase

from causeurs.director import RulesDirector
from causeurs.engine import EngineOptions, SalonEngine
from causeurs.hub import Toast
from causeurs.models import Agent, Message, Mode, Salon, SalonState
from causeurs.room import Room


def speakers_by_beat(salon: Salon) -> dict[int, list[int]]:
    beats: dict[int, list[int]] = defaultdict(list)
    for message in Message.select().where(Message.salon == salon).order_by(Message.seq):
        beats[message.beat].append(message.author.id)
    return beats


def cast_with_intensities(*intensities: int) -> list[Agent]:
    return [make_agent(f"Agent {i}", intensity=value) for i, value in enumerate(intensities)]


@pytest.mark.parametrize("seed", range(3))
async def test_no_one_holds_the_floor(db: SqliteDatabase, seed: int) -> None:
    agents = cast_with_intensities(1, 4, 7, 10)
    salon = make_salon(*agents)
    engine = SalonEngine(
        Room(salon.id, RecordingHub(), FakeClock()),
        FakeModelClient(),
        RulesDirector(random.Random(seed)),
    )

    await engine.run(max_beats=60)

    beats = speakers_by_beat(salon)
    assert len(beats) == 60
    for beat in range(2, 61):
        assert not set(beats[beat]) & set(beats[beat - 1]), f"beat {beat}"
    for start in range(1, 61 - 8):
        window = {a for beat in range(start, start + 8) for a in beats[beat]}
        assert window == {a.id for a in agents}, f"beats {start}-{start + 7}"
    counts = Counter(a for speakers in beats.values() for a in speakers)
    assert max(counts.values()) <= 2 * min(counts.values())
    assert all(len(speakers) <= 3 for speakers in beats.values())
    bursts = sum(1 for speakers in beats.values() if len(speakers) > 1)
    assert bursts <= 20


async def test_a_mentioned_agent_answers_next(db: SqliteDatabase) -> None:
    sally, tom, ida = cast_with_intensities(10, 0, 0)
    salon = make_salon(sally, tom, ida)
    mention = json.dumps({"message": "What do you think, @Agent 2?", "mentions": ["Agent 2"]})
    client = FakeModelClient([mention])
    engine = SalonEngine(
        Room(salon.id, RecordingHub(), FakeClock()), client, RulesDirector(random.Random(1))
    )

    await engine.run(max_beats=2)

    beats = speakers_by_beat(salon)
    assert beats[1] == [sally.id]
    assert beats[2][0] == ida.id


@pytest.mark.parametrize("seed", range(2))
async def test_chair_led_never_bursts_and_waits_for_the_chair(
    db: SqliteDatabase, seed: int
) -> None:
    agents = cast_with_intensities(2, 5, 8, 10)
    salon = make_salon(*agents, mode=Mode.CHAIR_LED.value)
    mention_all = json.dumps(
        {"message": "Everyone?", "mentions": [a.name for a in agents], "hand": "up"}
    )
    client = FakeModelClient([mention_all] * 40)
    engine = SalonEngine(
        Room(salon.id, RecordingHub(), FakeClock()), client, RulesDirector(random.Random(seed))
    )

    for beat in range(1, 21):
        if beat % 2:
            engine.give_floor(agents[beat % 4].id)
        await engine.run_beat()

    beats = speakers_by_beat(salon)
    for beat in range(1, 21):
        if beat % 2:
            assert beats[beat] == [agents[beat % 4].id]
        else:
            assert beats.get(beat, []) == []


@pytest.mark.parametrize("seed", range(2))
async def test_town_hall_has_one_speaker_at_a_time(db: SqliteDatabase, seed: int) -> None:
    agents = cast_with_intensities(3, 6, 9)
    salon = make_salon(*agents, mode=Mode.TOWN_HALL.value)
    rng = random.Random(seed)
    script = [
        json.dumps({"message": f"Point {n}", "hand": rng.choice(["up", None])}) for n in range(40)
    ]
    engine = SalonEngine(
        Room(salon.id, RecordingHub(), FakeClock()),
        FakeModelClient(script),
        RulesDirector(random.Random(seed)),
    )

    await engine.run(max_beats=40)

    beats = speakers_by_beat(salon)
    assert all(len(speakers) == 1 for speakers in beats.values())
    assert len(beats) == 40


async def test_the_room_cap_winds_the_salon_down(db: SqliteDatabase) -> None:
    agents = cast_with_intensities(5, 5, 5, 5)
    salon = make_salon(*agents, token_cap=2_000)
    hub = RecordingHub()
    engine = SalonEngine(Room(salon.id, hub, FakeClock()), FakeModelClient(), EveryoneDirector())

    await engine.run(max_beats=100)

    room = engine.room
    assert room.salon.state == SalonState.PAUSED
    assert 2_000 <= room.room_tokens() < 2_000 + 4 * 120
    assert Toast("warning", "The triangle of meaning paused: the room's token cap is reached.") in (
        hub.published
    )


async def test_spent_agents_are_never_picked_again(db: SqliteDatabase) -> None:
    sally, tom, ida = cast_with_intensities(5, 5, 5)
    sally.token_cap = 250
    sally.save()
    salon = make_salon(sally, tom, ida)
    engine = SalonEngine(
        Room(salon.id, RecordingHub(), FakeClock()),
        FakeModelClient(),
        RulesDirector(random.Random(2)),
    )

    await engine.run(max_beats=30)

    spoke = [m.beat for m in Message.select().where(Message.author == sally)]
    assert len(spoke) == 3
    assert engine.room.agent_tokens(sally) == 360


@pytest.mark.parametrize("ceiling", [1, 2, 3])
async def test_the_ceiling_on_calls_in_flight_is_never_exceeded(
    db: SqliteDatabase, ceiling: int
) -> None:
    salon = make_salon(*cast_with_intensities(5, 5, 5, 5, 5))
    client = FakeModelClient()
    engine = SalonEngine(
        Room(salon.id, RecordingHub(), FakeClock()),
        client,
        EveryoneDirector(),
        EngineOptions(ceiling=ceiling),
    )

    await engine.run(max_beats=4)

    assert client.max_in_flight == ceiling
    assert len(client.requests) == 20
```

- [ ] **Step 2: Run it**

Run: `uv run pytest tests/test_simulations.py -v`
Expected: 13 passed, in about 15 seconds or less. (These tests pass as soon as Tasks 1–12 match the plan; there is no failing run first. Write in the log that this task had no red step, and why.)

- [ ] **Step 3: Run the check and commit**

```bash
./causeurs.sh check
git add tests/test_simulations.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add engine simulations for the floor, the modes, the caps and the ceiling"
```

---

### Task 14: The simulate command

**Files:**
- Create: `src/causeurs/simulate.py`
- Modify: `causeurs.sh`, `README.md`, `tests/test_causeurs_sh.py`
- Test: `tests/test_simulate.py`

**Interfaces:**
- Consumes: `DirectorSettings`, `RulesDirector` (Task 9); `SalonEngine`, `EngineOptions` (Task 12); `Room` (Task 10); `Hub` (Task 7); `ChatRequest`, `ChatResult` (Task 5); `SystemClock` (Task 4); `init_db` and the models (Task 2).
- Produces: `SimulatedModelClient`; `FloorStats` (frozen dataclass: `messages: dict[int, int]`, `bursts: int`, `longest_silence: int`, `longest_silence_agent: int`, `repeats: int`, `ratio: float | None`); `floor_stats(beats: dict[int, list[int]], agent_ids: Sequence[int], total: int) -> FloorStats`; `parse_args(argv: Sequence[str]) -> argparse.Namespace`; `settings_from_args(args: argparse.Namespace) -> DirectorSettings`; `async run_simulation(args: argparse.Namespace) -> tuple[list[Agent], FloorStats]`; `format_report(args: argparse.Namespace, agents: Sequence[Agent], stats: FloorStats) -> str`; `main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int`; the `simulate` command of `causeurs.sh`.

Why: the Director's numbers decide the group's dynamics, and the owner will tune them. This command shows what a change does to how the floor is shared, without spending a token. It needs no secrets.

- [ ] **Step 1: Write the failing tests** — `tests/test_simulate.py`:

```python
"""The simulate command: Director settings tried against a stand-in model, no tokens."""

import io
from dataclasses import fields

from factories import T0
from peewee import SqliteDatabase

from causeurs.director import DirectorSettings
from causeurs.models import Agent, database
from causeurs.simulate import (
    FloorStats,
    floor_stats,
    format_report,
    main,
    parse_args,
    run_simulation,
    settings_from_args,
)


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
        Agent.create(name="Agent 1", model="m", intensity=1, created_at=T0),
        Agent.create(name="Agent 2", model="m", intensity=10, created_at=T0),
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
    agent = Agent.create(name="Agent 1", model="m", created_at=T0)
    stats = FloorStats({agent.id: 0}, 0, 5, agent.id, 0, None)

    assert format_report(parse_args(["--beats", "5"]), [agent], stats).endswith(
        "Busiest to quietest: someone never spoke"
    )


async def test_run_simulation_with_the_defaults(db: SqliteDatabase) -> None:
    agents, stats = await run_simulation(parse_args(["--beats", "30"]))

    assert [a.name for a in agents] == ["Agent 1", "Agent 2", "Agent 3", "Agent 4"]
    assert [a.intensity for a in agents] == [1, 4, 7, 10]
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
```

and append to `tests/test_causeurs_sh.py`:

```python
def test_usage_lists_every_command() -> None:
    result = subprocess.run(
        [str(ROOT / "causeurs.sh")],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )

    assert result.returncode == 1
    for command in ("check", "dev", "simulate", "up", "down", "logs", "print-env"):
        assert f"#   {command} " in result.stderr
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_simulate.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.simulate'`.

Run: `uv run pytest tests/test_causeurs_sh.py -v`
Expected: 1 failed (`test_usage_lists_every_command`, on `#   simulate `), 7 passed.

- [ ] **Step 3: Write `src/causeurs/simulate.py`**

Module docstring, the constants and the stand-in model, exactly:

```python
"""Try Director settings without spending tokens: a salon against a stand-in model, then
figures on how the floor was shared.

Run with ./causeurs.sh simulate [--beats N] [--intensities 1,4,7,10] [--jitter 0.5] ...
Every field of DirectorSettings is an option of the same name (with dashes).
"""

UNLIMITED = 10**12
MODE_NAMES = {Mode.FREE_FLOOR: "free floor", Mode.TOWN_HALL: "town hall"}


class SimulatedModelClient:
    """Stands in for the model: every reply is a line, sometimes with a raised hand or a mention."""

    def __init__(
        self, names: Sequence[str], rng: random.Random, hand_chance: float, mention_chance: float
    ) -> None:
        self._names = list(names)
        self._rng = rng
        self._hand_chance = hand_chance
        self._mention_chance = mention_chance
        self.calls = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.calls += 1
        reply: dict[str, object] = {"message": f"Line {self.calls}"}
        if self._rng.random() < self._hand_chance:
            reply["hand"] = "up"
        if self._rng.random() < self._mention_chance:
            reply["mentions"] = [self._rng.choice(self._names)]
        return ChatResult(json.dumps(reply), 100, 20)
```

`FloorStats` as in *Interfaces*.

`floor_stats(beats, agent_ids, total)` (docstring `"""beats maps a beat number (1..total) to the ids of the agents who spoke in it."""`):
- `messages`: per agent id, how many times it spoke (0 for those who never did).
- `bursts`: the number of beats with more than one speaker.
- `longest_silence` and `longest_silence_agent`: for each agent, take the list `[0, <beats it spoke in, ascending>, total + 1]`; its silence is the largest `b - a - 1` over consecutive pairs (use `itertools.pairwise`). The longest of these over all agents, and whose it is; ties go to the lowest agent id.
- `repeats`: the number of (beat, agent) pairs where the agent also spoke in the beat before.
- `ratio`: most messages divided by fewest, or `None` when someone has none.

`parse_args(argv)`: `argparse.ArgumentParser(prog="causeurs.sh simulate", description="Try Director settings without tokens.")` with `--beats` (`int`, 100), `--intensities` (default `"1,4,7,10"`, help `"one agent per value, 0-10"`), `--mode` (choices `free_floor`, `town_hall`; default `free_floor`), `--seed` (`int`, 0), `--hand-chance` (`float`, 0.0, help `"per reply, 0-1"`), `--mention-chance` (`float`, 0.0, help `"per reply, 0-1"`), and one option per field of `DirectorSettings`, generated so that a field added later becomes an option by itself:

```python
for field in fields(DirectorSettings):
    default = field.default
    assert isinstance(default, int | float)
    parser.add_argument(f"--{field.name.replace('_', '-')}", type=type(default), default=default)
```

`settings_from_args(args)`: `DirectorSettings(**{f.name: getattr(args, f.name) for f in fields(DirectorSettings)})`.

`run_simulation(args)` (docstring `"""Needs an initialised database. Caps are unlimited and nobody rests between beats."""`), with `clock = SystemClock()`:
1. A `Salon` with topic `"Simulation"`, mode `args.mode`, state `running_unattended`, `token_cap=UNLIMITED`.
2. One `Agent` per value in `args.intensities` (split on `,`), named `Agent 1`, `Agent 2`, … in order, with `model="simulated"`, that intensity and `token_cap=UNLIMITED`; each invited.
3. `SimulatedModelClient(<the agents' names>, random.Random(args.seed + 1), args.hand_chance, args.mention_chance)`; `RulesDirector(random.Random(args.seed), settings_from_args(args))`; `SalonEngine(Room(salon.id, Hub(), clock), client, director, EngineOptions(rest_seconds=0))`; `await engine.run(max_beats=args.beats)`.
4. Collect, per beat, the author ids of the salon's messages in `seq` order, and return `(agents, floor_stats(beats, <agent ids>, args.beats))`.

`format_report(args, agents, stats)`, pinned by `test_format_report`:
- `Simulated {beats} beats, {mode}, seed {seed}`, the mode written as in `MODE_NAMES`.
- `Director: ` and then `{field name with dashes} {value}` for every field of the settings, in field order, joined with `", "`.
- An empty line; `Agent      Intensity  Messages`; per agent `f"{name:<10} {intensity:>9}  {messages:>8}"`.
- An empty line; `Bursts: {bursts} of {beats} beats ({percent}%)` (percent rounded to a whole number, 0 when there are no beats); `Longest silence: {n} beats ({name})`; `Spoke in two beats running: {repeats} times`; `Busiest to quietest: {ratio:.2f}`, or `Busiest to quietest: someone never spoke`.
- Lines joined with `\n`, no trailing newline.

`main(argv=None, out=sys.stdout)`: `args = parse_args(sys.argv[1:] if argv is None else argv)`; `init_db(":memory:")`; `agents, stats = asyncio.run(run_simulation(args))`; print `format_report(...)` to `out`; return 0. End the module with `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 4: Add the `simulate` command to `causeurs.sh`**

In the header, after the `dev` line, add exactly:

```bash
#   simulate   try the Director's settings against a stand-in model (no tokens): simulate --help
```

In the `case`, after the `dev)` branch and before `up)` (no secrets needed, so no `load_settings_and_secrets`):

```bash
  simulate)
    shift
    exec uv run python -m causeurs.simulate "$@" ;;
```

and change the usage line `sed -n '3,9p' "$0" >&2` to `sed -n '3,10p' "$0" >&2`.

- [ ] **Step 5: Document it in `README.md`**

In *Development*, after the code block that ends with `./causeurs.sh dev ...`, add:

````markdown
To see how the Director shares the floor, and try other settings for it, run a simulated salon. It uses a stand-in model and costs nothing; `--help` lists every setting.

```bash
./causeurs.sh simulate --beats 200 --jitter 0.5
```
````

(One blank line before it, and one between it and the line that starts `Tests never call a real model`.)

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run pytest tests/test_simulate.py tests/test_causeurs_sh.py -v`
Expected: 17 passed.

Run: `./causeurs.sh simulate --beats 20`
Expected: a report that starts with `Simulated 20 beats, free floor, seed 0`.

- [ ] **Step 7: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/simulate.py causeurs.sh README.md tests/test_simulate.py tests/test_causeurs_sh.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the simulate command, to try the Director's settings without tokens"
```

---

### Task 15: The terminal demo

**Files:**
- Create: `src/causeurs/demo.py`
- Modify: `causeurs.sh`, `README.md`, `tests/test_causeurs_sh.py`
- Test: `tests/test_demo.py`

**Interfaces:**
- Consumes: everything above, plus `init_db` (Task 2), `generate_name` (Task 3), `SystemClock` (Task 4), `OpenAIModelClient` (Task 5), `load_settings`, `SettingsError` (Task 1). Follows the shape of Task 14's `causeurs.sh` and README changes.
- Produces: `DEFAULT_TOPIC`, `DEFAULT_CAP`, `DEFAULT_BEATS`, `PERSONAS`; `parse_args(argv: Sequence[str]) -> argparse.Namespace`; `create_demo_salon(model: str, topic: str, cap: int, rng: random.Random, clock: Clock) -> Salon`; `format_update(item: HubItem) -> str | None`; `async run_demo(args: argparse.Namespace, client: ModelClient, clock: Clock, rng: random.Random, out: TextIO) -> None`; `main(argv: Sequence[str] | None = None) -> int`; the `demo` command of `causeurs.sh`.

- [ ] **Step 1: Write the failing tests** — `tests/test_demo.py`:

```python
"""The terminal demo, run against the fake model client."""

import io
import json
import random

import pytest
from fakes import FakeClock, FakeModelClient
from peewee import SqliteDatabase

from causeurs.demo import DEFAULT_TOPIC, format_update, main, parse_args, run_demo
from causeurs.hub import RoomUpdate, Toast
from causeurs.models import Agent


def test_parse_args_defaults() -> None:
    args = parse_args(["--model", "some-model"])

    assert args.model == "some-model"
    assert args.topic == DEFAULT_TOPIC
    assert args.cap == 30_000
    assert args.beats == 12
    assert DEFAULT_TOPIC == "The practical implications of Ogden and Richards's triangle of meaning"


def test_model_is_required() -> None:
    with pytest.raises(SystemExit):
        parse_args([])


def test_format_update() -> None:
    def update(kind: str, **payload: object) -> RoomUpdate:
        return RoomUpdate(salon_id=1, seq=1, kind=kind, payload=payload)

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
    assert format_update(update("hand", agent_name="Tom Berg", raised=True)) == (
        "    Tom Berg raised a hand"
    )
    assert format_update(update("hand", agent_name="Tom Berg", raised=False)) is None
    assert format_update(update("salon_state", state="paused")) == "Salon paused."
    assert format_update(update("tokens", agent_id=1)) is None
    assert format_update(Toast("error", "Ida Holm skipped a turn: the model call failed.")) == (
        "[error] Ida Holm skipped a turn: the model call failed."
    )


async def test_run_demo_prints_the_salon(db: SqliteDatabase) -> None:
    out = io.StringIO()
    client = FakeModelClient([json.dumps({"message": "Shall we begin?", "hand": "up"})])
    args = parse_args(["--model", "some-model", "--beats", "3"])

    await run_demo(args, client, FakeClock(), random.Random(4), out)

    text = out.getvalue()
    lines = text.splitlines()
    names = [a.name for a in Agent.select().order_by(Agent.id)]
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
    assert f"Tokens used: {120 * len(client.requests)} of 30000" in text


async def test_run_demo_stops_at_the_cap(db: SqliteDatabase) -> None:
    out = io.StringIO()
    args = parse_args(["--model", "m", "--cap", "300", "--beats", "50"])

    await run_demo(args, FakeModelClient(), FakeClock(), random.Random(4), out)

    assert "Salon paused." in out.getvalue()
    assert "[warning] " in out.getvalue()


def test_main_needs_the_model_endpoint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CAUSEURS_MODEL_BASE_URL", raising=False)

    assert main(["--model", "m"]) == 2
    assert "CAUSEURS_MODEL_BASE_URL is not set" in capsys.readouterr().err
```

and in `tests/test_causeurs_sh.py`, in `test_usage_lists_every_command` (added in Task 14), add `"demo"` to the tuple after `"simulate"`, so it reads:

```python
    for command in ("check", "dev", "simulate", "demo", "up", "down", "logs", "print-env"):
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_demo.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'causeurs.demo'`.

Run: `uv run pytest tests/test_causeurs_sh.py -v`
Expected: 1 failed (`test_usage_lists_every_command`, on `#   demo `), 7 passed.

- [ ] **Step 3: Write `src/causeurs/demo.py`**

Module docstring, the constants and the personas, exactly:

```python
"""A terminal demo: a small salon against the real model endpoint, printed as it happens.

Run with ./causeurs.sh demo --model <name>. It costs tokens, bounded by --cap.
The database is in memory: nothing is written to the data folder.
"""

DEFAULT_TOPIC = "The practical implications of Ogden and Richards's triangle of meaning"
DEFAULT_CAP = 30_000
DEFAULT_BEATS = 12

PERSONAS: tuple[dict[str, str | int], ...] = (
    {
        "role": "semiotician",
        "politeness": 6, "intensity": 7, "verbosity": 5, "curiosity": 6, "contrarianism": 7,
        "positions": "Meaning lives in the relation between word, thought and thing, "
        "never in the word alone.",
        "knowledge": "Ogden and Richards, The Meaning of Meaning (1923): the triangle of "
        "symbol, thought (reference) and referent, with only an indirect, dotted link "
        "between symbol and referent.",
    },
    {
        "role": "software architect",
        "politeness": 4, "intensity": 6, "verbosity": 4, "curiosity": 8, "contrarianism": 5,
        "positions": "Most failures in large systems are failures of shared vocabulary.",
        "knowledge": "Domain-driven design: a ubiquitous language agreed within each bounded "
        "context.",
    },
    {
        "role": "primary school teacher",
        "politeness": 8, "intensity": 4, "verbosity": 6, "curiosity": 7, "contrarianism": 3,
        "positions": "A word is learned through use, not through definitions.",
        "knowledge": "How children learn words: by pointing, naming and getting it wrong.",
    },
)  # fmt: skip
```

- `parse_args(argv)`: `argparse.ArgumentParser(prog="causeurs.sh demo", description="Run a small salon and print it.")` with `--model` (required, help `"model name, as the endpoint lists it"`), `--topic` (default `DEFAULT_TOPIC`), `--cap` (`int`, default `DEFAULT_CAP`, help `"room token cap"`), `--beats` (`int`, default `DEFAULT_BEATS`, help `"at most this many"`).
- `create_demo_salon(model, topic, cap, rng, clock)` (docstring `"""Three agents with generated names, in a free-floor salon the Chair has left."""`): a `Salon` with that topic, mode `free_floor`, state `running_unattended`, `token_cap=cap`, `created_at=clock.now()`; then for each persona in order an `Agent` named `generate_name(rng, avoid=<names so far>)`, with `model=model`, `created_at=clock.now()` and the persona's fields, and an `Invitation`. Returns the salon.
- `format_update(item)` (docstring `"""One printed line for what matters to a reader; None for the rest."""`), with `p = item.payload`:

  | Item | Line |
  |---|---|
  | `Toast` | `[{level}] {text}` |
  | `message` | `#{seq} {author_name}: {text}`, or `#{seq} {author_name} (quoting #{quote_seq}): {text}` |
  | `reaction` | `    {author_name} reacted {emoji} to #{message_seq}` (four spaces) |
  | `hand`, raised | `    {agent_name} raised a hand` (four spaces); lowered → `None` |
  | `salon_state` | `Salon {state}.` |
  | anything else | `None` |

- `run_demo(args, client, clock, rng, out)` (the database must already be initialised):
  1. `salon = create_demo_salon(args.model, args.topic, args.cap, rng, clock)`; `hub = Hub()`; `queue = hub.subscribe()`; `room = Room(salon.id, hub, clock)`; `cast = room.cast()`.
  2. Print `Salon: {topic}`, then `Cast: ` + `", ".join(f"{name} ({role})")`, then an empty line.
  3. Start a printer task that prints `format_update` of each queue item (when not `None`, with `flush=True`).
  4. `await SalonEngine(room, client, RulesDirector(rng)).run(max_beats=args.beats)`; in a `finally`: cancel the printer, await it while suppressing `asyncio.CancelledError` (`contextlib.suppress`), then print whatever is left in the queue the same way.
  5. Print an empty line, `Tokens used: {room.room_tokens()} of {args.cap}`, then for each agent of the cast `    {name}: {room.agent_tokens(agent)}` (four spaces).
  All printing goes to `out`.
- `main(argv=None)`: `args = parse_args(sys.argv[1:] if argv is None else argv)`; `logging.basicConfig(level=logging.WARNING, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")` and `logging.getLogger("causeurs").setLevel(logging.INFO)` (our INFO lines, not the HTTP library's); `load_settings(os.environ)`, and on `SettingsError` print `causeurs demo: {error}` to stderr and return 2; `init_db(":memory:")`; `OpenAIModelClient(settings.model_base_url, settings.model_api_key)`; `asyncio.run(run_demo(args, client, SystemClock(), random.Random(), sys.stdout))`; on `KeyboardInterrupt` print `Stopped.` to stderr and return 130; else return 0.
- End the module with `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 4: Add the `demo` command to `causeurs.sh`**

In the header, after the `simulate` line, add exactly:

```bash
#   demo       a short salon against the real model endpoint (costs tokens): demo --model <name>
```

In the `case`, after the `simulate)` branch and before `up)`:

```bash
  demo)
    load_settings_and_secrets
    shift
    exec uv run python -m causeurs.demo "$@" ;;
```

and change the usage line `sed -n '3,10p' "$0" >&2` to `sed -n '3,11p' "$0" >&2` (the header is one line longer).

- [ ] **Step 5: Document it in `README.md`**

In *Development*, after the `./causeurs.sh simulate ...` code block added in Task 14, add:

````markdown
To watch agents talk before there is a web interface, run a short salon in the terminal against your real endpoint. It costs tokens: at most `--cap` (30,000 by default) or `--beats` beats (12 by default), whichever comes first.

```bash
./causeurs.sh demo --model <a model your endpoint lists>
```
````

(It goes between that code block and the line that starts `Tests never call a real model`, with one blank line on each side.)

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run pytest tests/test_demo.py tests/test_causeurs_sh.py -v`
Expected: 14 passed.

- [ ] **Step 7: Run the check and commit**

```bash
./causeurs.sh check
git add src/causeurs/demo.py causeurs.sh README.md tests/test_demo.py tests/test_causeurs_sh.py docs/superpowers/plans/2026-12-05-phase-1-engine-core.md
git commit -m "Add the terminal demo: a short salon against the real endpoint"
```

Write in the log: "Needs the owner: run `./causeurs.sh demo --model <name>` on the host and watch the conversation." The phase is done when the owner has.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit's summary line, the check result, any deviation from the plan and why, anything left undone, open questions. Plain text, no code blocks: the check runs ruff over Python code blocks in Markdown files too.*

### Task 1: Dependencies and settings

Created the branch phase-1-engine-core and added peewee, openai and pydantic with uv add.
Wrote src/causeurs/settings.py (Settings, SettingsError, load_settings, the phase-1 default constants) and tests/test_settings.py (5 tests; watched them fail on ModuleNotFoundError, then pass).
Commit: Add settings from the environment and the engine's dependencies.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 13 passed).
No deviation from the plan. Nothing left undone. No open questions.

### Task 2: The database and the data models

Wrote tests/conftest.py (the db fixture), tests/factories.py (T0, make_agent, make_salon), tests/test_models.py (5 tests), src/causeurs/models.py (enums, UtcDateTimeField, the eight models, MODELS) and src/causeurs/db.py (init_db, open_database).
Watched test_models.py fail on ModuleNotFoundError: No module named 'causeurs.db', then pass (5 passed).
Commit: Add the SQLite database and the engine's data models.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 18 passed).
No deviation from the plan. Nothing left undone. No open questions.

### Task 3: The name generator

Wrote tests/test_names.py (5 tests) and src/causeurs/names.py (the 48 first and 48 last names, generate_name).
Watched test_names.py fail on ModuleNotFoundError: No module named 'causeurs.names', then pass (5 passed).
Commit: Add the name generator.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 23 passed).
No deviation from the plan. Nothing left undone. No open questions.

### Task 4: The injected clock

Wrote tests/fakes.py (FakeClock only, for now) and tests/test_clock.py (3 tests), then src/causeurs/clock.py (the Clock protocol and SystemClock).
Watched test_clock.py fail on ModuleNotFoundError: No module named 'causeurs.clock', then pass (3 passed).
Commit: Add the injected clock and a fake one for tests.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 26 passed).
No deviation from the plan. Nothing left undone. No open questions.

### Task 5: The model client

Wrote tests/fakes.py (FakeModelClient) and tests/test_model_client.py (13 tests); watched it fail on ModuleNotFoundError: No module named 'causeurs.model_client', then pass with src/causeurs/model_client.py.
Watched it first trip ruff's PLR2004 on the plan's bare 500; per the reviewer's ruling (2026-12-05) added module constant _SERVER_ERROR = 500 and used retryable = error.status_code >= _SERVER_ERROR. Amended the plan's Task 5 text to match.
Commit: Add the model client with our retry rule, and a fake for tests.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 39 passed).
Deviation: the plan's exact line `status_code >= 500` cannot pass the check; replaced by the _SERVER_ERROR constant on the reviewer's ruling. Nothing else left undone. No open questions.

### Task 6: The structured reply

Wrote tests/test_reply.py (13 tests) and src/causeurs/reply.py (REPAIR_TEXT, ReplyError, ReactionItem, Reply, extract_json, parse_reply, ReplyOutcome, get_reply).
Watched test_reply.py fail on ModuleNotFoundError: No module named 'causeurs.reply', then pass (13 passed).
Commit: Add the structured reply with validation and one repair attempt.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 52 passed).
No deviation from the plan. Nothing left undone. No open questions.

### Task 7: The in-process hub

Wrote tests/test_hub.py (3 tests) and src/causeurs/hub.py (RoomUpdate, Toast, HubItem, Hub).
Wrote the module and the test together by mistake, then observed the failure the plan asks for by moving hub.py aside: ModuleNotFoundError: No module named 'causeurs.hub'; restored, 3 passed.
Commit: Add the in-process hub, with room updates and toasts as separate types.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 55 passed).
Deviation: none in the code; a process slip only (test and code written in the same step, failure then observed). Nothing left undone. No open questions.

### Task 8: The prompt builder

Wrote tests/test_prompt.py (13 tests) and src/causeurs/prompt.py (PREAMBLE, TRAIT_TEXTS, MODE_TEXTS, the text constants, TranscriptLine, Transcript, the section builders, build_request).
Watched test_prompt.py fail on ModuleNotFoundError: No module named 'causeurs.prompt', then pass (13 passed).
Ruling applied: module constants _LOW_MAX = 3 and _MIDDLE_MAX = 6 in trait_text (the plan's bare literals would fail ruff's PLR2004); plan text amended to match.
Commit: Add the prompt builder, its order pinned by a test.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 68 passed).
Deviation: the trait_text band constants, per the reviewer's ruling. Nothing else. No open questions.

### Task 9: The Director (rules)

Wrote tests/test_director.py (18 tests) and src/causeurs/director.py (DirectorSettings, Candidate, RoomView, Director, RulesDirector).
Watched test_director.py fail on ModuleNotFoundError: No module named 'causeurs.director', then pass (18 passed).
Commit: Add the rules Director, its numbers gathered in DirectorSettings.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 86 passed).
No deviation from the plan; DirectorSettings defaults untouched. Nothing left undone. No open questions.

### Task 10: The room

Wrote tests/test_room.py (19 tests) and src/causeurs/room.py (salon_label, Room with the reads and the writes).
Watched test_room.py fail on ModuleNotFoundError: No module named 'causeurs.room', then pass (19 passed).
One ruff C416 on the plan's `{author_id: seq for author_id, seq in last_rows}`; rewrote it as `dict(last_rows)`, same behaviour.
Commit: Add the room: reads for the Director and the prompt, writes stored before they are published.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 105 passed).
Deviation: the dict-comprehension rewrite, to satisfy ruff. Nothing left undone. No open questions.

### Task 11: The action handlers

Wrote tests/test_actions.py (12 tests) and src/causeurs/actions.py (resolve_mentions, is_emoji, handle_message, handle_reactions, handle_hand, HANDLERS, apply_reply).
Watched test_actions.py fail on ModuleNotFoundError: No module named 'causeurs.actions', then pass (12 passed).
Ruling applied: module constants _MAX_EMOJI_LENGTH = 16 and _ASCII_LIMIT = 128 in is_emoji (the plan's bare literals would fail ruff's PLR2004); plan text amended to match.
Commit: Add the action handlers for speaking, quoting, mentioning, reacting and raising a hand.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 117 passed).
Deviation: the is_emoji constants, per the reviewer's ruling. Nothing else. No open questions.

### Task 12: The beat loop

Added ScriptedDirector, EveryoneDirector and RecordingHub to tests/fakes.py.
Wrote tests/test_engine.py (17 tests) and src/causeurs/engine.py (RUNNING_STATES, EngineOptions, SalonEngine with run, run_beat, _turn, _refresh_spent, _make_spent, _pause_at_cap, give_floor).
Watched test_engine.py fail on ModuleNotFoundError: No module named 'causeurs.engine', then pass (17 passed).
One ruff format pass over engine.py after the first check flagged it; no behaviour change.
Commit: Add the beat loop: pick, compose under the ceiling, store, publish, and cap.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 134 passed).
No deviation from the plan. Nothing left undone. No open questions.

### Task 13: The simulations

Wrote tests/test_simulations.py (13 tests) only; no source change.
No red step: the plan says these pass as soon as Tasks 1-12 match the plan, so the first run was 13 passed (5.2 s).
Commit: Add engine simulations for the floor, the modes, the caps and the ceiling.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 147 passed).
No deviation from the plan; no DirectorSettings default or bound changed. Nothing left undone. No open questions.

### Task 14: The simulate command

Wrote tests/test_simulate.py (9 tests) and src/causeurs/simulate.py (UNLIMITED, MODE_NAMES, SimulatedModelClient, FloorStats, floor_stats, parse_args, settings_from_args, run_simulation, format_report, main); added the simulate command to causeurs.sh and the README, and test_usage_lists_every_command to tests/test_causeurs_sh.py.
Watched test_simulate.py fail on ModuleNotFoundError: No module named 'causeurs.simulate' and test_causeurs_sh.py fail on '#   simulate ', then both pass (17 passed).
One ruff C420 on the plan's `{agent_id: 0 for agent_id in agent_ids}`; rewrote it as `dict.fromkeys(agent_ids, 0)`, same behaviour.
./causeurs.sh simulate --beats 20 starts with "Simulated 20 beats, free floor, seed 0" as the plan expects.
Commit: Add the simulate command, to try the Director's settings without tokens.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 157 passed).
Deviation: the dict.fromkeys rewrite, to satisfy ruff. Nothing left undone. No open questions.

### Task 15: The terminal demo

Wrote tests/test_demo.py (6 tests) and src/causeurs/demo.py (DEFAULT_TOPIC, DEFAULT_CAP, DEFAULT_BEATS, PERSONAS, parse_args, create_demo_salon, format_update, run_demo, main); added the demo command to causeurs.sh and the README, and "demo" to test_usage_lists_every_command.
Watched test_demo.py fail on ModuleNotFoundError: No module named 'causeurs.demo' and test_causeurs_sh.py fail on '#   demo ', then both pass (14 passed).
Commit: Add the terminal demo: a short salon against the real endpoint.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 163 passed).
No deviation from the plan. Nothing left undone. No open questions.
Needs the owner: run `./causeurs.sh demo --model <name>` on the host and watch the conversation. The phase is done when the owner has.
