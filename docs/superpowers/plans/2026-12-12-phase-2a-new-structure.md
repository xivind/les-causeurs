# Phase 2a: The New Structure — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. Do the tasks in order, one commit each, on the branch `phase-2a-new-structure`. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** Rebuild phase 1's code into the layered packages of architecture decision 15, with migrations, kinds of agent, modes as presets, a prompt that only grows at the end, reasoning models, orders to the running engine and services that the web app and the commands share — while the floor is shared exactly as before.

**Architecture:** Four layers (principle 5): presentation (`web/`, `cli/`), application (`services/`, `engine/`, `actions/`), domain (`facts/`, `rules/`, `modes/`, `texts/`, `prompts/`, `names`), infrastructure (`store/`, `llm/`, `hub`, `clock`, `settings`). Dependencies point toward the domain; only `store/` imports Peewee; plain frozen records (`facts/`) cross every boundary. The engine writes through the store, then publishes (the `Recorder`); the Chair's moves are orders the engine applies; `wiring` builds everything.

**Tech Stack:** Python 3.11, FastAPI, Peewee 4 with `playhouse.migrate`, `openai`, Pydantic 2, pytest with pytest-asyncio (auto mode). No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (principles; decisions 4, 6, 13, 14, 15, 16, 17), `docs/roadmap.md` (*Phase 2a*), `CLAUDE.md`. Context: `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit. No new dependency (`uv add` is not used in this phase).
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly; it uses the `Clock` and `random.Random` it is given. Datetimes are timezone-aware UTC.
- **Layers** (decision 15): presentation may import application, domain, `causeurs.hub` and `causeurs.wiring`; application may import domain and infrastructure; infrastructure may import domain only (and itself); domain imports only the domain. A layer may import its own layer. `causeurs.wiring` may import anything. Imports inside `causeurs` are absolute (`from causeurs.x import y`), never relative. `tests/test_layers.py` (Task 1) enforces this.
- **Only `causeurs.store` imports `peewee` or `playhouse`.** Peewee rows never leave `store/`: its functions return records from `causeurs.facts`.
- **Write first, then publish:** every write goes through a `store` function before the `Hub` gets the update. Only the application layer publishes.
- **The salon events table holds only what agents see:** kinds `message`, `reaction`, `salon_change` (decision 4). Agent states, hands, the salon's state and the floor go into stream entries and are published as `StatusUpdate`s.
- **The floor is shared exactly as in phase 1.** `tests/test_floor_golden.py` (Task 1) pins `simulate`'s output for three settings, character for character. If it fails, the change is wrong, not the test.
- Exact texts (prompt text, toasts, logs, payload keys, enum values) are exact, character for character.
- Every function, including tests, has type hints (`-> None` on tests); a docstring for every module and for any function whose purpose is not obvious from its name.
- At most 5 parameters per function (not counting `self`); group them in a frozen dataclass when more are needed.
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Logs use `logging.getLogger(__name__)`; no emojis; never log prompts or secrets.
- Tests import helpers as `from fakes import ...` and `from factories import ...`. Tests may use `store` tables directly (the layer test covers `src/` only).
- Every new package's `__init__.py` holds only a docstring, unless the task gives its exports (re-exports between `engine/` and `actions/` would make a circular import).
- When the plan changes a text, a default or a behaviour that an existing test asserts, the task names the test and its new assertion; making that change is part of the task. Changing any other existing assertion is not allowed: stop and log it.
- Store owners: a store function writes only its own module's tables; it may join another owner's table to read (an author's name, for example).
- When a task moves a module, it updates every import of it (in `src/` and `tests/`) and deletes the old file. Old tests move with their code and keep their names unless the task says otherwise.

## Settled with the owner (2026-12-10 to 12)

All in the architecture and the roadmap; listed so the reviewer can check the code against them: packages and layers (decision 15); plain facts; only `store/` imports Peewee; migrations, backups and the refusal of a pre-2a database (decision 16); kinds of agent (member, Rapporteur, Chair) and a message signed by an agent or the human Chair; modes as presets with no branch on the mode; the prompt that grows only at the end, cut in jumps, reactions as quoted entries (decision 6); reasoning: an allowance on every call, *model default / off / low / medium / high*, an overlong message is a failed turn with a toast (decision 14); orders to the running engine (decision 17); services shared by the web app and the commands; the decision-model names removed.

**Calls the reviewer made inside those** (the owner may veto in review):

1. A reaction in the prompt has no number of its own, so no one quotes or reacts to a reaction: `Nina Berg reacted 🤔 to #12 Fred Faraday: "Meaning lives in use…"`. A quote shows its excerpt the same way.
2. Orders are applied synchronously by the engine between its awaits (`SalonEngine.apply`). In one asyncio event loop that is the queue: nothing else runs while an order is applied, so there is one writer and the order of moves is kept, without a queue object or a timeout. Decision 17 says so.
3. *Off* is sent as `reasoning_effort: "none"`; *model default* sends no field; the others send their own value. Whether the gateway drops a field a model does not accept is gateway configuration.
4. Defaults: message max length 300 tokens (was 600: the demo's messages ran long); reasoning allowance 2,000 tokens; `quote_max_chars` 80; `conversation_max_tokens` 6,000; `conversation_keep_tokens` 3,000. They become global settings in phase 2b.
5. The salon section describes the salon as of its *stretch*: the snapshot is taken when the salon is created, when it starts or resumes, and at every jump.
6. The orders built now: pause, close, leave, return, give the floor, post (the human Chair), set the topic, set the mode. *React* (the Chair) and *set the goal* join with their features.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/facts/enums.py` | domain | Every enum: modes, states, kinds |
| `src/causeurs/facts/records.py` | domain | The frozen records passed between layers |
| `src/causeurs/facts/chat.py` | domain | `ChatMessage`, `ChatRequest`, `ChatResult` |
| `src/causeurs/facts/actions.py` | domain | `ActionSpec` |
| `src/causeurs/names.py` | domain | The name generator (unchanged) |
| `src/causeurs/modes/` | domain | `ModePreset`, `DirectorSettings`, one preset per mode, `PRESETS` |
| `src/causeurs/rules/floor.py` | domain | Candidates, scoring, the floor rules, `RulesDirector` |
| `src/causeurs/texts/prompt.py`, `texts/toasts.py` | domain | Every text agents or the user see, except an action's own |
| `src/causeurs/prompts/` | domain | Token estimate, conversation, prompt builder, reply schema |
| `src/causeurs/store/` | infrastructure | Tables (one owner each), queries returning facts, migrations |
| `src/causeurs/llm/client.py` | infrastructure | The model client |
| `src/causeurs/hub.py`, `clock.py`, `settings.py` | infrastructure | Hub, clock, environment settings and defaults |
| `src/causeurs/actions/` | application | One module per action; `ACTIONS`, `apply_reply` |
| `src/causeurs/engine/` | application | `Recorder`, the reply call, `SalonEngine`, orders |
| `src/causeurs/services/` | application | `AgentService`, `SalonService` |
| `src/causeurs/wiring.py` | composition root | Builds the parts |
| `src/causeurs/web/app.py` | presentation | `create_app()`, start-up, `/health` |
| `src/causeurs/cli/simulate.py`, `cli/demo.py` | presentation | The two commands |

## Review Focus

1. **A salon left running when the app stopped.** On start-up it must come back paused, and no engine may start by itself. Test in Task 10.
2. **A database from phase 1 in the data folder.** The app must refuse to start, name the file, and delete nothing. Test in Task 2.
3. **The Chair pauses while calls are in flight.** Calls in flight land and are counted; no new call starts; no toast is repeated. Test in Task 9.
4. **An agent writes past its max length on a model that reasons.** The call had room (max length plus the allowance); the message is not shown, the turn fails once, with one toast and a stream entry. Test in Task 8.
5. **A reaction to an old message, or a topic change, mid-salon.** No earlier line of any agent's prompt changes. Test in Task 7.

---

### Task 1: The domain records, the layer test and the golden test

**Files:**
- Create: `src/causeurs/facts/__init__.py`, `facts/enums.py`, `facts/records.py`, `facts/chat.py`, `facts/actions.py`
- Create: `tests/test_layers.py`, `tests/test_facts.py`, `tests/test_floor_golden.py` (the pin of *the floor is shared exactly as in phase 1*; every later task keeps it passing unchanged)
- Modify: every module that defines or imports the enums (`models.py`) or the chat types (`model_client.py`): they now import them from `causeurs.facts`.

**Interfaces:**
- Produces, in `causeurs.facts.enums` (all `StrEnum`, values exact):
  - `Mode`: `FREE_FLOOR = "free_floor"`, `TOWN_HALL = "town_hall"`, `CHAIR_LED = "chair_led"`
  - `SalonState`: `RUNNING = "running"`, `RUNNING_UNATTENDED = "running_unattended"`, `PAUSED = "paused"`, `CLOSED = "closed"`
  - `AgentState`: `LISTENING = "listening"`, `COMPOSING = "composing"`, `SPENT = "spent"`
  - `UsageKind`: `SPEAKING = "speaking"`, `LISTENING = "listening"`
  - `AgentKind`: `MEMBER = "member"`, `RAPPORTEUR = "rapporteur"`, `CHAIR = "chair"`
  - `AuthorKind`: `AGENT = "agent"`, `CHAIR = "chair"`
  - `ReasoningEffort`: `MODEL_DEFAULT = "model_default"`, `OFF = "off"`, `LOW = "low"`, `MEDIUM = "medium"`, `HIGH = "high"`
  - `EventKind`: `MESSAGE = "message"`, `REACTION = "reaction"`, `SALON_CHANGE = "salon_change"`
  - `SalonChange`: `CHAIR_LEFT = "chair_left"`, `CHAIR_RETURNED = "chair_returned"`, `TOPIC = "topic"`, `MODE = "mode"`
  - `StreamKind`: `STATE = "state"`, `HAND = "hand"`, `TOO_LONG = "too_long"`, `REASONING = "reasoning"`, `SALON_STATE = "salon_state"`, `FLOOR = "floor"`
- Produces, in `causeurs.facts.chat` (frozen dataclasses): `ChatMessage(role: Literal["system", "user", "assistant"], content: str)`; `ChatRequest(model: str, messages: tuple[ChatMessage, ...], temperature: float, max_tokens: int, reasoning_effort: str | None = None)`; `ChatResult(text: str, prompt_tokens: int, completion_tokens: int, cached_tokens: int = 0, reasoning_tokens: int = 0, finish_reason: str | None = None, reasoning_text: str = "")`.
- Produces, in `causeurs.facts.actions`: `ActionSpec(name: str, shape_lines: tuple[str, ...])` (frozen).
- Produces, in `causeurs.facts.records` (all frozen dataclasses, fields in this order; define `Stretch` before `SalonFacts`):
  - `AgentProfile(role: str = "", company: str = "", politeness: int = 5, intensity: int = 5, verbosity: int = 5, curiosity: int = 5, contrarianism: int = 5, knowledge: str = "", positions: str = "")`
  - `AgentFacts(id: int, name: str, profile: AgentProfile, model: str, temperature: float, max_tokens: int, reasoning_effort: ReasoningEffort, token_cap: int, kind: AgentKind)`
  - `SalonFacts(id: int, topic: str, mode: Mode, state: SalonState, token_cap: int, beat: int, floor_agent_id: int | None, stretch: Stretch)`
  - `Stretch(start_seq: int, topic: str, mode: Mode, chair_present: bool)`
  - `CastMember(agent: AgentFacts, snoozed: bool, state: AgentState, hand_raised_at: datetime | None, last_picked_beat: int)`
  - `MessageFacts(seq: int, author_kind: AuthorKind, author_id: int | None, author_name: str, text: str, quote_seq: int | None, beat: int)`
  - `SalonEventFacts(seq: int, kind: EventKind, data: Mapping[str, Any])`
  - `FloorFacts(total_messages: int, last_seq: Mapping[int, int], mentions: tuple[tuple[int, int, int | None], ...])` — each mention is (mentioned agent id, message seq, author agent id or `None` for the human Chair)
  - `StreamEntryFacts(agent_id: int | None, kind: StreamKind, data: Mapping[str, Any], created_at: datetime)`

- [ ] **Step 1: Write the layer test.** `tests/test_layers.py` reads every `.py` file under `src/causeurs/` with `ast` and checks imports against these tables (copy them exactly):

```python
LAYERS: dict[str, str] = {
    "web": "presentation", "cli": "presentation",
    "services": "application", "engine": "application", "actions": "application",
    "facts": "domain", "rules": "domain", "modes": "domain", "texts": "domain",
    "prompts": "domain", "names": "domain",
    "store": "infrastructure", "llm": "infrastructure", "hub": "infrastructure",
    "clock": "infrastructure", "settings": "infrastructure",
}  # fmt: skip
EXEMPT = {"wiring"}
LEGACY = {"actions", "app", "db", "demo", "director", "engine", "model_client", "models",
          "prompt", "reply", "room", "simulate"}  # fmt: skip
ALLOWED_LAYERS = {
    "presentation": {"presentation", "application", "domain"},
    "application": {"application", "domain", "infrastructure"},
    "domain": {"domain"},
    "infrastructure": {"infrastructure", "domain"},
}
ALLOWED_EXTRA = {"presentation": {"hub", "wiring"}}
```

A module's name is the first part of its path under `src/causeurs/` without `.py` (`store/salon.py` → `store`; `hub.py` → `hub`); `__init__.py` at the top is skipped. `LEGACY` names a phase 1 *module file*; while it exists, a file at `src/causeurs/<name>.py` is legacy even when a package of the same name will replace it. Tests (each a separate function):
- `test_imports_follow_the_layers`: for every non-legacy, non-exempt module, every `causeurs.X` it imports has `LAYERS[X]` in `ALLOWED_LAYERS[own layer]`, or `X` in `ALLOWED_EXTRA.get(own layer, set())`; importing a legacy module from a non-legacy one fails.
- `test_every_module_has_a_layer`: every module name is in `LAYERS`, `EXEMPT`, or is a legacy file.
- `test_no_relative_imports`: no `ImportFrom` with `level > 0` anywhere.
- `test_only_the_store_imports_peewee`: only modules named `store` (and legacy files) import `peewee` or `playhouse`.

The failure message names the file and the import. `LEGACY` shrinks as tasks delete files; Task 11 deletes the set.

- [ ] **Step 2: Write `tests/test_facts.py`:**

```python
def test_enum_values_are_stored_strings() -> None:
    assert ReasoningEffort.MODEL_DEFAULT.value == "model_default"
    assert AgentKind.MEMBER.value == "member"
    assert AuthorKind.CHAIR.value == "chair"
    assert StreamKind.TOO_LONG.value == "too_long"


def test_records_are_frozen() -> None:
    profile = AgentProfile()
    assert (profile.politeness, profile.role) == (5, "")
    with pytest.raises(dataclasses.FrozenInstanceError):
        profile.role = "x"  # type: ignore[misc]  # proving it is frozen


def test_chat_result_defaults() -> None:
    result = ChatResult("{}", 10, 2)
    assert (result.cached_tokens, result.reasoning_tokens, result.finish_reason) == (0, 0, None)
```

- [ ] **Step 3: Write `tests/test_floor_golden.py` against today's code** (import `main` from `causeurs.simulate`). Each case runs `main(argv, out=io.StringIO())` and compares the whole output:

```python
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
""",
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
""",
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
""",
    ),
]


@pytest.mark.parametrize(("argv", "expected"), CASES)
def test_simulate_shares_the_floor_as_in_phase_1(argv: list[str], expected: str) -> None:
    out = io.StringIO()
    assert main(argv, out=out) == 0
    assert out.getvalue() == expected
```

(The `Director:` lines are longer than 100 characters. Put `# noqa: E501  # the exact report text` after the closing `""",` of each case (the line where the string ends), never inside the string; ruff accepts it there.)
- [ ] **Step 4: Run** `uv run pytest tests/test_floor_golden.py -v`. Expected: PASS on today's code. If it does not, stop and log the actual output: the plan's expectation is wrong, not the code.
- [ ] **Step 5: Run** `uv run pytest tests/test_layers.py tests/test_facts.py -v`. Expected: `test_facts` fails (no `causeurs.facts`).
- [ ] **Step 6: Create the `facts` package** as in *Interfaces*; `models.py` and `model_client.py` import the enums and chat types from it instead of defining them. Each file's module docstring says what it holds.
- [ ] **Step 7: Run** `./causeurs.sh check`. Expected: all green, the layer and golden tests included.
- [ ] **Step 8: Commit** `git commit -m "Add the domain records, the layer test and the floor's golden test"` (with this plan file).

---

### Task 2: The store and migrations

**Files:**
- Create: `src/causeurs/store/__init__.py`, `store/db.py`, `store/agents.py`, `store/salon.py`, `store/streams.py`, `store/schema.py`, `store/migrations.py`
- Delete: `src/causeurs/models.py`, `src/causeurs/db.py` (remove both from `LEGACY`)
- Modify: `src/causeurs/settings.py` (`ROOM_TOKEN_CAP` becomes `SALON_TOKEN_CAP`, same value), `room.py`, `engine.py`, `demo.py`, `simulate.py`, `actions.py`, `director.py`, `tests/conftest.py`, `tests/factories.py`, every test that imports `causeurs.models` or `causeurs.db`
- Test: `tests/test_store.py`, `tests/test_migrations.py` (replace `tests/test_models.py`; keep its tests, moved to `test_store.py`)

**Interfaces:**
- `causeurs.store.db`: `database = SqliteDatabase(None)`, `UtcDateTimeField` and `BaseModel` (moved unchanged from `models.py`).
- Tables (Peewee default table names), each in its owner:
  - `store/agents.py`: `Agent` — phase 1's columns, plus `kind = CharField(default="member")`; `reasoning_effort` defaults to `"model_default"`.
  - `store/salon.py`: `Salon` — phase 1's columns, plus `stretch_start_seq = IntegerField(default=1)`, `stretch_topic = TextField(default="")`, `stretch_mode = CharField(default="free_floor")`, `stretch_chair_present = BooleanField(default=True)`; `Invitation`, `Mention`, `Reaction` unchanged; `Message` with `author_kind = CharField(default="agent")` and `author = ForeignKeyField(Agent, null=True)`; `SalonEvent` (phase 1's `RoomEvent`, renamed); `TokenUsage` plus `cached_tokens = IntegerField(default=0)`.
  - `store/streams.py`: `StreamEntry(salon = ForeignKeyField(Salon, null=True, on_delete="CASCADE"), agent = ForeignKeyField(Agent, null=True, on_delete="CASCADE"), kind = CharField(), data = TextField(), created_at = UtcDateTimeField())`.
  - `store/schema.py`: `ALL_TABLES = [Agent, Salon, Invitation, Message, Mention, Reaction, SalonEvent, TokenUsage, StreamEntry]`.
- `causeurs.store.agents`:
  - `create_agent(name: str, model: str, profile: AgentProfile, now: datetime, token_cap: int | None = None) -> AgentFacts` (a `None` cap leaves the column default)
  - `get_agent(agent_id: int) -> AgentFacts`
- `causeurs.store.salon` (every function takes `salon_id` first where it has one):
  - `create_salon(topic: str, mode: Mode, state: SalonState, token_cap: int | None, now: datetime) -> SalonFacts` — the stretch snapshot is the new salon's topic, mode and `state == RUNNING`
  - `invite(salon_id: int, agent_id: int) -> None`
  - `get_salon(salon_id: int) -> SalonFacts`
  - `salon_ids_in_states(states: Collection[SalonState]) -> list[int]` (by id)
  - `set_state(salon_id, state: SalonState) -> None`; `set_topic(salon_id, topic: str) -> None`; `set_mode(salon_id, mode: Mode) -> None`; `set_floor(salon_id, agent_id: int | None) -> None`
  - `set_stretch(salon_id, stretch: Stretch) -> None`
  - `start_beat(salon_id) -> int` (increments and returns the beat)
  - `cast(salon_id) -> list[CastMember]` (every invitation, by agent id, snoozed ones included)
  - `set_last_picked(salon_id, agent_id: int, beat: int) -> None`
  - `set_hand(salon_id, agent_id: int, raised_at: datetime | None) -> bool` — False when the hand's up-or-down state is unchanged: raising a hand already up keeps its first time (its place in the queue) and returns False
  - `set_agent_state(salon_id, agent_id: int, state: AgentState) -> bool` (False when unchanged)
  - `add_message(salon_id, new: NewMessage) -> tuple[MessageFacts, SalonEventFacts]` — stores the message, its mentions and its `message` salon event (data below) in one transaction, and returns the message's facts and its event's facts. (Amended after review: Task 6's `Recorder` publishes the event from these facts.) `NewMessage` is a frozen dataclass in `store/salon.py`: `author: AgentFacts | None` (None: the human Chair), `text: str`, `quote_seq: int | None`, `mention_ids: tuple[int, ...]`, `beat: int`, `now: datetime`.
  - `find_message(salon_id, seq: int) -> MessageFacts | None`
  - `messages(salon_id) -> list[MessageFacts]` (by seq)
  - `add_reaction(salon_id, message_seq: int, author: AgentFacts, emoji: str, now: datetime) -> SalonEventFacts | None` — `None` when that author already gave that emoji to that message; otherwise stores the reaction and its `reaction` salon event
  - `add_salon_change(salon_id, change: SalonChange, value: str, now: datetime) -> SalonEventFacts`
  - `events_from(salon_id, start_seq: int) -> list[SalonEventFacts]` (seq ≥ start_seq, by seq)
  - `record_usage(salon_id, usage: NewUsage) -> None` — `NewUsage` (frozen, in `store/salon.py`): `agent_id: int`, `kind: UsageKind`, `prompt_tokens: int`, `cached_tokens: int`, `completion_tokens: int`, `now: datetime`
  - `agent_tokens(salon_id, agent_id: int) -> int`; `salon_tokens(salon_id) -> int` (prompt + completion, as in phase 1)
- `causeurs.store.streams`: `add_entry(salon_id: int | None, agent_id: int | None, kind: StreamKind, data: Mapping[str, Any], now: datetime) -> None`; `entries(salon_id: int, agent_id: int | None = None) -> list[StreamEntryFacts]` (in order; `agent_id=None` returns all of the salon's entries).
- Salon event data (exact keys; JSON in `SalonEvent.payload`):
  - `message`: `seq`, `author_kind`, `author_id` (null for the Chair), `author_name` (`"The Chair"` for the Chair), `text`, `quote_seq`, `quote_author` and `quote_text` (the quoted message's author name and text, or null), `mention_ids`, `beat`
  - `reaction`: `message_seq`, `message_author`, `message_text`, `author_id`, `author_name`, `emoji`
  - `salon_change`: `change` (a `SalonChange` value), `value`
  - Event seqs and message seqs are both per salon, counted separately, from 1.
- `causeurs.store.migrations`: `SCHEMA_VERSION = len(STEPS)` (1 in this phase); `STEP_1_SQL: tuple[str, ...]`; `STEPS: tuple[Callable[[SqliteDatabase], None], ...]`; `class MigrationError(Exception)`; `current_version(db: SqliteDatabase) -> int | None`; `migrate(db: SqliteDatabase) -> int`.
- `causeurs.store` (`__init__.py`): `init_db(path: str | Path) -> SqliteDatabase` (opens with WAL and foreign keys, then migrates); `open_database(data_dir: Path) -> SqliteDatabase` (creates the folder; backs up, then `init_db` on `data_dir / "causeurs.db"`).

**How the migrations work** (decision 16):
- A table `SchemaVersion(version = IntegerField())`, defined in `migrations.py`, holds one row. `migrate()` creates it if missing, never through a step.
- `migrate(db)`: if the database has any table other than `schemaversion` and `sqlite_*` but no `schemaversion` table, raise `MigrationError("The database has tables but no schema version: it was made before phase 2a. Move the file aside and start again.")`. If its version is above `SCHEMA_VERSION`, raise `MigrationError(f"The database is at schema version {version}, newer than this app ({SCHEMA_VERSION}). Use a newer version of the app.")`. Otherwise run `STEPS[version:]` (a missing version counts as 0), each in its own `db.atomic()` that also updates the version; return the version.
- Step 1 runs `STEP_1_SQL`, the `CREATE TABLE` and `CREATE INDEX` statements of `ALL_TABLES`, frozen as text so that later changes to the tables never change step 1. Generate it once, after writing the tables: create `ALL_TABLES` in a fresh in-memory database and copy `SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY rowid` into the tuple, one string per statement. This is the one raw SQL in the app (Peewee cannot express a frozen schema), so `migrations.py` says so in a comment.
- `open_database`: if `causeurs.db` exists and `current_version` is below `SCHEMA_VERSION` (`None` counts as 0), copy it first to `causeurs.db.backup-v{current or 0}` in the same folder, with `sqlite3`'s backup API (it includes the WAL), overwriting an older backup of that name. Then `init_db`. A `MigrationError` from it is raised again as `MigrationError(f"{path}: {message}")`, so the refusal names the file.

- [ ] **Step 1: Write `tests/test_migrations.py`:**

```python
def schema(db: SqliteDatabase) -> list[tuple[str, str, str]]:
    rows = db.execute_sql(
        "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL "
        "AND name != 'schemaversion' ORDER BY name"
    ).fetchall()
    return [tuple(row) for row in rows]


def test_migrating_an_empty_database_matches_the_tables() -> None:
    migrated = SqliteDatabase(":memory:")
    migrate(migrated)
    fresh = SqliteDatabase(":memory:")
    with fresh.bind_ctx(ALL_TABLES):
        fresh.create_tables(ALL_TABLES)
    assert schema(migrated) == schema(fresh)
    assert current_version(migrated) == SCHEMA_VERSION


def test_running_the_migrations_again_changes_nothing() -> None:
    # migrate twice; same schema, same version
    ...


def test_a_failing_step_rolls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    # monkeypatch STEPS and SCHEMA_VERSION to (step 1, a step that creates a table then raises
    # RuntimeError) and 2; migrate raises RuntimeError; version stays 1; the step's table
    # does not exist
    ...


def test_a_phase_1_database_is_refused() -> None:
    # a database with a table "salon" and no schemaversion -> MigrationError, the message exact
    ...


def test_a_newer_database_is_refused() -> None:
    # version 2 stored -> MigrationError, exact message
    ...


def test_open_database_backs_up_before_migrating(tmp_path: Path) -> None:
    # an existing causeurs.db with schemaversion at 0 -> causeurs.db.backup-v0 exists afterwards
    ...


def test_open_database_refuses_and_deletes_nothing(tmp_path: Path) -> None:
    # a phase-1-style causeurs.db -> MigrationError whose text starts with the file's path;
    # the file is still there, unchanged in size
    ...
```

- [ ] **Step 2: Write `tests/test_store.py`:** phase 1's `test_models.py` tests, moved; plus one test per function in *Interfaces*, each asserting the returned facts. These are required, each named for what it proves:
  - `test_create_agent_returns_facts_with_defaults` (kind `MEMBER`, reasoning `MODEL_DEFAULT`, the profile's values)
  - `test_add_message_stores_the_mentions_and_one_event` (the event's `data` equals the exact keys above; the Chair's message has `author_id` None and `author_name` "The Chair")
  - `test_a_quote_carries_the_quoted_author_and_text`
  - `test_message_and_event_seqs_count_separately` (a message, a reaction, a message: message seqs 1, 2; event seqs 1, 2, 3)
  - `test_a_reaction_is_stored_once`
  - `test_events_from_returns_the_stretch_in_order`
  - `test_usage_adds_up_per_agent_and_per_salon` (cached tokens stored, not added to the totals)
  - `test_stream_entries_filter_by_agent`
  - `test_set_hand_and_agent_state_report_a_change`
  - `test_create_salon_takes_the_stretch_snapshot`
- [ ] **Step 3: Run** `uv run pytest tests/test_store.py tests/test_migrations.py -v`. Expected: FAIL (no `causeurs.store`).
- [ ] **Step 4: Write the store** as in *Interfaces*. `tests/conftest.py` imports `init_db` from `causeurs.store`; `tests/factories.py` creates rows with the store's tables. `Room` and the other legacy modules switch to the new tables with the least change: `RoomEvent` becomes `SalonEvent` (they keep writing every kind there until Task 6), `ROOM_TOKEN_CAP` becomes `SALON_TOKEN_CAP`. `make_salon` sets `stretch_topic`, `stretch_mode` and `stretch_chair_present` from the salon's own topic, mode and state (running) unless given; `demo` and `simulate` create their salons with `store.salon.create_salon`.
  Changed assertions: phase 1's defaults test now expects `reasoning_effort == "model_default"`; legacy `prompt.py` sends `None` for `"model_default"`, so `test_unset_reasoning_effort_is_not_sent` passes unchanged.
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: all green.
- [ ] **Step 6: Commit** `git commit -m "Move the tables into the store, with migrations"`.

---

### Task 3: The model client

**Files:**
- Create: `src/causeurs/llm/__init__.py`, `llm/client.py` (from `model_client.py`, which is deleted and leaves `LEGACY`)
- Create: `src/causeurs/prompts/__init__.py`, `prompts/tokens.py` (`estimate_tokens`, moved from the client unchanged)
- Modify: `tests/fakes.py`: `FakeModelClient(script: Iterable[str | ChatResult | Exception] = (), *, prompt_tokens: int = 100, completion_tokens: int = 20, cached_tokens: int = 0)`; a scripted `ChatResult` is returned as it is; a `str` becomes `ChatResult(text, prompt_tokens, completion_tokens, cached_tokens)`
- Test: `tests/test_model_client.py` (moved imports; new tests below)

**Interfaces:**
- `causeurs.llm.client`: `ModelClient` (Protocol, `async def chat(self, request: ChatRequest) -> ChatResult`), `ModelCallError`, `OpenAIModelClient` — as phase 1, using `causeurs.facts.chat`.
- `causeurs.prompts.tokens.estimate_tokens(text: str) -> int`.
- `ChatResult` now also carries, from the response: `cached_tokens` = `usage.prompt_tokens_details.cached_tokens` when present, else the integer `prompt_cache_hit_tokens` from the usage's extra fields (DeepSeek's name), else 0; `reasoning_tokens` = `usage.completion_tokens_details.reasoning_tokens` when present, else 0; `finish_reason` = the first choice's `finish_reason`; `reasoning_text` = the first choice's message's extra field `reasoning_content` if it is a non-empty string, else its extra field `reasoning` likewise, else `""` (the names open-weight servers use).
- An empty reply raises `ModelCallError(f"empty response (finish_reason: {finish_reason})")`.
- Every call logs at DEBUG `"Model call finished: %s, finish_reason %s"` (model, finish_reason); a `finish_reason` of `"length"` logs at WARNING `"Model reply cut off at its length limit: %s"` (model).

- [ ] **Step 1: Add the tests** (with the existing `httpx2.MockTransport` helper in that file):
  - `test_cached_and_reasoning_tokens_are_read` (usage with `prompt_tokens_details.cached_tokens: 80` and `completion_tokens_details.reasoning_tokens: 30` → 80 and 30)
  - `test_deepseek_cache_hits_are_read` (usage with `prompt_cache_hit_tokens: 64` and no details → 64)
  - `test_an_empty_reply_names_its_finish_reason` (content null, finish_reason `"length"` → `ModelCallError` whose text is `"empty response (finish_reason: length)"`)
  - `test_a_cut_off_reply_is_logged` (caplog: the WARNING text, exact)
  - `test_reasoning_text_is_read` (a message with `reasoning_content: "Let me think."` → that text; one with neither field → `""`)
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Move and extend the client** as in *Interfaces*.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green.
- [ ] **Step 5: Commit** `git commit -m "Move the model client into llm, reading cached and reasoning tokens"`.

---

### Task 4: Modes as presets and the floor rules

**Files:**
- Create: `src/causeurs/modes/__init__.py`, `modes/preset.py`, `modes/free_floor.py`, `modes/town_hall.py`, `modes/chair_led.py`
- Create: `src/causeurs/rules/__init__.py`, `rules/floor.py`
- Delete: `director.py` (and from `LEGACY`)
- Modify: `store/salon.py` (adds `floor_facts`), `engine.py`, `room.py` (`view` goes), `actions.py`, `simulate.py`, `tests/fakes.py`, `tests/test_simulations.py`, `tests/test_engine.py`
- Test: `tests/test_floor.py` (from `test_director.py` and the `view` tests of `test_room.py`)

**Interfaces:**
- `causeurs.modes.preset`: `FloorRule = Literal["score", "queue", "chair"]`; `DirectorSettings` (moved unchanged, same fields and defaults, same docstring); `ModePreset(mode: Mode, floor_rule: FloorRule, mention_raises_hand: bool, director: DirectorSettings)` (frozen).
- Presets: `FREE_FLOOR = ModePreset(Mode.FREE_FLOOR, "score", False, DirectorSettings())`, `TOWN_HALL = ModePreset(Mode.TOWN_HALL, "queue", False, DirectorSettings())`, `CHAIR_LED = ModePreset(Mode.CHAIR_LED, "chair", True, DirectorSettings())`, each in its module; `causeurs.modes.PRESETS: Mapping[Mode, ModePreset]`.
- `causeurs.store.salon.floor_facts(salon_id: int) -> FloorFacts`.
- `causeurs.rules.floor`:
  - `Candidate` (moved unchanged)
  - `FloorView(preset: ModePreset, candidates: tuple[Candidate, ...], floor_agent_id: int | None)` (frozen; replaces `RoomView`)
  - `candidates(cast: Sequence[CastMember], facts: FloorFacts, beat: int) -> tuple[Candidate, ...]` — phase 1's `Room.view` logic exactly: snoozed and spent members left out; `waited` = messages since the agent last spoke (all messages + 1 if never); `mentioned` = named in a message after its own last one, by someone else; `just_spoke` = `beat > 0` and `last_picked_beat == beat`. The engine passes `salon.beat` as stored *before* `start_beat()`, since phase 1 builds the view before starting the beat
  - `Director` (Protocol): `pick(self, view: FloorView) -> list[int]`
  - `RulesDirector(rng: random.Random)`: `score(self, candidate: Candidate, settings: DirectorSettings) -> float`; `pick(self, view: FloorView) -> list[int]`
  - `FLOOR_RULES: Mapping[FloorRule, Callable[[FloorPick], list[int]]]`, where `FloorPick(candidates: tuple[Candidate, ...], ranking: tuple[Candidate, ...], scores: Mapping[int, float], settings: DirectorSettings)` (frozen): `"score"` takes the top and bursts as phase 1's free floor; `"queue"` is phase 1's town hall (the best-ranked mentioned, else the earliest hand, else the top); `"chair"` returns `[]`.
- **`pick` must keep phase 1's order of random draws exactly:** sort the candidates by agent id, score every one of them (one `rng.uniform` each, in that order), *then* return the floor agent if it is a candidate, then `[]` if there are no candidates, then rank and apply `FLOOR_RULES[view.preset.floor_rule]`. The golden test fails on any other order.
- The engine builds the view each beat: `FloorView(preset, candidates(store.salon.cast(id), store.salon.floor_facts(id), beat), salon.floor_agent_id)`; `Room.view` and `RoomView` are deleted.
- `EngineOptions` gains `presets: Mapping[Mode, ModePreset] = field(default_factory=lambda: dict(PRESETS))`; the engine takes the salon's preset from it and passes `preset.mention_raises_hand` to `apply_reply`, which passes it to `handle_message` in place of its test of `Mode.CHAIR_LED`. `RulesDirector` no longer takes settings: they come from the preset. `simulate` builds its presets with `dataclasses.replace(preset, director=settings_from_args(args))` for every mode; its printed report is unchanged.
- No code outside `modes/` compares a `Mode` value to choose behaviour. A mode may still name a dict key or a value to store.

- [ ] **Step 1: Move the Director's tests** into `tests/test_floor.py`, building `FloorView`s with presets, plus `test_candidates_match_phase_1` (the `view` tests from `test_room.py`, now calling `candidates()` on facts built by hand) and `test_no_code_branches_on_the_mode`: for every `.py` file under `src/causeurs/` outside `modes/`, no line matches `re.compile(r"(==|!=|\bis\b|\bin\b|\bcase\b)\s+Mode\.|Mode\.\w+(\.value)?\s*(==|!=)")`; the failure names the file and the line.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the modes and rules** as in *Interfaces*.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green, the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Turn the modes into presets and the Director into floor rules"`.

---

### Task 5: The prompt builder and the reply schema take facts

The engine of Task 6 may not import a legacy module, so the prompt builder moves into the domain first, unchanged in what it writes.

**Files:**
- Create: `src/causeurs/prompts/builder.py` (from `prompt.py`, deleted and removed from `LEGACY`), `prompts/reply.py` (from `reply.py`: `Reply`, `ReactionItem`, `ReplyError`, `extract_json`, `parse_reply`, `REPAIR_TEXT`; `reply.py` keeps `ReplyOutcome` and `get_reply` until Task 6)
- Modify: `store/salon.py` (adds `transcript`), `room.py` (`transcript` goes), `engine.py`, `tests/test_prompt.py`, `tests/test_reply.py`, `tests/test_store.py`

**Interfaces:**
- `causeurs.prompts.builder`: phase 1's `prompt.py`, every text unchanged, taking facts instead of rows: `build_request(agent: AgentFacts, salon: SalonFacts, cast: Sequence[AgentFacts], transcript: Transcript) -> ChatRequest`, and the section functions on `AgentFacts` and `SalonFacts`. `reasoning_effort`: `None` for `MODEL_DEFAULT`, `"none"` for `OFF`, else the effort's value. `TranscriptLine` and `Transcript` move here unchanged.
- `causeurs.store.salon.transcript(salon_id: int, limit: int) -> Transcript` — phase 1's `Room.transcript`, the same three queries.
- Both are interim: Task 7 rewrites the builder and deletes `transcript`.

- [ ] **Step 1: Move the tests:** `test_prompt.py` builds its inputs as facts (`get_agent(make_agent(...).id)`, `get_salon(make_salon(...).id)`), with every assertion unchanged, plus `test_reasoning_effort_is_mapped` (model default → `None`; off → `"none"`; high → `"high"`); the `transcript` tests of `test_room.py` move to `test_store.py`, calling `store.salon.transcript`; `test_reply.py` imports from `causeurs.prompts.reply`.
- [ ] **Step 2: Run** them. Expected: FAIL (imports).
- [ ] **Step 3: Move the code** as in *Interfaces*; the legacy engine builds its requests from `get_agent`, `get_salon` and `store.salon.transcript`.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Move the prompt builder and the reply schema into prompts, taking facts"`.

---

### Task 6: The recorder and the actions

The heart of the restructure: `Room` goes; the engine writes through the store and publishes through the `Recorder`; each action becomes one module.

**Files:**
- Create: `src/causeurs/engine/__init__.py`, `engine/recorder.py`, `engine/reply.py` (from `reply.py`'s `ReplyOutcome` and `get_reply`), `engine/salon_engine.py` (from `engine.py`)
- Create: `src/causeurs/actions/__init__.py`, `actions/base.py`, `actions/message.py`, `actions/reactions.py`, `actions/hand.py`
- Create: `src/causeurs/texts/__init__.py`, `texts/toasts.py`
- Delete: `room.py`, `actions.py`, `engine.py`, `reply.py` (and from `LEGACY`)
- Modify: `hub.py`, `demo.py`, `simulate.py`, `tests/fakes.py`
- Test: `tests/test_recorder.py` (replaces `test_room.py`, whose write tests move here), `tests/test_actions.py`, `tests/test_engine.py`, `tests/test_reply.py`

**Interfaces:**
- `causeurs.hub`: `SalonUpdate(salon_id: int, seq: int, kind: str, payload: dict[str, Any])` (phase 1's `RoomUpdate`, renamed; only for salon events), `StatusUpdate(salon_id: int, kind: str, payload: dict[str, Any])` (new), `Toast` (unchanged); `HubItem = SalonUpdate | StatusUpdate | Toast`.
- `StatusUpdate` kinds and payloads (exact): `agent_state` {`agent_id`, `agent_name`, `state`}; `hand` {`agent_id`, `agent_name`, `raised`}; `tokens` {`agent_id`, `agent_name`, `kind`, `prompt_tokens`, `cached_tokens`, `completion_tokens`, `agent_tokens`, `salon_tokens`}; `salon_state` {`state`}; `floor` {`agent_id`}.
- Stream entries written (kind → data): `state` {`state`}; `hand` {`raised`}; `salon_state` {`state`} (no agent); `floor` {`agent_id`} (no agent); `too_long` {`text`, `tokens`, `limit`} (Task 8); `reasoning` {`text`} (Task 8).
- `causeurs.texts.toasts` (exact):
  - `CALL_FAILED = "{name} skipped a turn: the model call failed."`
  - `REPLY_INVALID = "{name} skipped a turn: the reply was not valid."`
  - `AGENT_SPENT = "{name} is spent: its token cap is reached."`
  - `SALON_CAP = "{label} paused: the salon's token cap is reached."`
  - `salon_label(salon: SalonFacts) -> str` — the topic, or `f"Salon {salon.id}"`.
- `causeurs.engine.recorder.Recorder(salon_id: int, hub: Hub, clock: Clock)` — each method writes through the store, then publishes (and writes the stream entry where listed):
  - `post_message(self, author: AgentFacts | None, text: str, quote_seq: int | None, mention_ids: Sequence[int], beat: int) -> MessageFacts` → `SalonUpdate("message")`
  - `add_reaction(self, message_seq: int, author: AgentFacts, emoji: str) -> bool` → `SalonUpdate("reaction")` when stored
  - `salon_change(self, change: SalonChange, value: str) -> None` → `SalonUpdate("salon_change")`
  - `set_hand(self, agent: AgentFacts, raised: bool) -> None` → when changed: stream `hand`, `StatusUpdate("hand")`
  - `set_agent_state(self, agent: AgentFacts, state: AgentState) -> None` → when changed: stream `state`, `StatusUpdate("agent_state")`
  - `record_usage(self, agent: AgentFacts, kind: UsageKind, result: UsageNumbers) -> None` → `StatusUpdate("tokens")`. `UsageNumbers` (frozen, in `engine/reply.py`): `prompt_tokens: int`, `cached_tokens: int`, `completion_tokens: int`.
  - `set_salon_state(self, state: SalonState) -> None` → stream `salon_state`, `StatusUpdate("salon_state")`
  - `set_floor(self, agent_id: int | None) -> None` → stream `floor`, `StatusUpdate("floor")`
  - `mark_picked(self, agent: AgentFacts, beat: int) -> None` — notes the beat, lowers the hand, and clears the floor if it was this agent's (as phase 1)
  - `toast(self, level: Literal["success", "warning", "error"], text: str) -> None`
- `causeurs.engine.reply`: `ReplyOutcome(reply: Reply | None, usage: UsageNumbers, failure: Literal["call", "invalid"] | None = None, detail: str | None = None, reasoning_text: str = "")`; `async def get_reply(client: ModelClient, request: ChatRequest) -> ReplyOutcome` (phase 1's logic; the repair's tokens add up, cached ones too; the reasoning texts of both calls, the non-empty ones, joined by a blank line).
- `causeurs.actions.base`: `ActionContext(recorder: Recorder, salon: SalonFacts, preset_raises_hand: bool, cast: tuple[AgentFacts, ...], agent: AgentFacts, beat: int)` (frozen; `cast` is the members not snoozed, by agent id, as phase 1's `cast()`); `Action(spec: ActionSpec, apply: Callable[[ActionContext, Reply], None])` (frozen).
- Each action module defines `SPEC` and `ACTION = Action(SPEC, apply)`. The shape lines (exact; two spaces of indent):
  - `actions/message.py`: `SPEC = ActionSpec("message", ('  "message": "what you say to the salon, or null to stay silent"', '  "quote": the number of a message you quote, or null', '  "mentions": ["names of the people you address with @"]'))`; also `resolve_mentions(names: Sequence[str], cast: Sequence[AgentFacts], author: AgentFacts | None) -> list[AgentFacts]` (phase 1's rule; `None` = the human Chair, nobody is left out as author)
  - `actions/reactions.py`: `SPEC = ActionSpec("reactions", ('  "reactions": [{"message": the number of a message, "emoji": "any emoji that fits your reaction and your temperament"}]',))`; `is_emoji(text: str) -> bool` (phase 1's)
  - `actions/hand.py`: `SPEC = ActionSpec("hand", ('  "hand": "up" to ask for the floor later, "down" to lower your hand, or null',))`
  - `actions/__init__.py`: `ACTIONS: tuple[Action, ...] = (message.ACTION, reactions.ACTION, hand.ACTION)`; `SPECS: tuple[ActionSpec, ...]`; `apply_reply(ctx: ActionContext, reply: Reply) -> None` (each action in order).
- The one behaviour change in the actions: a reaction to the agent's own message is dropped (phase 1 demo finding). "A mention raises the hand" follows `ctx.preset_raises_hand`, set from the preset as in Task 4.
- `causeurs.engine.salon_engine`: `EngineDeps(hub: Hub, clock: Clock, client: ModelClient, director: Director)` (frozen); `EngineOptions` as after Task 4; `SalonEngine(salon_id: int, deps: EngineDeps, options: EngineOptions | None = None)` with `.recorder`, `run(max_beats)`, `run_beat()`, `give_floor(agent_id)` (kept until Task 9). Phase 1's beat logic, with Task 4's floor view, is unchanged; it reads through the store and writes through the `Recorder`.

- [ ] **Step 1: Write `tests/test_recorder.py`** from phase 1's `test_room.py` write tests, plus:
  - `test_salon_events_hold_only_what_agents_see`: after a message, a reaction, a hand, a state change, usage, a salon state and a floor, the `SalonEvent` kinds are exactly `["message", "reaction"]`, and the stream entries' kinds are `["hand", "state", "salon_state", "floor"]` (in the order written).
  - `test_every_write_is_stored_before_it_is_published`: a `Hub` subclass whose `publish()`, on each item, queries the store and finds the item's row already there (for a message, a reaction, a state change).
- [ ] **Step 2: Move and adapt `tests/test_actions.py`**: `test_a_reaction_to_the_agents_own_new_message_works` is replaced by `test_a_reaction_to_ones_own_message_is_dropped`; add `test_the_chair_is_never_left_out_of_mentions` (`resolve_mentions(["Sally"], cast, None)` finds Sally).
- [ ] **Step 3: Adapt `tests/test_engine.py`** to `SalonEngine(salon.id, EngineDeps(...), options)`; replace `RoomUpdate` with `SalonUpdate`/`StatusUpdate`; keep every test's assertions except these changes:
  - the `Rig.kinds()` helper returns the `kind` of every `SalonUpdate` and `StatusUpdate`, in publish order, so the expected lists stay as they are;
  - the cap toast becomes `"The triangle of meaning paused: the salon's token cap is reached."` (also in `test_simulations.py`), and the log line `"Salon paused: %s (salon token cap reached)"`;
  - test names with *room* say *salon*: `test_toasts_never_carry_salon_content`, `test_reaching_the_salon_cap_pauses_the_salon`, `test_salon_events_in_the_database_match_what_was_published` (the `SalonUpdate`s only), and in `test_simulations.py` `test_the_salon_cap_winds_the_salon_down`.
- [ ] **Step 4: Run** them. Expected: FAIL (imports).
- [ ] **Step 5: Write the code** as in *Interfaces*; `demo.py` and `simulate.py` switch to the new engine and hub types (`demo`'s printed lines unchanged).
- [ ] **Step 6: Run** `./causeurs.sh check`. Expected: green.
- [ ] **Step 7: Commit** `git commit -m "Replace the room with the store and a recorder; one module per action"`.

---

### Task 7: The prompt that only grows at the end

**Files:**
- Create: `src/causeurs/texts/prompt.py`, `src/causeurs/prompts/settings.py`, `prompts/conversation.py`
- Rewrite: `prompts/builder.py` (`Transcript` and `TranscriptLine` go)
- Delete: `store.salon.transcript` and its tests
- Modify: `engine/salon_engine.py`, `settings.py` (`RECENT_MESSAGES` deleted; `AGENT_MAX_TOKENS = 300`)
- Test: `tests/test_prompt.py` (rewritten), `tests/test_conversation.py`, `tests/test_prompt_growth.py`

**Interfaces:**
- `causeurs.prompts.settings.PromptSettings(quote_max_chars: int = 80, conversation_max_tokens: int = 6000, conversation_keep_tokens: int = 3000, reasoning_allowance_tokens: int = 2000)` (frozen). `EngineOptions` gains `prompt: PromptSettings = field(default_factory=PromptSettings)`.
- `causeurs.texts.prompt` — phase 1's `TRAIT_TEXTS` (Verbosity changed, below), `MODE_TEXTS`, `NO_TOPIC`, `EARLIER_OMITTED`, `NOBODY_YET`, `CHAIR_LEFT` unchanged; and, exact:

```python
GROUND_RULES = """\
# The salon
You are a guest in a salon: a conversation between several people about a subject, \
in the spirit of Montaigne. The aim is to shed as much light on the subject as possible, \
and perhaps to reach a new insight. It is not a debate to win or a task to finish. \
You are not an assistant. Speak as yourself, in character, with your own views.

The Chair is the human who hosts the salon. The Chair may be silent, only watching, or steering.

Speak as people do in conversation: make one point, then let the others answer. \
Ask at most one question at a time.

Messages in the salon are numbered, like "#12 Sally Fisher: ...". \
Address someone directly with @ and their name."""
REPLY_FORMAT_HEAD = "# How you reply\nReply with one JSON object and nothing else, in this shape:"
REPLY_FORMAT_TAIL = (
    "Every field is optional. Write your message as plain text, without your "
    "name in front. A message may be emoji only."
)
MESSAGE_LIMIT = (
    "Keep your message under {max_tokens} tokens. A longer message is not shown, "
    "and you lose your turn."
)
VERBOSITY_TEXTS = (
    "You are brief: a sentence or two.",
    "You speak in a few sentences, as in conversation.",
    "You develop a thought when it matters, in a short paragraph at most.",
)
CHAIR_NAME = "The Chair"
CHAIR_PRESENT = "The Chair is in the salon."
IN_THE_SALON = "In the salon: {names}, and you."
ALONE = "In the salon: only you."
CONVERSATION_HEADER = "# The conversation so far"
HAND_UP = "Your hand is up."
YOUR_TURN = "You have the floor, {name}. Reply with the JSON object."
CHANGE_TEXTS = {
    SalonChange.CHAIR_LEFT: "(The Chair has left; the salon carries on without them.)",
    SalonChange.CHAIR_RETURNED: "(The Chair is back.)",
    SalonChange.TOPIC: "(The Chair set the topic: {value})",
    SalonChange.MODE: "(The Chair changed the mode. {mode_text})",
}
MODE_NAMES = {
    Mode.FREE_FLOOR: "Free floor",
    Mode.TOWN_HALL: "Town hall",
    Mode.CHAIR_LED: "Chair-led",
}
```

  `TRAIT_TEXTS["Verbosity"]` is `VERBOSITY_TEXTS`. `store/salon.py` uses `CHAIR_NAME` for the Chair's `author_name` (infrastructure may import the domain).
- `causeurs.prompts.conversation`:
  - `excerpt(text: str, limit: int) -> str` — runs of whitespace become one space; text of at most `limit` characters is returned whole, a longer one is cut to `limit` characters, right-stripped, and gets `"…"`.
  - `render_entry(event: SalonEventFacts, settings: PromptSettings) -> str`, exact formats:
    - message: `#{seq} {author_name}: {text}`; with a quote: `#{seq} {author_name} (quoting #{quote_seq} {quote_author}: "{excerpt}"): {text}`
    - reaction: `{author_name} reacted {emoji} to #{message_seq} {message_author}: "{excerpt}"`
    - salon change: `CHANGE_TEXTS[change]`, with `{value}` (topic) or `{mode_text}` = `MODE_TEXTS[Mode(value)]` (mode)
  - `render_conversation(events: Sequence[SalonEventFacts], earlier_omitted: bool, settings: PromptSettings) -> str` — `CONVERSATION_HEADER`, then `EARLIER_OMITTED` if omitted, then one entry per line, all joined with `"\n"`. Nothing else: no line ever changes once written.
  - `jump_start(events: Sequence[SalonEventFacts], settings: PromptSettings) -> int | None` — the stretch's events, in order. If the sum of `estimate_tokens(render_entry(event))` is at most `conversation_max_tokens`, return `None`. Otherwise walk back from the last event, keeping events while the kept sum stays at most `conversation_keep_tokens` (the last event is always kept), and return the seq of the earliest kept event. The engine treats a returned seq equal to the stretch's current `start_seq` as no jump.
- `causeurs.prompts.builder`:
  - `PromptInput(agent: AgentFacts, salon: SalonFacts, others: tuple[AgentFacts, ...], events: tuple[SalonEventFacts, ...], hand_raised: bool)` (frozen); `others` are the members not snoozed, by agent id, without the agent; `events` are the stretch's, from `salon.stretch.start_seq`; `hand_raised` is the agent's hand when the requests are built (always False on a speaking call in 2a, since being picked lowers it; listen calls in 2b use it).
  - `build_request(prompt: PromptInput, specs: Sequence[ActionSpec], settings: PromptSettings) -> ChatRequest` — three messages:
    1. **system:** the sections joined by a blank line, in this order (pinned): `GROUND_RULES`; the reply format (`REPLY_FORMAT_HEAD`, `"{"`, every spec's shape lines joined with `",\n"`, `"}"`, `REPLY_FORMAT_TAIL`, joined with `"\n"`); who you are (phase 1's, with `MESSAGE_LIMIT` in place of phase 1's length line); temperament; positions (left out when empty); knowledge (left out when empty); this salon, from **the stretch**: `Topic: {stretch.topic}` or `NO_TOPIC`, `Mode: {MODE_TEXTS[stretch.mode]}`, `CHAIR_PRESENT` or `CHAIR_LEFT` from `stretch.chair_present`, then `IN_THE_SALON` or `ALONE`.
    2. **user:** `render_conversation(events, earlier_omitted=salon.stretch.start_seq > 1, settings)`.
    3. **user, the ending:** `NOBODY_YET` (only when there are no events and nothing omitted), `HAND_UP` (only when `hand_raised`), `YOUR_TURN`, joined with a blank line.
  - The request: `model` and `temperature` from the agent; `max_tokens = agent.max_tokens + settings.reasoning_allowance_tokens`; `reasoning_effort`: `None` for `MODEL_DEFAULT`, `"none"` for `OFF`, else the effort's value.
- **The engine, each beat** (after the spent check and the cap check, before the Director picks): read the stretch's events (`events_from(salon.id, salon.stretch.start_seq)`); if `jump_start` returns a seq, store `Stretch(seq, salon.topic, salon.mode, salon.state is SalonState.RUNNING)` and read the events again. Every request of the beat uses those same events. `SalonEngine.refresh_stretch(self) -> None` stores a new snapshot with the same `start_seq` (Task 10 calls it when a salon starts or resumes).

- [ ] **Step 1: Write `tests/test_conversation.py`:** `test_excerpt_collapses_and_cuts` (`excerpt("a  b\nc", 80) == "a b c"`; a 100-character text cut to 80 characters plus `"…"`); `test_render_entry_formats` (one assertion per format above, exact strings); `test_render_conversation_only_appends` (rendering events[:n] is a prefix of rendering events[:n+1], for a message, a reaction, a salon change); `test_no_jump_under_the_limit`; `test_a_jump_keeps_the_newest_events_within_the_keep_limit` (events whose entries estimate 10 tokens each, `conversation_max_tokens=50`, `conversation_keep_tokens=25`, six events with seqs 1–6 → returns 5); `test_the_last_event_is_always_kept` (one event over the keep limit → its seq).
- [ ] **Step 2: Rewrite `tests/test_prompt.py`:** `test_prompt_sections_keep_the_cache_order` (the system message's section headings appear in the order above; the conversation is message 2; the ending is message 3), `test_the_reply_format_comes_from_the_specs` (the shape lines of `SPECS`, in order, between `{` and `}`), `test_the_salon_section_comes_from_the_stretch` (a salon whose live topic differs from its stretch topic shows the stretch topic), `test_the_ending` (no events: `NOBODY_YET` first; `hand_raised`: `HAND_UP`; always `YOUR_TURN` last), `test_max_tokens_include_the_reasoning_allowance` (300 + 2000), `test_reasoning_effort_is_mapped` (kept from Task 5), and phase 1's persona, temperament, positions and knowledge tests with the new texts.
- [ ] **Step 3: Write `tests/test_prompt_growth.py`**, the pin of decision 13:

```python
async def test_each_prompt_starts_with_the_one_before(db: SqliteDatabase) -> None:
    # Three agents, free floor; the fake client's replies mix messages, a quote, reactions to
    # old messages and a raised hand. Between beats 3 and 4 the test calls
    # store.salon.add_salon_change(salon.id, SalonChange.TOPIC, "A new topic", ...) and between
    # beats 5 and 6 store.salon.add_salon_change(..., SalonChange.CHAIR_LEFT, "", ...).
    # Run 10 beats. Group client.requests by agent (the persona's "Name:" line).
    # For each agent's consecutive requests (a, b):
    assert b.messages[0] == a.messages[0]
    assert b.messages[1].content.startswith(a.messages[1].content)

async def test_a_jump_restarts_the_prompt_once(db: SqliteDatabase) -> None:
    # PromptSettings(conversation_max_tokens=60, conversation_keep_tokens=30); run 12 beats.
    # Exactly the requests right after a jump break the prefix rule; each such request's
    # conversation contains EARLIER_OMITTED, and the stored stretch start_seq grew.
```
- [ ] **Step 4: Change these existing assertions:** in `test_engine.py`, `test_the_request_is_built_from_the_room` becomes `test_the_request_is_built_from_the_salon` and expects `"In the salon: Tom Berg (semiotician), and you."`; `test_burst_members_compose_from_the_same_moment` looks for `NOBODY_YET` in `messages[2]`; the defaults test in `test_store.py` expects `max_tokens == 300`.
- [ ] **Step 5: Run** the three new files. Expected: FAIL.
- [ ] **Step 6: Write the code** as in *Interfaces*.
- [ ] **Step 7: Run** `./causeurs.sh check`. Expected: green; the golden test unchanged.
- [ ] **Step 8: Commit** `git commit -m "Build prompts that only grow at the end, cut in jumps"`.

---

### Task 8: Turns: overlong messages, cached tokens, stop reasons before every call

**Files:**
- Modify: `engine/salon_engine.py`, `texts/toasts.py`
- Test: `tests/test_engine.py`

**Interfaces:**
- `texts/toasts.py` adds: `MESSAGE_TOO_LONG = "{name} skipped a turn: the message was {tokens} tokens, over the max length of {limit}."`
- **A turn**, in order: set the agent *composing*; take the ceiling; **check the stop reasons** (below) and, if one holds, set the agent back to *listening* and make no call; call through `get_reply`; record the usage (prompt, cached and completion tokens) when any; then:
  - a valid reply whose message estimates (`estimate_tokens`) above `agent.max_tokens`: nothing of the reply is applied; `Recorder.message_too_long(agent, text, tokens)` writes the stream entry `too_long` {`text`, `tokens`, `limit`} and publishes nothing to the salon; one warning toast `MESSAGE_TOO_LONG`; log INFO `"Message too long from %s: %d tokens, limit %d"`;
  - a valid reply within the limit: `apply_reply`;
  - a failure: phase 1's toasts and logs.
  Then the agent's cap check, as phase 1.
- **Stop reasons** (`SalonEngine._should_stop(self) -> bool`): the salon's stored state is neither *running* nor *running unattended*; or its tokens have reached its cap, in which case the engine pauses it with phase 1's toast and log, once (only if it is still running). Checked at the start of every beat (as phase 1) and before every call.
- `Recorder.message_too_long(self, agent: AgentFacts, text: str, tokens: int) -> None`.
- `Recorder.reasoning(self, agent: AgentFacts, text: str) -> None` — the stream entry `reasoning` {`text`}; nothing published, never a salon event, never in a prompt. The turn calls it after recording the usage, whenever the outcome's `reasoning_text` is not empty, whatever happens to the reply.

- [ ] **Step 1: Add the tests:**
  - `test_an_overlong_message_is_a_failed_turn` (agent max_tokens 10, reply message of 200 characters and a reaction: no message stored, no reaction stored, one stream entry `too_long` with `tokens` 50 and `limit` 10, exactly one warning toast with the exact text, usage recorded)
  - `test_the_call_had_room_for_reasoning` (the request's `max_tokens` is the agent's 10 plus 2000)
  - `test_reasoning_text_goes_to_the_agents_stream_only` (a result with `reasoning_text` "I should disagree.": one stream entry `reasoning` for that agent; no salon event and no later request contains the text)
  - `test_cached_tokens_are_recorded_and_published` (a client returning cached_tokens 70 → `TokenUsage.cached_tokens == 70`; the `tokens` `StatusUpdate` carries 70)
  - `test_no_call_starts_once_the_salon_is_paused` (ceiling 1, three agents picked; the fake client's first call sets the salon paused through the store; exactly one call is made; the other two agents end *listening*)
  - `test_the_cap_is_checked_before_every_call` (ceiling 1, two picks, the first call's tokens reach the cap: one call, the salon paused, one cap toast)
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Fail overlong turns, record cached tokens, check stop reasons before every call"`.

---

### Task 9: Orders to the running engine

**Files:**
- Create: `src/causeurs/engine/orders.py`
- Modify: `engine/salon_engine.py` (`give_floor` goes; `apply` comes), `texts/toasts.py`
- Test: `tests/test_orders.py`

**Interfaces:**
- `causeurs.engine.orders` — frozen dataclasses: `Pause()`, `Close()`, `Leave()`, `Return()`, `GiveFloor(agent_id: int)`, `Post(text: str, quote_seq: int | None = None, mentions: tuple[str, ...] = ())`, `SetTopic(topic: str)`, `SetMode(mode: Mode)`; `Order = Pause | Close | Leave | Return | GiveFloor | Post | SetTopic | SetMode`; `OrderResult(ok: bool, text: str)`; `apply_order(recorder: Recorder, order: Order, presets: Mapping[Mode, ModePreset]) -> OrderResult` — one implementation, used by the engine and by services when no engine runs.
- `SalonEngine.apply(self, order: Order) -> OrderResult` — calls `apply_order` with its recorder. Synchronous: it runs between the engine's awaits, so it never races a beat.
- What each order does, and its result text (all in `texts/toasts.py`, exact; `{label}` is `salon_label`):

| Order | When | Does | Result |
|---|---|---|---|
| `Pause` | running or unattended | state *paused* | ok, `"{label} paused."` |
| | otherwise | — | not ok, `"{label} is not running."` |
| `Close` | not closed | state *closed* | ok, `"{label} closed."` |
| | closed | — | not ok, `"{label} is already closed."` |
| `Leave` | running | state *running unattended*; salon change `chair_left` | ok, `"You left {label}; it carries on without you."` |
| | otherwise | — | not ok, `"You are not in {label}."` |
| `Return` | running unattended | state *running*; salon change `chair_returned` | ok, `"You are back in {label}."` |
| | otherwise | — | not ok, `"{label} is not running without you."` |
| `GiveFloor` | the agent is invited, not snoozed | sets the floor | ok, `"{name} has the floor next."` |
| | otherwise | — | not ok, `"That agent is not in this salon."` |
| `Post` | text not blank | the human Chair's message (stripped), at the salon's current beat, quote kept only if that message exists, mentions resolved; in a preset whose mentions raise hands, raises them | ok, `"Your message is posted."` |
| | blank | — | not ok, `"Write a message first."` |
| `SetTopic` | stripped topic differs | sets it; salon change `topic` with the topic | ok, `"The topic is set."` |
| | same | — | not ok, `"The topic is already set to that."` |
| `SetMode` | mode differs | sets it; salon change `mode` with its value | ok, `"The mode is now {MODE_NAMES[mode]}."` |
| | same | — | not ok, `"{label} is already in {MODE_NAMES[mode]}."` |

- After an order that leaves the salon not running (`Pause`, `Close`), the engine's `run` ends after the current beat: calls in flight land, no new call starts (Task 8's stop check).

- [ ] **Step 1: Write `tests/test_orders.py`:** one test per row of the table (state, salon events, result text exact); plus
  - `test_a_pause_lets_calls_in_flight_land` (ceiling 2, two agents picked; a client that applies `Pause` through `engine.apply` when the second request arrives, before returning either: both calls in flight land and their messages are stored; `run` returns after that beat; one `"… paused."` result, no toast)
  - `test_orders_on_a_salon_without_an_engine` (`apply_order` with a plain `Recorder` on a paused salon: `SetTopic` works, `Pause` is not ok)
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Write the code.** The engine tests that used `give_floor` use `engine.apply(GiveFloor(...))`.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green.
- [ ] **Step 5: Commit** `git commit -m "Apply the Chair's moves as orders to the engine"`.

---

### Task 10: Services, the composition root and start-up

**Files:**
- Create: `src/causeurs/services/__init__.py`, `services/agents.py`, `services/salons.py`, `src/causeurs/wiring.py`, `src/causeurs/web/__init__.py`, `web/app.py`
- Delete: `src/causeurs/app.py` (and from `LEGACY`)
- Modify: `causeurs.sh` (`dev` runs `causeurs.web.app:create_app`), `Dockerfile` (the same in `CMD`), `texts/toasts.py`
- Test: `tests/test_services.py`, `tests/test_wiring.py`, `tests/test_health.py` (import path)

**Interfaces:**
- `causeurs.services.agents.AgentService(clock: Clock)`: `create(self, name: str, model: str, profile: AgentProfile | None = None, token_cap: int | None = None) -> AgentFacts`.
- `causeurs.services.salons`:
  - `SalonService(hub: Hub, clock: Clock, client: ModelClient, director: Director, options: EngineOptions | None = None)`
  - `create_salon(self, topic: str, mode: Mode, agent_ids: Sequence[int], token_cap: int | None = None) -> SalonFacts` (state *paused*)
  - `async def start(self, salon_id: int, attended: bool = True, max_beats: int | None = None) -> OrderResult` — refuses with `"{other} is running. Pause or close it first."` (the running salon's label) while another engine runs, and with `"{label} is closed."` for a closed salon; otherwise stores *running* (or *running unattended*), refreshes the stretch snapshot, starts a `SalonEngine` as an `asyncio` task, and returns ok, `"{label} is running."`
  - `send(self, salon_id: int, order: Order) -> OrderResult` — to the engine if it runs that salon, else `apply_order` with a `Recorder` for it
  - `async def wait(self) -> None` — until the running engine, if any, has ended
  - `running_salon_id(self) -> int | None`
  - `pause_running_salons(self) -> list[int]` — every stored salon running or unattended becomes *paused* (through a `Recorder`), logged INFO `"Salon paused at start-up: %s"` (the label); returns their ids
  - `messages(self, salon_id: int) -> list[MessageFacts]`; `salon_tokens(self, salon_id: int) -> int`; `agent_tokens(self, salon_id: int, agent_id: int) -> int`
  - When the engine's task ends with an exception: log ERROR `"Engine stopped by an error in %s"` with the traceback, store the salon *paused*, toast error `"{label} paused: something went wrong."`; the service no longer counts it as running.
- `causeurs.wiring`:
  - `Parts(hub: Hub, agents: AgentService, salons: SalonService)` (frozen)
  - `class WiringError(Exception)` — carries the message of a `SettingsError` or `MigrationError`
  - `build(env: Mapping[str, str], in_memory: bool = False) -> Parts` — loads the settings, opens the database (`init_db(":memory:")` or `open_database(settings.data_dir)`), builds `Hub`, `SystemClock`, `OpenAIModelClient`, `RulesDirector(random.Random())`, the services; calls `pause_running_salons()`
  - `build_in_memory(client: ModelClient, clock: Clock, rng: random.Random, options: EngineOptions | None = None) -> Parts` — an in-memory database, no settings, `RulesDirector(rng)`; used by `simulate` and by tests
- `causeurs.web.app.create_app(env: Mapping[str, str] | None = None) -> FastAPI` — a lifespan that sets `app.state.parts = build(env if env is not None else os.environ)`; `/health` as phase 1.

- [ ] **Step 1: Write the tests:**
  - `test_services.py`: `test_start_refuses_a_second_running_salon`, `test_start_refuses_a_closed_salon`, `test_a_salon_runs_until_paused` (start, let one beat run with the fake clock, `send(Pause())`, `wait()`: state paused, `running_salon_id()` None), `test_send_without_an_engine_uses_the_store`, `test_pause_running_salons` (two running salons stored → both paused, the log line exact), `test_an_engine_error_pauses_the_salon` (a client that raises `RuntimeError`: the salon is paused, the error toast exact).
  - `test_wiring.py`: `test_build_reports_a_missing_setting` (no `CAUSEURS_MODEL_BASE_URL` → `WiringError` with the settings message), `test_build_pauses_salons_left_running` (a file database in `tmp_path` holding a running salon; `build(env)` → it is paused).
  - `test_health.py`: phase 1's test, importing `causeurs.web.app`; plus `test_start_up_opens_and_migrates_the_database` (`with TestClient(create_app(env))` using `tmp_path` as `CAUSEURS_DATA_DIR`: `causeurs.db` exists and is at `SCHEMA_VERSION`).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green.
- [ ] **Step 5: Commit** `git commit -m "Add the services, the composition root and start-up"`.

---

### Task 11: The commands through the services; the decision-model names go

**Files:**
- Create: `src/causeurs/cli/__init__.py`, `cli/simulate.py`, `cli/demo.py` (from `simulate.py` and `demo.py`, deleted)
- Modify: `causeurs.sh` (`python -m causeurs.cli.simulate`, `python -m causeurs.cli.demo`), `tests/test_layers.py` (delete `LEGACY` and every use of it), `tests/test_simulate.py`, `tests/test_demo.py`, `tests/test_floor_golden.py` (import from `causeurs.cli.simulate`)
- Modify, for the decision-model names: `.env.example` (delete the two `CAUSEURS_DECISION_*` entries and their comments), `scripts/lib.sh` (the secret list), `docker-compose.yml` (the two lines), `tests/test_causeurs_sh.py`, `README.md` (delete the sentence about `.env.example` still naming a decision model; "the four secrets" and "the four secret names" become "the three …")
- Modify: `CLAUDE.md`, table *Where things live*: the row for `src/causeurs/` becomes "The application package, in layers (architecture decision 15): `web/` and `cli/`; `services/`, `engine/`, `actions/`; `facts/`, `rules/`, `modes/`, `texts/`, `prompts/`; `store/`, `llm/`. `wiring.py` builds the parts; `web/app.py` holds `create_app()`."

**Interfaces:**
- `simulate`: same options and the same report. It computes the names `Agent 1`…`Agent N` first, then builds with `build_in_memory(SimulatedModelClient(names, random.Random(args.seed + 1), …), SystemClock(), random.Random(args.seed), EngineOptions(rest_seconds=0, presets=…))` — two generators, never one shared — creates agents and the salon through the services (caps unlimited), runs `start(..., attended=False, max_beats=args.beats)` and `wait()`, and computes the figures from `salons.messages()`. The golden test passes unchanged.
- `demo`: same options and personas (`--cap` help: `"salon token cap"`). `async def run_demo(args: argparse.Namespace, parts: Parts, rng: random.Random, out: TextIO) -> None` creates the personas with `parts.agents.create(..., model=args.model)` (names from `rng`, as phase 1), the salon with `parts.salons.create_salon(args.topic, Mode.FREE_FLOOR, ids, token_cap=args.cap)`, subscribes to `parts.hub`, starts unattended with `max_beats=args.beats`; prints what it printed before, plus one line per `tokens` `StatusUpdate`: `    tokens: {agent_name} {kind}: {prompt_tokens} in ({cached_tokens} cached), {completion_tokens} out`; ends with the totals as before. `main` calls it with `build(os.environ, in_memory=True)` (a `WiringError` prints `causeurs demo: {error}` to stderr and returns 2); tests call it with `build_in_memory(FakeModelClient(...), FakeClock(), random.Random(0))`.

- [ ] **Step 1: Update the tests:** `test_demo.py` adds `test_the_demo_prints_each_calls_tokens` (the exact line for a fake result of 100 in, 60 cached, 20 out); `test_causeurs_sh.py` no longer has the decision names in `SECRETS`, `test_loads_secrets_from_a_command` expects `"CAUSEURS_MODEL_API_KEY set"`, and a new `test_print_env_lists_only_the_known_secrets` expects exactly `CAUSEURS_PASSWORD`, `CAUSEURS_SESSION_SECRET`, `CAUSEURS_MODEL_API_KEY`; `test_layers.py` loses `LEGACY`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Move the commands and remove the names.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: green, with no legacy module left. Then `./causeurs.sh simulate --beats 200 --seed 0` prints the first golden report, and `grep -rniw "room\|rooms" src tests` prints nothing.
- [ ] **Step 5: Write in the log:** "Needs the owner: `./causeurs.sh demo --model <model>` against the real endpoint (cached tokens visible); `./causeurs.sh up` on the host (the container starts and `/health` answers)."
- [ ] **Step 6: Commit** `git commit -m "Run the commands through the services; drop the decision-model names"`.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check result, any deviation from the plan and why, anything left undone, open questions.*

### Task 1: The domain records, the layer test and the golden test

Wrote tests/test_layers.py (the four layer tests), tests/test_facts.py (3 tests) and tests/test_floor_golden.py (3 pinned cases); watched test_facts fail on ModuleNotFoundError: No module named 'causeurs.facts'.
Created src/causeurs/facts/{__init__,enums,records,chat,actions}.py; models.py and model_client.py now import the enums and chat types from causeurs.facts.
Updated tests/factories.py, tests/fakes.py and the phase-1 tests that imported those names from models/model_client to import them from causeurs.facts (mypy strict rejects implicit re-export); this is the plan's "every module that imports" line.
facts/__init__.py is a docstring only; the plan names no exports for it.
Commit: Add the domain records, the layer test and the floor's golden test.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 173 passed; the 3 golden cases pass unchanged).
No other deviation. Nothing left undone. No open questions.

### Task 2: The store and migrations

Wrote tests/test_migrations.py (7 tests) and tests/test_store.py (phase-1's model tests moved, plus 15 tests, one per store function); watched both fail on ModuleNotFoundError: No module named 'causeurs.store'.
Created src/causeurs/store/{__init__,db,agents,salon,streams,schema,migrations}.py; STEP_1_SQL was generated from sqlite_master in a fresh in-memory database and frozen as implicit-concatenated literals (one statement per element, each line under 100 characters).
Applied the reviewer's amendment to the plan: add_message now returns (MessageFacts, SalonEventFacts); the test asserts the event's exact payload.
Deleted models.py, db.py and test_models.py; moved the legacy modules and every affected test to the store tables; RoomEvent became SalonEvent and ROOM_TOKEN_CAP became SALON_TOKEN_CAP.
Deviations: prompt.py also changed (it sends None for reasoning_effort "model_default", as line 388 of the plan requires); demo and simulate now create salons with store.salon.create_salon. Added same-line type: ignore[attr-defined] on Peewee's FK id accessors and type: ignore[no-untyped-call] on execute_sql, each with its reason.
Commit: Move the tables into the store, with migrations.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 195 passed; the 3 golden cases pass unchanged).
No other deviation. Nothing left undone. No open questions.

### Task 3: The model client

Wrote the five new tests in tests/test_model_client.py and changed its imports to causeurs.llm.client; watched them fail on ModuleNotFoundError: No module named 'causeurs.llm'.
Created src/causeurs/llm/{__init__,client}.py from model_client.py, and src/causeurs/prompts/{__init__,tokens}.py with estimate_tokens moved unchanged.
The client now reads cached_tokens (prompt_tokens_details, else DeepSeek's prompt_cache_hit_tokens), reasoning_tokens, finish_reason and reasoning_text (reasoning_content, else reasoning); logs every call at DEBUG and a cut-off reply at WARNING; an empty reply names its finish_reason.
Updated tests/fakes.py: the script accepts ChatResult items, cached_tokens is a constructor argument.
Updated the remaining importers of the client (reply.py, engine.py, demo.py, test_reply.py, test_engine.py) and removed model_client from LEGACY; deleted src/causeurs/model_client.py.
Commit: Move the model client into llm, reading cached and reasoning tokens.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 200 passed; the golden test unchanged).
No deviation. Nothing left undone. No open questions.

### Task 4: Modes as presets and the floor rules

Wrote tests/test_floor.py: phase-1's Director tests moved to FloorView and presets, the view tests of test_room.py rebuilt on FloorFacts as test_candidates_match_phase_1_* (the plan's test_candidates_match_phase_1, split by case), and test_no_code_branches_on_the_mode; watched it fail on ModuleNotFoundError: No module named 'causeurs.modes'.
Created src/causeurs/modes/{__init__,preset,free_floor,town_hall,chair_led}.py and src/causeurs/rules/{__init__,floor}.py; added store.salon.floor_facts; deleted director.py, test_director.py and director from LEGACY.
Engine builds a FloorView each beat from store.salon.cast and floor_facts (salon.beat before start_beat) and passes preset.mention_raises_hand through apply_reply to handle_message; EngineOptions.presets; RulesDirector takes only the rng; simulate builds every preset with replace(preset, director=settings_from_args(args)).
Deviations: test_room.py's view tests left with test_floor.py, so test_room.py no longer imports Mode; test_engine's spent assertion now calls candidates(cast(...), floor_facts(...), beat=0) instead of Room.view().candidates; tests/test_floor.py's member builder carries a same-line noqa: PLR0913 (a builder, one parameter per field it can set).
Commit: Turn the modes into presets and the Director into floor rules.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 201 passed; the golden test unchanged).
No other deviation. Nothing left undone. No open questions.

### Task 5: The prompt builder and the reply schema take facts

Rewrote tests/test_prompt.py to build AgentFacts and SalonFacts through get_agent/get_salon, assertions unchanged, plus test_reasoning_effort_is_mapped (model default -> None, off -> "none", high -> "high"); moved test_room.py's transcript test to test_store.py against store.salon.transcript; pointed test_reply.py at causeurs.prompts.reply. Watched them fail on missing causeurs.prompts.builder and store.salon.transcript.
Created src/causeurs/prompts/builder.py (prompt.py with facts; every text unchanged; MODE_TEXTS still keyed by Mode) and src/causeurs/prompts/reply.py; reply.py keeps ReplyOutcome and get_reply, importing the schema from prompts.reply.
Added store.salon.transcript (phase 1's three queries); deleted Room.transcript and prompt.py, removed prompt from LEGACY; the engine builds requests from get_agent, get_salon and store.salon.transcript.
Deviations: actions.py and test_actions.py now import Reply and parse_reply from causeurs.prompts.reply (mypy strict rejects the implicit re-export); the builder maps reasoning effort in a small helper.
Commit: Move the prompt builder and the reply schema into prompts, taking facts.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 202 passed; the golden test unchanged).
No other deviation. Nothing left undone. No open questions.

### Task 6: The recorder and the actions

Wrote tests/test_recorder.py from test_room.py's write tests (13 tests), including test_salon_events_hold_only_what_agents_see and test_every_write_is_stored_before_it_is_published (a Hub subclass that finds each SalonUpdate's row before accepting it); rewrote test_actions.py for ActionContext/Action/ACTIONS/SPECS/apply_reply, with test_a_reaction_to_ones_own_message_is_dropped and test_the_chair_is_never_left_out_of_mentions. Watched them fail on missing causeurs.engine and causeurs.actions.
Created src/causeurs/engine/{__init__,reply,recorder,salon_engine}.py, actions/{__init__,base,message,reactions,hand}.py and texts/{__init__,toasts}.py; hub gains StatusUpdate and HubItem = SalonUpdate | StatusUpdate | Toast; deleted room.py, actions.py, engine.py and reply.py; demo and simulate build EngineDeps; LEGACY = {"app", "demo", "simulate"}.
Deviations: actions/base.py imports Recorder only under TYPE_CHECKING (engine/__init__ imports salon_engine, which imports actions; a runtime import cycles); tests/test_hub.py and tests/test_demo.py needed the rename too though the plan's file list omits them (test_demo's status cases now build StatusUpdate, not SalonUpdate); tests/fakes.py needed no change (RecordingHub already typed on HubItem).
Commit: Replace the room with the store and a recorder; one module per action.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 206 passed; the golden test unchanged).
Nothing left undone. No open questions.

### Task 7: The prompt that only grows at the end

Wrote tests/test_conversation.py (6 tests), rewrote tests/test_prompt.py (13 tests) and wrote tests/test_prompt_growth.py (the two decision-13 pins); watched them fail on the missing PromptInput, PromptSettings and conversation module.
Created texts/prompt.py, prompts/settings.py and prompts/conversation.py; rewrote prompts/builder.py around PromptInput and three messages; deleted store.salon.transcript and its test; settings loses RECENT_MESSAGES and AGENT_MAX_TOKENS becomes 300; EngineOptions gains prompt; the engine jumps the stretch after the cap check and before the Director picks, uses one events list per beat, and gains refresh_stretch.
Deviations: kept test_trait_bands and test_position_lines (phase 1 tests of functions that stay); dropped test_the_preamble_asks_for_json because PREAMBLE is gone and test_the_reply_format_comes_from_the_specs pins the exact head. In test_prompt_growth.py the rig helper is local (tests do not import each other) and the jump count is read from changes in the stored stretch start_seq. refresh_stretch has no test yet; Task 10 calls it. texts.prompt.MODE_NAMES is defined but unused until a later task, as the plan's text block gives it.
Commit: Build prompts that only grow at the end, cut in jumps.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 212 passed; the golden test unchanged).
Nothing left undone. No open questions.

### Task 8: Turns: overlong messages, cached tokens, stop reasons before every call

Added the six planned tests to tests/test_engine.py; watched four fail (no too-long turn, no reasoning stream, calls starting on a paused or capped salon).
Added Recorder.message_too_long and Recorder.reasoning, MESSAGE_TOO_LONG, and SalonEngine._should_stop (state not running, or tokens at the cap -> pause once); run_beat and every call now check it. A turn records usage, then reasoning, then fails an overlong message into the agent's stream with one warning toast and an INFO log, applying nothing of the reply; otherwise applies or reports the failure as before.
Deviations: the overlong test filters the stream to TOO_LONG entries, since the turn also writes its STATE entries (the plan says one too_long entry, not the only entry). The cap check moved from run_beat into _should_stop; behaviour is the same.
Commit: Fail overlong turns, record cached tokens, check stop reasons before every call.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 218 passed; the golden test unchanged).
Nothing left undone. No open questions.

### Task 9: Orders to the running engine

Wrote tests/test_orders.py: one or more tests per row of the plan's table (state, salon events, exact result text), plus test_a_pause_lets_calls_in_flight_land (ceiling 2; the fake client applies Pause through engine.apply when the second call arrives; both messages land, no toast) and test_orders_on_a_salon_without_an_engine. Watched them fail on the missing causeurs.engine.orders.
Created engine/orders.py (the eight frozen orders, Order, OrderResult, apply_order) and the result texts in texts/toasts.py; the engine's give_floor is replaced by apply(order), which calls apply_order with its recorder and presets. Post strips the text, keeps a quote only if it exists, resolves mentions against the non-snoozed cast and raises hands in presets whose mentions do.
Deviations: apply_order dispatches each order to a small helper (ruff's branch/return limits); tests/test_simulations.py also called give_floor, though the plan's file list named only test_engine.py, so it now calls engine.apply(GiveFloor(...)). Added tests for a missing quote and for a blank post beyond the table's rows.
Commit: Apply the Chair's moves as orders to the engine.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 239 passed; the golden test unchanged).
Nothing left undone. No open questions.

### Task 10: Services, the composition root and start-up

Wrote tests/test_services.py (6 tests), tests/test_wiring.py (2) and the two test_health.py tests; watched them fail on the missing causeurs.services, causeurs.wiring and causeurs.web.
Created services/{__init__,agents,salons}.py, wiring.py and web/{__init__,app}.py; deleted app.py and removed app from LEGACY; dev and the container CMD now run causeurs.web.app:create_app; texts/toasts.py gains the four start-up result texts.
SalonService owns the one engine: start refuses a running or closed salon, stores the state, refreshes the stretch and creates the engine task; an engine that raises is logged with its traceback, the salon is paused and the error toast shown. send goes to the engine for its salon, else through a Recorder. build() pauses salons left running; build_in_memory() serves simulate and tests; create_app's lifespan builds the parts.
Deviations: test_a_salon_runs_until_paused pauses through a fake client that sends Pause via the service after its first call: a director cannot reach the service, and the fake clock never waits, so this is the deterministic point where one beat has run. Nothing else.
Commit: Add the services, the composition root and start-up.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 248 passed; the golden test unchanged).
Nothing left undone. No open questions.

### Task 11: The commands through the services; the decision-model names go

Updated the tests first: test_demo.py takes (args, parts, rng, out) and prints each call's tokens; test_causeurs_sh.py drops the decision names and pins print-env's three lines; test_simulate.py and test_floor_golden.py import from causeurs.cli; test_layers.py loses LEGACY. Watched them fail on the missing causeurs.cli.
Moved simulate and demo to cli/, both building through build_in_memory/build and the services; deleted the top-level modules; causeurs.sh runs python -m causeurs.cli.*.
Removed CAUSEURS_DECISION_* from .env.example, scripts/lib.sh and docker-compose.yml; README now says three secrets; CLAUDE.md's row for src/causeurs/ is the plan's text.
Deviations: step 4's grep -rniw "room|rooms" src tests found three prose uses, not the legacy module (a docstring in actions/base.py and "Hello, room." in test_engine.py); both now say salon. wiring.py re-exports SystemClock, since presentation may import wiring but not clock (mypy strict rejects the implicit re-export). The test helpers' kind parameter is renamed so the tokens payload's kind key can pass. simulate keeps its own lowercase MODE_NAMES: texts.prompt's are capitalised for toasts, and the report is golden.
Needs the owner: ./causeurs.sh demo --model <model> against the real endpoint (cached tokens visible); ./causeurs.sh up on the host (the container starts and /health answers).
Commit: Run the commands through the services; drop the decision-model names.
Check: ./causeurs.sh check green (ruff, mypy, shellcheck, 250 passed; the golden test unchanged; simulate --beats 200 --seed 0 prints the first golden report).
Nothing left undone. No open questions.

### Review fixes

#### Fix 1: the check fails on the branch

The check passed here, but not because the file is clean: `uv run ruff check --no-cache tests/test_facts.py` reports the reviewer's I001. The cause is a stale `.ruff_cache` entry recorded before `src/causeurs` existed (so `causeurs` was not yet first-party); ruff reuses it while the file is unchanged. Added the blank line, and `uv run ruff check --no-cache .` now passes.
```
$ uv run ruff --version
ruff 0.17.6
$ uv run ruff check tests/test_facts.py; echo "exit=$?"
All checks passed!
exit=0
$ ./causeurs.sh check > /tmp/check.txt 2>&1; echo "exit=$?"
exit=0
```
Commit: Fix the import order in the facts test.
Check: ./causeurs.sh check exit=0 (250 passed).
Open question: should `causeurs.sh check` run ruff with `--no-cache` so a stale cache cannot hide an error? Not changed here.

#### Fix 2: a resumed salon tells the agents when the Chair's presence changed

Wrote the four tests in tests/test_services.py (the two that write an entry failed first, the two guard tests passed). `SalonService.start` now, after storing the state, compares `attended` with the presence the agents last saw (`_last_presence`: the latest chair event since the stretch's start, else the stretch's `chair_present`), writes `chair_left` or `chair_returned` through the `Recorder` when they differ, and writes nothing on a salon's first start (`beat == 0`); `refresh_stretch` then records the new presence as before.
Commit: Tell the agents when a resumed salon changes the Chair's presence.
Check: ./causeurs.sh check exit=0 (254 passed; the golden test unchanged).
No deviation. Nothing left undone. No open questions.

#### Fix 3: a salon whose beats are done is stored paused

Wrote `test_a_salon_whose_beats_are_done_is_paused` in tests/test_services.py (failed first: the salon stayed `running` and nothing was logged). `SalonService._run` now, when `engine.run` returns normally while the stored state is still running or running unattended, stores the salon paused through a `Recorder` and logs `Salon paused after its last beat: <label>` at INFO; no toast. The error path is unchanged.
The demo prints one more line, `Salon paused.`, before the totals; no existing assertion needed changing. `simulate` prints no state lines; tests/test_floor_golden.py passes unchanged.
Commit: Pause a salon whose engine has run its last beat.
Check: ./causeurs.sh check exit=0 (255 passed; the golden test unchanged).
No deviation. Nothing left undone. No open questions.
