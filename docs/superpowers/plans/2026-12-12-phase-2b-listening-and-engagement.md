# Phase 2b: Listening and Engagement — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. Do the tasks in order, one commit each, on the branch `phase-2b-listening`. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** Every awake member listens to each new message on its own model and reports on it; the Director weighs those reports (engagement, the right of reply, the minority bonus); agents doze and wake by rules; budget errors pause the salon; failed and cut-off calls say why; the data lives in a named volume with an online backup command.

**Architecture:** Listening is one task per agent inside the engine, one call at a time, started when a message lands; the next pick waits until every awake member has heard every message. A priority ceiling lets speaking calls go before listening calls. Listen calls use the agent's speaking prompt with a listen ending, so one cache serves both. Engagement, dozing and waking are pure rules in `rules/engagement.py`; the floor's new bonuses are in `rules/floor.py`. Every new number is a field of a frozen settings object; settings move into the database in phase 2d.

**Tech Stack:** Python 3.11, Peewee 4 with `playhouse.migrate`, `openai`, Pydantic 2, `sqlite3` (online backup), pytest with pytest-asyncio (auto mode). No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 6, 8, 9, 12, 14, 15, 17), `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*What the listeners report*), `docs/roadmap.md` (*Phase 2b*), `CLAUDE.md`. The template and conventions: `docs/superpowers/plans/2026-12-12-phase-2a-new-structure.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly; it uses the `Clock` and `random.Random` it is given. Datetimes are timezone-aware UTC. (`asyncio.sleep(0)` in fakes is fine.)
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`, `playhouse` or `sqlite3`. Imports inside `causeurs` are absolute.
- Write first, then publish. The salon events table holds only `message`, `reaction`, `salon_change`. Reports, dozing, waking and refusals are stream entries and `StatusUpdate`s, never salon events.
- **The golden test** (`tests/test_floor_golden.py`) passes unchanged in every task except Task 11, which re-records it as that task says.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004 checks comparisons). New settings live in `DirectorSettings` (per mode, `modes/preset.py`), `EngagementSettings` (`rules/engagement.py`) or `PromptSettings` (`prompts/settings.py`), with the defaults given here.
- Exact texts (prompt text, toasts, logs, payload keys, enum values, report lines) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`.
- **New table columns are declared at the end of their class, after every existing field, in the order Task 2's migration adds them.** The migration test compares the SQL text of a migrated and a fresh database, and column order is part of it.
- When the plan changes a text, a default or a behaviour that an existing test asserts, the task names the test and its new assertion. **One class of change is allowed without a name, from Task 8 on:** an existing test that fails only because listen calls now happen (more `tokens`, `agent_state` or `report` status updates; listening usage in token totals; a cap reached sooner). Update its expected values to include the listening, keep what it tests, and list every such test in the log with its old and new expectation. Any other change to an existing assertion: stop and log it.

## Settled with the owner (2026-12-12)

- **Phase 2 split further:** 2b listening and engagement (this plan); 2c bursts, interjections, outbursts, Babylon and Montaigne; 2d settings in the database and the built-in agents; 2e the arc and the guard (was 2c). Until 2d, every setting is a field of a frozen settings object.
- **The budget rule is permanent:** HTTP 402, or an error whose text contains "budget" or "credit", ignoring case. A rate limit stays an ordinary failed call. Tests use a LiteLLM-style budget text, OpenRouter's 402 and a 429 rate limit.
- **`listen_max_tokens` = 400,** with the same reasoning allowance (2,000) as every call.
- **A cut-off reply** (`finish_reason` `"length"`) gets its own toast naming the tokens and the reasoning; no repair after it; its tokens are counted. Failed listen calls are warning toasts.
- **Listen calls lower the agent's reasoning:** *off* stays *off*; everything else is sent as *low*.
- **A model that refuses the reasoning field** gets the call retried once without it; the client remembers the model until the app restarts; the engine shows one warning toast and writes a stream entry.
- **Queueing under the ceiling:** speaking calls before listening calls; first come, first served within each; nothing in flight is cut short. One listen call at a time per agent; unheard messages pile up and are heard together. The next pick waits until every awake member has heard every message or failed trying. A failed listen call is not retried: its messages are marked done for that agent, without reports, and stay in its prompt.
- **The listen reply:** `reports` (one set of six per message heard), `reactions`, `hand`. Both reply shapes and the report guide are in the cached system prompt. Choices ignore case; reports on messages not asked about are dropped; a missing report is no report; anything else invalid gets the one repair. No notes until phase 5.
- **Engagement, dozing and waking**, the shape below (Task 9), every number tunable with `simulate`.

**Calls the reviewer made inside those** (the owner may veto in review):

1. Start refused while the running salon's engine still lands its last calls: `"{label} is still finishing its last calls. Try again in a moment."`
2. Motivation and assumptions follow the positions in the system prompt; the goal follows the topic in the salon section; the Chair sets the goal with an order `SetGoal`, seen by agents as a conversation entry.
3. `listen_max_tokens` is in `PromptSettings` (global, not per mode); the engagement and dozing numbers are in `EngagementSettings` (global); the three floor bonuses are in `DirectorSettings` (per mode).
4. The right of reply is `challenge_bonus × (0.5 + contrarianism / 10)`: the full bonus at contrarianism 5, half at 0, one and a half at 10.
5. A message's @-mentions count only for the next pick (the last beat's messages); a message that names *n* agents gives each `mention_bonus / n`.
6. A dozing agent is checked for waking against every message it slept through, from the store, so a Chair's @-mention posted while the salon was paused wakes it when the engine runs again.
7. One migration step (step 2) for the whole phase.
8. `./causeurs.sh backup` runs the backup command inside the container, for convenience; the decision's `docker exec` form works too.
9. A listen call hears at most the newest `listen_max_messages` (5) unheard messages; older ones are skipped, without reports, though they stay in the agent's prompt. Existing salons' members, and agents invited later, start having heard everything already said. Otherwise the first resume after the upgrade would send each member the whole history in one call, far past `listen_max_tokens`.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/store/backup.py` | infrastructure | The online copy of the database |
| `src/causeurs/services/backup.py` | application | `write_backup`, the commands' way to the store |
| `src/causeurs/cli/backup.py` | presentation | `python -m causeurs.cli.backup` |
| `src/causeurs/store/migrations.py` | infrastructure | Step 2; foreign keys off while migrating |
| `src/causeurs/store/salon.py`, `store/agents.py` | infrastructure | New columns, the `Report` table, new queries |
| `src/causeurs/facts/` | domain | New enums and records |
| `src/causeurs/llm/client.py` | infrastructure | Budget errors, causes, cut-offs, refused reasoning |
| `src/causeurs/engine/reply.py` | application | New failures; no repair after a cut-off |
| `src/causeurs/engine/ceiling.py` | application | `PriorityCeiling` |
| `src/causeurs/engine/salon_engine.py` | application | Listening, engagement in the engine |
| `src/causeurs/actions/reports.py` | application | The listen reply's reports |
| `src/causeurs/prompts/` | domain | The listen request, both reply shapes |
| `src/causeurs/rules/engagement.py` | domain | Engagement, dozing, waking, `EngagementSettings` |
| `src/causeurs/rules/floor.py` | domain | Engagement and the bonuses on the floor |
| `src/causeurs/texts/` | domain | Every new text |
| `src/causeurs/cli/simulate.py`, `cli/demo.py` | presentation | Stand-in listeners; the demo shows listening |

## Review Focus

1. **Migrating a database that holds salons, messages and reactions.** Every row survives step 2 and foreign keys are on afterwards (Peewee rebuilds a table to add a NOT NULL column; with foreign keys on, that deletes the child rows). Test in Task 2.
2. **A budget error on two calls in flight.** The salon pauses once, with one toast; no call starts after it. Test in Task 4.
3. **A listener whose calls keep failing.** The next pick never waits forever; a failed call is not retried, and its messages are marked done, with one warning toast. Test in Task 8.
4. **A pause while listen calls wait for the ceiling.** The waiting ones never start; the ones in flight land; the engine ends with no listener left. Test in Task 8.
5. **The Chair @-mentions a dozing agent while the salon is paused.** It wakes when the salon runs again and hears that message. Test in Task 10.

---

### Task 1: The named volume and the backup command

**Files:**
- Create: `src/causeurs/store/backup.py`, `src/causeurs/services/backup.py`, `src/causeurs/cli/backup.py`
- Modify: `src/causeurs/settings.py`, `src/causeurs/wiring.py`, `docker-compose.yml`, `Dockerfile` (the comment above `useradd` only), `causeurs.sh`, `.env.example`, `README.md`
- Test: `tests/test_backup.py`, `tests/test_settings.py`

**Interfaces:**
- `causeurs.settings.data_dir_from(env: Mapping[str, str]) -> Path` — `Path(env["CAUSEURS_DATA_DIR"])` when set and not empty, else `Path("data")`. `load_settings` uses it.
- `causeurs.wiring.data_dir(env: Mapping[str, str]) -> Path` — returns `data_dir_from(env)` (presentation may import `wiring`, not `settings`).
- `causeurs.store.backup.copy_database(path: Path, out: BinaryIO) -> None` — opens `path` read-only (`sqlite3.connect(f"file:{path}?mode=ro", uri=True)`), copies it with `Connection.backup` into `sqlite3.connect(":memory:")`, writes `serialize()` of the copy to `out`, closes both. It never changes the database's content. (When the app is stopped, SQLite may leave empty `-wal` and `-shm` files next to the database after a read-only open; that is harmless, and the README says so.) Raises `FileNotFoundError(str(path))` when `path` does not exist, before opening anything.
- `causeurs.services.backup`: `class BackupError(Exception)`; `write_backup(data_dir: Path, out: BinaryIO) -> None` — copies `data_dir / "causeurs.db"`; a missing file raises `BackupError(f"no database at {path}")`.
- `causeurs.cli.backup.main(argv: Sequence[str] | None = None, out: BinaryIO | None = None, env: Mapping[str, str] | None = None) -> int` — no options; `out` defaults to `sys.stdout.buffer`, `env` to `os.environ`; calls `write_backup(data_dir(env), out)`; returns 0. On `BackupError` prints `causeurs backup: {error}` to stderr and returns 1.
- `docker-compose.yml`: the service's volume line becomes `- causeurs-data:/app/data`; a top-level block `volumes:` / `  causeurs-data:` / `    name: causeurs-data` (so Docker names it exactly that, without the project prefix).
- `Dockerfile`: the comment `# UID 1000 usually matches the host user who owns the mounted data folder.` becomes `# The named volume takes this folder's owner when it is first created.`
- `causeurs.sh`: a new command `backup` (help line `#   backup     write a copy of the container's database to stdout: backup > causeurs.db`, after `logs`; the usage `sed` range grows by one line), running `docker compose exec -T app /app/.venv/bin/python -m causeurs.cli.backup`.
- `.env.example`: the comment above `CAUSEURS_DATA_DIR` becomes `# Only for ./causeurs.sh dev, outside Docker. The container keeps its data in the` / `# Docker volume causeurs-data; ./causeurs.sh backup copies its database.`
- `README.md`: where it describes the data folder, say that the container keeps its data in the named volume `causeurs-data`, and add a short *Backups* section: `./causeurs.sh backup > causeurs-backup.db` (or `docker exec les-causeurs /app/.venv/bin/python -m causeurs.cli.backup`), which copies the database while the app runs. When the app is stopped, the copy may leave empty `causeurs.db-wal` and `causeurs.db-shm` files behind; they are harmless.

- [ ] **Step 1: Write `tests/test_backup.py`** (a file database in `tmp_path`, written with `init_db`; reset with `database.close()` afterwards):
  - `test_the_copy_holds_what_was_written_and_passes_the_integrity_check`: create an agent through `store.agents.create_agent`, keep the connection open (so the row may still be in the WAL), run `copy_database` into a `BytesIO`, write the bytes to `tmp_path / "copy.db"` and open that **file** with `sqlite3` (a copy taken in WAL mode cannot be opened from memory): `PRAGMA integrity_check` returns `ok`; the agent's name is there.
  - `test_the_live_file_is_unchanged`: the size and modification time of `causeurs.db` are the same before and after a copy; no `copy` file appears in the data folder.
  - `test_a_missing_database_fails_and_is_not_created`: `main([], out=BytesIO(), env={"CAUSEURS_DATA_DIR": str(tmp_path)})` returns 1; stderr is `causeurs backup: no database at {tmp_path}/causeurs.db\n`; the file does not exist afterwards.
  - `test_main_writes_the_copy_to_out`: with a database in place, `main` returns 0 and `out` starts with `b"SQLite format 3\x00"`.
- [ ] **Step 2:** In `tests/test_settings.py` add `test_data_dir_defaults_to_data` (`data_dir_from({}) == Path("data")`; `data_dir_from({"CAUSEURS_DATA_DIR": ""}) == Path("data")`; `data_dir_from({"CAUSEURS_DATA_DIR": "/x"}) == Path("/x")`).
- [ ] **Step 3: Run** `uv run pytest tests/test_backup.py tests/test_settings.py -v`. Expected: FAIL (no `causeurs.store.backup`).
- [ ] **Step 4: Write the code** and the file changes as in *Interfaces*.
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 6: Log** "Needs the owner: `./causeurs.sh up` on the host starts with a new, empty database in the volume `causeurs-data` (the old host folder is no longer mounted); `./causeurs.sh backup > /tmp/c.db` writes a copy that opens."
- [ ] **Step 7: Commit** `git commit -m "Keep the container's data in a named volume, with an online backup command"`.

---

### Task 2: Migration step 2: the new columns and the reports table

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `facts/records.py`, `src/causeurs/store/agents.py`, `store/salon.py`, `store/schema.py`, `store/migrations.py`, `tests/factories.py` (only if a new column needs it)
- Test: `tests/test_migrations.py`, `tests/test_store.py`, `tests/test_facts.py`

**Interfaces:**
- `causeurs.facts.enums` (values exact): `AgentState` gains `SHARPENING_EARS = "sharpening_ears"`, `DOZING = "dozing"`; `SalonChange` gains `GOAL = "goal"`; `StreamKind` gains `REPORT = "report"`, `DOZED = "dozed"`, `WOKE = "woke"`, `REASONING_REFUSED = "reasoning_refused"`; new `Stance`: `AGREE = "agree"`, `DISAGREE = "disagree"`, `NEITHER = "neither"`; new `Thread`: `ANSWERS = "answers"`, `FORKS = "forks"`, `REPEATS = "repeats"`, `IGNORES = "ignores"`; new `Tone`: `CALM = "calm"`, `SHARP = "sharp"`, `PERSONAL = "personal"`, `HUMILIATING = "humiliating"`, `THREATENING = "threatening"`.
- `causeurs.facts.records` (new fields at the end, with these defaults):
  - `START_ENGAGEMENT = 5.0` (module constant)
  - `AgentProfile` + `motivation: str = ""`, `assumptions: str = ""`
  - `Stretch` + `goal: str = ""`; `SalonFacts` + `goal: str = ""`
  - `CastMember` + `engagement: float = START_ENGAGEMENT`, `low_streak: int = 0`, `heard_seq: int = 0`
  - `MessageFacts` + `mention_ids: tuple[int, ...] = ()`
  - new `ReportFacts(message_seq: int, agent_id: int, relevance: int, challenged: bool, stance: Stance, thread: Thread, moved: bool, tone: Tone)`
- Columns (each at the end of its class, in this order): `Agent`: `motivation = TextField(default="")`, `assumptions = TextField(default="")`. `Salon`: `goal = TextField(default="")`, `stretch_goal = TextField(default="")`. `Invitation`: `engagement = FloatField(default=START_ENGAGEMENT)`, `low_streak = IntegerField(default=0)`, `heard_seq = IntegerField(default=0)`. `TokenUsage`: `reasoning_tokens = IntegerField(default=0)`.
- New table in `store/salon.py`: `Report(salon = ForeignKeyField(Salon, on_delete="CASCADE"), message_seq = IntegerField(), agent = ForeignKeyField(Agent, on_delete="CASCADE"), relevance = IntegerField(), challenged = BooleanField(), stance = CharField(), thread = CharField(), moved = BooleanField(), tone = CharField(), created_at = UtcDateTimeField())`, `Meta.indexes = ((("salon", "message_seq", "agent"), True),)`; appended to `ALL_TABLES`.
- `causeurs.store.agents`: `create_agent` stores the profile's motivation and assumptions; `agent_facts` reads them.
- `causeurs.store.salon`:
  - `salon_facts` reads `goal` and the stretch's `goal` (`stretch_goal`); `create_salon` stores `stretch_goal=""`; `set_stretch` stores the stretch's goal.
  - `set_goal(salon_id: int, goal: str) -> None`
  - `cast` fills `engagement`, `low_streak`, `heard_seq`
  - `set_engagement(salon_id: int, agent_id: int, engagement: float, low_streak: int) -> None`
  - `set_heard(salon_id: int, agent_id: int, seq: int) -> None`
  - `invite` sets the new invitation's `heard_seq` to the salon's highest message seq (0 when none), so an agent invited later does not hear the past
  - `message_facts` fills `mention_ids` (the message's mentions, by mention id)
  - `messages_after(salon_id: int, seq: int) -> list[MessageFacts]` (seq > `seq`, by seq)
  - `add_report(salon_id: int, report: ReportFacts, now: datetime) -> bool` — False (nothing stored) when that agent already reported on that message
  - `reports(salon_id: int, message_seqs: Collection[int]) -> list[ReportFacts]` (by message seq, then agent id)
  - `NewUsage` + `reasoning_tokens: int = 0`; `record_usage` stores it (not added to the totals)
  - `agent_tokens_by_kind(salon_id: int, agent_id: int) -> dict[UsageKind, int]` — both kinds always present, prompt plus completion tokens, as `agent_tokens`
- `causeurs.store.migrations`: `STEP_2_SQL: tuple[str, ...]` (the `CREATE TABLE` and `CREATE INDEX` statements of `Report`, frozen as text: create `Report` alone in a fresh in-memory database and copy `SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY rowid`, as step 1 was made); `STEPS` gains a second step; `SCHEMA_VERSION` becomes 2.

**Step 2, in order:** with `playhouse.migrate.SqliteMigrator(db)`, add the columns above in the order listed (agent, salon, invitation, token usage), each with a field defined exactly as in its class; then run `STEP_2_SQL`; then set every invitation's `heard_seq` to its salon's highest message seq (0 when none), so members of an existing salon do not hear its whole history at the next resume. (Peewee's query builder can express this; no raw SQL beyond `STEP_2_SQL`.) (Peewee adds a NOT NULL column by rebuilding the table, which keeps the SQL text identical to a fresh table's; the spike confirmed this.)

**Foreign keys while migrating** (the rebuild deletes child rows through `ON DELETE CASCADE` when foreign keys are on; the spike confirmed this too): `migrate()` reads `PRAGMA foreign_keys`, sets `PRAGMA foreign_keys = OFF` before the steps (outside any transaction: SQLite ignores it inside one), runs each step in its own `db.atomic()` that ends by checking `PRAGMA foreign_key_check` — any row raises `MigrationError(f"Step {number} broke a foreign key: {rows}")`, rolling that step back — and restores the value it read in a `finally`.

- [ ] **Step 1: Add to `tests/test_migrations.py`:**
  - `test_step_2_keeps_every_row`: a database migrated to version 1 only (monkeypatch `STEPS` to its first step and `SCHEMA_VERSION` to 1, `migrate`, then `monkeypatch.undo()`), holding through raw SQL one agent, one salon, one invitation, two messages, one mention, one reaction, one salon event and one token usage; `migrate(db)` returns 2; every row is still there; the new columns hold their defaults (engagement 5.0, goal `""`, reasoning_tokens 0), and the invitation's `heard_seq` is 2 (its salon's last message); `PRAGMA foreign_keys` is 1 afterwards when it was 1 before.
  - `test_a_step_that_breaks_a_foreign_key_rolls_back` (monkeypatch `STEPS` and `SCHEMA_VERSION` with a step that inserts an invitation pointing at a missing salon): `MigrationError` whose text starts with `"Step 2 broke a foreign key"`; the version stays 1; the row is not there.
  - The existing `test_migrating_an_empty_database_matches_the_tables` must pass unchanged: it proves the column order.
  - Changed (named): `test_a_newer_database_is_refused` stores version 3 and expects `"The database is at schema version 3, newer than this app (2). Use a newer version of the app."`.
- [ ] **Step 2: Add to `tests/test_store.py`:** `test_motivation_and_assumptions_are_stored`; `test_the_goal_and_the_stretch_goal_are_stored`; `test_engagement_and_heard_are_stored_per_invitation` (defaults 5.0, 0, 0; then set; `cast` returns them); `test_an_agent_invited_later_has_heard_the_past` (two messages, then `invite`: `heard_seq` 2); `test_messages_after_carry_their_mentions` (`mention_ids` in mention order); `test_a_report_is_stored_once` (second `add_report` for the same agent and message returns False); `test_reports_come_by_message_then_agent`; `test_reasoning_tokens_are_stored_not_added` (usage 100 in, 20 out, 15 reasoning: `agent_tokens` 120; the row holds 15); `test_tokens_by_kind` (`{UsageKind.SPEAKING: 120, UsageKind.LISTENING: 0}` after one speaking usage).
  - Changed (named): `test_add_message_stores_the_mentions_and_one_event` expects the returned `MessageFacts` to carry `mention_ids=(tom.id,)`.
- [ ] **Step 3: In `tests/test_facts.py`** add `test_new_enum_values` (one assertion per new enum: `Stance.DISAGREE.value == "disagree"`, `Thread.FORKS.value == "forks"`, `Tone.HUMILIATING.value == "humiliating"`, `AgentState.DOZING.value == "dozing"`, `StreamKind.REASONING_REFUSED.value == "reasoning_refused"`).
- [ ] **Step 4: Run** `uv run pytest tests/test_migrations.py tests/test_store.py tests/test_facts.py -v`. Expected: FAIL.
- [ ] **Step 5: Write the code.** The existing `test_a_failing_step_rolls_back` and `test_open_database_backs_up_before_migrating` keep passing unchanged.
- [ ] **Step 6: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 7: Commit** `git commit -m "Add migration step 2: reports, engagement, motivation, assumptions and the goal"`.

---

### Task 3: The model client: budget errors, causes, cut-off replies, refused reasoning

**Files:**
- Modify: `src/causeurs/facts/chat.py`, `src/causeurs/llm/client.py`, `src/causeurs/engine/reply.py`
- Test: `tests/test_model_client.py`, `tests/test_reply.py`

**Interfaces:**
- `ChatResult` + `reasoning_dropped: bool = False` (at the end).
- `causeurs.llm.client`:
  - `ModelCallError(reason: str, *, retryable: bool = False, budget: bool = False)` (`.budget` readable).
  - `PAYMENT_REQUIRED = 402`; `BUDGET_WORDS = ("budget", "credit")`; `is_budget_error(status_code: int, text: str) -> bool` — `status_code == PAYMENT_REQUIRED` or any of `BUDGET_WORDS` in `text.casefold()`.
  - On `openai.APIStatusError`: the error's text is `f"{error.message} {error.body}"`. A budget error raises `ModelCallError(f"HTTP {status} (budget)", budget=True)`, never retried. Otherwise as before (`f"HTTP {status}"`, retryable on 5xx).
  - On `openai.APIConnectionError`: `ModelCallError(f"connection failed ({cause})")`, where `cause` is `str()` of the innermost exception reached by following `__cause__`, else `__context__` (its class name when `str()` is empty). With the mock transport raising `httpx2.ConnectError("[Errno 111] Connection refused")`, the text is `"connection failed ([Errno 111] Connection refused)"`.
  - **An empty reply no longer raises.** `chat` returns the `ChatResult` whatever the content (`text` is `""` when the content is null), so its tokens can be counted; `get_reply` decides (below). The two log lines on `finish_reason` stay.
  - **Refused reasoning:** `OpenAIModelClient` keeps a set of model names that refused the field. A request for a model in the set is sent without `reasoning_effort`. A call that sent the field and gets HTTP 400 whose text contains `"reasoning"` (casefolded) and is not a budget error: the model joins the set, log INFO `"Model refuses reasoning_effort, sent without it from now: %s"` (the model), and the call is made once more without the field (with the usual retry rule); its result has `reasoning_dropped=True`. Only that first result is marked.
- `causeurs.engine.reply`:
  - `UsageNumbers` + `reasoning_tokens: int = 0`.
  - `ReplyOutcome.failure: Literal["call", "invalid", "budget", "cut_off"] | None`; `ReplyOutcome` + `reasoning_dropped: bool = False` (at the end).
  - `get_reply`, for each call it makes (the first and the repair): a `ModelCallError` with `budget` → failure `"budget"` (detail: the error text); another `ModelCallError` → `"call"` as before; a result with `finish_reason == "length"` → failure `"cut_off"`, **no repair**, detail `"cut off"`; a result whose text is blank (and not cut off) → failure `"call"`, detail `f"empty response (finish_reason: {finish_reason})"`. Otherwise parse and repair once, as before. Usage, reasoning tokens and reasoning texts add up over both calls, whatever the outcome; `reasoning_dropped` is true if either call's result says so.

- [ ] **Step 1: Add to `tests/test_model_client.py`** (`status()` gains an optional body: `status(code, body={"error": {"message": "nope"}})`):
  - `test_a_litellm_budget_error_is_a_budget_error` (400, body `{"error": {"message": "Budget has been exceeded! Current cost: 5.0123, Max budget: 5.0", "type": "budget_exceeded", "code": "400"}}` → `ModelCallError` with `budget` True, text `"HTTP 400 (budget)"`, one request)
  - `test_payment_required_is_a_budget_error` (402, body `{"error": {"message": "Insufficient credits", "code": 402}}` → budget)
  - `test_a_rate_limit_is_not_a_budget_error` (429, body `{"error": {"message": "Rate limit exceeded: 100 requests per minute"}}` → `budget` False, `"HTTP 429"`)
  - `test_is_budget_error` (`is_budget_error(400, "Your CREDIT balance is too low")` True; `is_budget_error(500, "upstream error")` False)
  - `test_a_connection_failure_names_its_cause` (the exact text above)
  - `test_a_refused_reasoning_field_is_dropped_and_remembered` (responses: 400 with body `{"error": {"message": "reasoning_effort is not supported for this model"}}`, then two oks; two `chat` calls with `reasoning_effort="low"`: three requests; the first body has `reasoning_effort`, the second and third do not; the first result has `reasoning_dropped` True, the second False; the INFO log line exact)
  - `test_another_model_still_gets_the_field` (after the refusal above, a request for model `"other"` sends the field)
  - `test_a_400_about_something_else_is_a_failed_call` (400 `"nope"` with `reasoning_effort` set: `ModelCallError("HTTP 400")`, one request)
- [ ] **Step 2: Change these existing tests** (the empty reply is now `get_reply`'s business): `test_an_empty_response_is_a_failed_call` becomes `test_an_empty_response_is_returned_with_its_tokens` (content null: `text == ""`, tokens 50 and 7); `test_an_empty_reply_names_its_finish_reason` becomes `test_an_empty_reply_keeps_its_finish_reason` (content null, finish reason `"length"`: `finish_reason == "length"`); `test_a_connection_failure_is_not_retried` keeps its `match="connection failed"`.
- [ ] **Step 3: Add to `tests/test_reply.py`:**
  - `test_a_cut_off_reply_is_not_repaired` (a `ChatResult('{"message": "Half', 100, 400, reasoning_tokens=380, finish_reason="length")`: one request; failure `"cut_off"`; usage 100 in, 400 out, 380 reasoning)
  - `test_an_empty_reply_fails_the_call_with_its_tokens` (`ChatResult("", 100, 30, finish_reason="stop")`: failure `"call"`, detail `"empty response (finish_reason: stop)"`, usage counted)
  - `test_a_budget_error_is_its_own_failure` (`ModelCallError("HTTP 402 (budget)", budget=True)` → failure `"budget"`)
  - `test_a_cut_off_repair_is_cut_off` (an invalid first reply, then a cut-off repair: failure `"cut_off"`, usage summed)
  - `test_reasoning_dropped_is_passed_on` (a result with `reasoning_dropped=True` → the outcome's is True)
- [ ] **Step 4: Run** both files. Expected: FAIL.
- [ ] **Step 5: Write the code.** The engine treats the new failures like `"call"` until Task 4 (its `elif` chain gets one branch for `"call"`, `"budget"` and `"cut_off"`, with the existing toast).
- [ ] **Step 6: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 7: Commit** `git commit -m "Tell budget errors, cut-off replies and refused reasoning apart in the model client"`.

---

### Task 4: Turns that fail clearly

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`, `engine/recorder.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/services/salons.py`, `src/causeurs/cli/demo.py`
- Test: `tests/test_engine.py`, `tests/test_simulations.py`, `tests/test_services.py`, `tests/test_demo.py`, `tests/test_recorder.py`

**Interfaces:**
- `causeurs.texts.toasts` adds (exact):
  - `CUT_OFF = "{name} skipped a turn: the reply was cut off at {tokens} tokens, {reasoning} of them reasoning."`
  - `BUDGET_PAUSED = "{label} paused: the model endpoint says the budget is spent."`
  - `REASONING_REFUSED = "{name}'s model, {model}, refuses a reasoning setting; its calls go without one from now."`
  - `STILL_FINISHING = "{label} is still finishing its last calls. Try again in a moment."`
- `Recorder.record_usage` stores `reasoning_tokens` and adds `"reasoning_tokens"` to the `tokens` payload (after `completion_tokens`).
- `Recorder.reasoning_refused(self, agent: AgentFacts) -> None` — stream entry `reasoning_refused` {`model`}; then the warning toast `REASONING_REFUSED` with the agent's name and model.
- **After every call** (`SalonEngine._after_call(self, agent: AgentFacts, kind: UsageKind, outcome: ReplyOutcome) -> None`, used by the speaking turn now and by listening in Task 8), in order: record the usage when any tokens; the reasoning text when any; `reasoning_refused` when `outcome.reasoning_dropped`; then for failure `"budget"`: if the salon's stored state is running or unattended, store it *paused*, error toast `BUDGET_PAUSED`, log WARNING `"Salon paused: %s (budget error: %s)"` (label, detail); otherwise nothing (another call already paused it).
- **The speaking turn's failures** (after `_after_call`): `"cut_off"` → warning toast `CUT_OFF` (`tokens` = the outcome's completion tokens, `reasoning` = its reasoning tokens), log WARNING `"Reply cut off for %s: %d tokens, %d of them reasoning"`; `"call"` and `"invalid"` as before; `"budget"` → nothing more.
- The budget error is a stop reason through the stored state: `_should_stop` already stops every later call of a paused salon.
- `SalonService.start`: when an engine runs and its salon's stored state is not running or unattended (it was paused or closed and is landing its last calls), refuse with `STILL_FINISHING` and the label of that salon; otherwise as before.
- `cli/demo.py`, the `tokens` line: `    tokens: {agent_name} {kind}: {prompt_tokens} in ({cached_tokens} cached), {completion_tokens} out ({reasoning_tokens} reasoning)`.

- [ ] **Step 1: Add the tests:**
  - `test_engine.py`: `test_a_cut_off_reply_is_a_warning_and_costs_its_tokens` (a scripted cut-off result 100 in, 400 out, 380 reasoning: one request, no message, usage 500 with 380 reasoning stored, the toast `"Sally Fisher skipped a turn: the reply was cut off at 400 tokens, 380 of them reasoning."` at level warning); `test_a_refused_reasoning_setting_is_reported_once` (a result with `reasoning_dropped=True`: one stream entry `reasoning_refused` {`model`: `"test-model"`}, one warning toast `"Sally Fisher's model, test-model, refuses a reasoning setting; its calls go without one from now."`); `test_reasoning_tokens_are_published` (the `tokens` update carries `reasoning_tokens`).
  - `test_simulations.py`: `test_a_budget_error_pauses_the_salon_at_once` (`EveryoneDirector`, three agents, ceiling 3, every call raises `ModelCallError("HTTP 402 (budget)", budget=True)`, `run(max_beats=5)`: the salon is paused; exactly one toast, `"The triangle of meaning paused: the model endpoint says the budget is spent."`, level error; three requests, no more; the run returns).
  - `test_services.py`: `test_start_while_the_last_calls_land_says_so` (a client whose `chat` waits on an `asyncio.Event`; start salon A, topic `"First"`; once A's call is in flight, `send(A.id, Pause())`; `start(B.id)` returns not ok with `"First is still finishing its last calls. Try again in a moment."`; set the event, `wait()`; `start(B.id)` now works).
- [ ] **Step 2: Change these assertions:** `test_demo.py::test_format_update` gives the `tokens` status `reasoning_tokens=5` and expects `"    tokens: Ida Holm speaking: 100 in (60 cached), 20 out (5 reasoning)"`; `test_the_demo_prints_each_calls_tokens` expects `"… 20 out (0 reasoning)"`; `test_recorder.py::test_usage_adds_up_per_agent_and_per_salon` expects `"reasoning_tokens": 0` in the `tokens` payload.
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Write the code.**
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 6: Commit** `git commit -m "Pause on a budget error, and say why a turn failed"`.

---

### Task 5: Motivation, assumptions and the goal

**Files:**
- Modify: `src/causeurs/texts/prompt.py`, `src/causeurs/prompts/builder.py`, `prompts/conversation.py`, `src/causeurs/engine/orders.py`, `engine/salon_engine.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/services/salons.py`, `src/causeurs/cli/demo.py`
- Test: `tests/test_prompt.py`, `tests/test_conversation.py`, `tests/test_orders.py`, `tests/test_services.py`

**Interfaces:**
- `causeurs.texts.prompt` adds (exact): `MOTIVATION_HEADER = "# What drives you"`, `ASSUMPTIONS_HEADER = "# What you take for granted"`, `GOAL_LINE = "Goal: {goal}"`, `GOAL_CLEARED = "(The Chair cleared the goal.)"`, and `CHANGE_TEXTS[SalonChange.GOAL] = "(The Chair set the goal: {value})"`.
- `causeurs.prompts.builder`: `motivation_section(agent: AgentFacts) -> str | None` — `MOTIVATION_HEADER`, a newline, the stripped motivation; `None` when blank. `assumptions_section(agent: AgentFacts) -> str | None` — `ASSUMPTIONS_HEADER`, then one `- ` line per entry of `position_lines(assumptions)`; `None` when there are none. The system message's order becomes: ground rules, reply format, who you are, temperament, positions, **motivation, assumptions**, knowledge, this salon. In the salon section, `GOAL_LINE` with the stretch's goal follows the topic line, only when the goal is not empty.
- `render_entry`: a `goal` change renders `CHANGE_TEXTS[GOAL]` with the value, or `GOAL_CLEARED` when the value is empty.
- The stretch carries the goal: the engine's jump and `refresh_stretch` store `salon.goal` with the rest.
- `causeurs.engine.orders`: `SetGoal(goal: str)` joins `Order`. Stripped goal equal to the salon's: not ok, `GOAL_SAME = "The goal is already set to that."`. Otherwise `set_goal`, salon change `goal` with the stripped goal, ok `GOAL_SET = "The goal is set."`, or `GOAL_CLEARED_RESULT = "The goal is cleared."` when it is empty (both in `texts/toasts.py`).
- `SalonService.create_salon(self, topic: str, mode: Mode, agent_ids: Sequence[int], token_cap: int | None = None, goal: str = "") -> SalonFacts` — calls `store.salon.create_salon` as before (its signature does not change), then, when the goal is not empty, `set_goal` and `set_stretch` with the stretch's goal; returns the salon as stored.
- `cli/demo.py`: each persona gains `motivation` and `assumptions`, passed to `AgentProfile` (exact):
  - semiotician: `"To show that meaning is never fixed in words alone."`; `"Every reader brings a different thought to the same word."`
  - software architect: `"To learn how teams can keep speaking the same language."`; `"A shared vocabulary can be designed on purpose."`
  - primary school teacher: `"To find out what makes a new word stick for a child."`; `"Children learn more from their mistakes than from definitions."`

- [ ] **Step 1: Write the tests:** `test_prompt.py`: `test_motivation_and_assumptions_follow_the_positions` (headings in order; assumptions as `- ` lines; both left out when blank); `test_the_goal_follows_the_topic` (with a stretch goal: `"Goal: Agree on one example"` right after the topic line; without: no `Goal:` line); `test_prompt_sections_keep_the_cache_order` changes to the new order (named change). `test_conversation.py`: `test_goal_changes_render` (set and cleared, exact). `test_orders.py`: one test per `SetGoal` row (state, the salon event, the result text). `test_services.py`: `test_create_salon_with_a_goal` (the salon's goal and its stretch's goal).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Give agents motivation and assumptions, and salons a goal"`.

---

### Task 6: The listen request and the listen reply

**Files:**
- Create: `src/causeurs/actions/reports.py`
- Modify: `src/causeurs/facts/actions.py`, `src/causeurs/actions/__init__.py`, `actions/base.py`, `actions/reactions.py`, `actions/hand.py`, `src/causeurs/prompts/reply.py`, `prompts/builder.py`, `prompts/settings.py`, `src/causeurs/texts/prompt.py`, `src/causeurs/engine/recorder.py`, `tests/fakes.py`
- Test: `tests/test_prompt.py`, `tests/test_reply.py`, `tests/test_actions.py`, `tests/test_recorder.py`, `tests/test_model_client.py`

**Interfaces:**
- `ActionSpec(name: str, shape_lines: tuple[str, ...], calls: frozenset[UsageKind] = frozenset({UsageKind.SPEAKING}))`. `reactions` and `hand` take `frozenset({UsageKind.SPEAKING, UsageKind.LISTENING})`; `message` keeps the default.
- `actions/reports.py`: `SPEC = ActionSpec("reports", (REPORTS_LINE,), frozenset({UsageKind.LISTENING}))` where `REPORTS_LINE` is exactly:

```python
REPORTS_LINE = (
    '  "reports": [{"message": the number of a message you heard, "relevance": 0 to 10, '
    '"challenged": true or false, "stance": "agree", "disagree" or "neither", '
    '"thread": "answers", "forks", "repeats" or "ignores", "moved": true or false, '
    '"tone": "calm", "sharp", "personal", "humiliating" or "threatening"}]'
)
```

  Its `apply` stores, for each item whose `message` is in `ctx.heard` and is the first item for that message in the reply, a `ReportFacts` through `ctx.recorder.add_report(ctx.agent, report)`.
- `ActionContext` + `heard: tuple[int, ...] = ()` (at the end). `ACTIONS = (message.ACTION, reactions.ACTION, hand.ACTION, reports.ACTION)`. `apply_reply(ctx: ActionContext, reply: Reply, call: UsageKind = UsageKind.SPEAKING) -> None` applies only the actions whose spec's `calls` contains `call`.
- `causeurs.prompts.reply`: `ReportItem(message: int, relevance: int, challenged: bool, stance: Stance, thread: Thread, moved: bool, tone: Tone)` — all required; `relevance` between 0 and 10 (`Field(ge=0, le=10)`); a string for `stance`, `thread` or `tone` is stripped and lowercased first. `Reply` + `reports: list[ReportItem]` (null is empty, as for `mentions`).
- `Recorder.add_report(self, agent: AgentFacts, report: ReportFacts) -> None` — when stored: the stream entry `report` {`message_seq`, `relevance`, `challenged`, `stance`, `thread`, `moved`, `tone`} and `StatusUpdate("report", {"agent_id", "agent_name", "message_seq", "relevance", "challenged", "stance", "thread", "moved", "tone"})` (enum values as strings).
- `PromptSettings` + `listen_max_tokens: int = 400`, `listen_max_messages: int = 5` (one listen call hears at most the newest 5 unheard messages; older unheard ones are skipped, without reports, so a call stays within `listen_max_tokens`).
- `causeurs.texts.prompt` (exact; `REPLY_FORMAT_HEAD` changes):

```python
REPLY_FORMAT_HEAD = (
    "# How you reply\n"
    "When you have the floor, reply with one JSON object and nothing else, in this shape:"
)
LISTEN_FORMAT_HEAD = (
    "When you are listening, reply with one JSON object and nothing else, in this shape:"
)
LISTEN_GUIDE = """\
# When you listen
When someone else speaks, you listen. For each new message you hear, you report:
- relevance: how much it bears on your role, your positions, your motivation and your \
assumptions, from 0 (not at all) to 10 (it is about you).
- challenged: true if it disputes one of your positions or assumptions, named or not.
- stance: "agree", "disagree" or "neither".
- thread: "answers" if it takes up the point being discussed, "forks" if it opens a new \
line, "repeats" if it says again what was already said, "ignores" if it talks past it.
- moved: true if it changed your mind, even a little.
- tone: "calm", "sharp", "personal" (aimed at a person, not a view), "humiliating" or \
"threatening".
Your reports are private: no one else ever sees them. Agreeing is not politeness here; \
report what you think. You may also react with an emoji, or raise or lower your hand."""
LISTEN_TURN = "You are listening, {name}. New: {seqs}. Reply with the listening JSON object."
```

- `causeurs.prompts.builder`:
  - `reply_format(specs)`: `REPLY_FORMAT_HEAD`, `"{"`, the speaking specs' lines joined with `",\n"`, `"}"`, `LISTEN_FORMAT_HEAD`, `"{"`, the listening specs' lines joined with `",\n"`, `"}"`, `REPLY_FORMAT_TAIL`, joined with `"\n"`. A spec is speaking or listening by its `calls`.
  - The system message's order: ground rules, reply format, **`LISTEN_GUIDE`**, who you are, … (as after Task 5).
  - `listen_effort(effort: ReasoningEffort) -> ReasoningEffort` — `OFF` stays `OFF`; every other value becomes `LOW`.
  - `build_listen_request(prompt: PromptInput, heard: Sequence[int], specs: Sequence[ActionSpec], settings: PromptSettings) -> ChatRequest` — messages 1 and 2 exactly as `build_request` makes them; message 3, the ending: `HAND_UP` (only when `prompt.hand_raised`) and `LISTEN_TURN` with `seqs = ", ".join(f"#{seq}" for seq in heard)`, joined with a blank line; `max_tokens = settings.listen_max_tokens + settings.reasoning_allowance_tokens`; `reasoning_effort = reasoning_effort(listen_effort(agent.reasoning_effort))`; model and temperature as `build_request`.
- `tests/fakes.py`, `FakeModelClient`:
  - a request is a **listen request** when its third message (the ending, which a repair request keeps; the repair adds messages after it) contains `"You are listening, "`; the agent is the one named in the system message's `Name: ` line;
  - new keyword `listen_scripts: Mapping[str, Iterable[str | ChatResult | Exception]] | None = None`, one script per agent name, played for that agent's listen requests in order; when an agent's script is empty or missing, the reply is `default_listen_reply(request)`: a report for each seq in the ending's `New: …` part (`re.search(r"New: ([^.]*)\.", …)`, then `#(\d+)`), each `{"message": seq, "relevance": 5, "challenged": false, "stance": "neither", "thread": "answers", "moved": false, "tone": "calm"}`, with the client's `prompt_tokens`, `completion_tokens` and `cached_tokens` (100, 20 and 0 by default);
  - new keyword `relevances: Mapping[str, int] | None = None`: the default listen reply's relevance for the agent named in the request's `Name:` line (5 when not given);
  - `requests` keeps the speaking requests only (so `"Line {n}"` still counts speaking calls); new `listen_requests` and `all_requests` (every request, in arrival order); `in_flight` and `max_in_flight` count both kinds;
  - `__init__` then has six parameters: put `# noqa: PLR0913  # a fake, one keyword per scripted behaviour` on its `def` line.

- [ ] **Step 1: Write the tests:**
  - `test_prompt.py`: `test_both_reply_shapes_come_from_the_specs` (the speaking block holds message, quote, mentions, reactions, hand; the listening block holds reactions, hand, reports, in that order); `test_the_listen_guide_follows_the_reply_format`; `test_a_listen_request_shares_the_speaking_prompt` (from the same `PromptInput`: messages 1 and 2 equal); `test_the_listen_ending` (`"You are listening, Sally Fisher. New: #3, #4. Reply with the listening JSON object."`, and `HAND_UP` before it when raised); `test_listen_calls_lower_the_reasoning` (one assertion per row: model default → `"low"`, off → `"none"`, low, medium and high → `"low"`); `test_a_listen_call_has_room_for_its_reasoning` (400 + 2000). Changed: `test_the_reply_format_comes_from_the_specs` and `test_prompt_sections_keep_the_cache_order` for the new head and section (named changes).
  - `test_reply.py`: `test_reports_are_parsed_ignoring_case` (`"Disagree"`, `" FORKS "`); `test_a_relevance_above_10_is_a_reply_error`; `test_a_report_missing_a_field_is_a_reply_error`; `test_null_reports_are_empty`.
  - `test_actions.py`: `test_reports_are_stored_for_the_messages_heard` (reports for #1, #2 and #9 with `heard=(1, 2)`: two stored); `test_a_second_report_on_one_message_is_dropped`; `test_listening_applies_no_message` (a listen-applied reply with `message` and `reactions`: no message stored, the reaction stored); `test_speaking_applies_no_reports`.
  - `test_recorder.py`: `test_a_report_goes_to_the_stream_and_the_hub_not_the_salon` (the stream entry and the `report` status update exact; no salon event).
  - `test_model_client.py`: `test_fake_client_answers_listen_calls_apart` (a listen request gets the default listen reply for its seqs; `requests` stays empty; `listen_requests` and `all_requests` hold it; a repair of it, with two more messages after the ending, is still a listen request).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** The engine does not listen yet.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Add the listen request and the listen reply with its reports"`.

---

### Task 7: Speaking first under the ceiling

**Files:**
- Create: `src/causeurs/engine/ceiling.py`
- Modify: `src/causeurs/engine/salon_engine.py` (the semaphore becomes the ceiling; speaking turns take `CallPriority.SPEAKING`)
- Test: `tests/test_ceiling.py`

**Interfaces:**
- `causeurs.engine.ceiling`: `CallPriority(IntEnum)`: `SPEAKING = 1`, `LISTENING = 2` (the lower goes first; phase 2e adds guard calls before speaking); `PriorityCeiling(limit: int)` with `slot(self, priority: CallPriority) -> AbstractAsyncContextManager[None]`. Spiked; use this:

```python
class PriorityCeiling:
    """At most `limit` calls in flight; a freed slot goes to the waiting call of the
    lowest priority value, first come first served within one priority."""

    def __init__(self, limit: int) -> None:
        self._free = limit
        self._waiting: list[tuple[int, int, asyncio.Future[None]]] = []
        self._order = itertools.count()

    @asynccontextmanager
    async def slot(self, priority: CallPriority) -> AsyncIterator[None]:
        if self._free > 0 and not self._waiting:
            self._free -= 1
        else:
            future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            entry = (int(priority), next(self._order), future)
            heapq.heappush(self._waiting, entry)
            try:
                await future
            except asyncio.CancelledError:
                if future.done() and not future.cancelled():
                    self._release()
                elif entry in self._waiting:
                    self._waiting.remove(entry)
                    heapq.heapify(self._waiting)
                raise
        try:
            yield
        finally:
            self._release()

    def _release(self) -> None:
        while self._waiting:
            _, _, future = heapq.heappop(self._waiting)
            if not future.done():
                future.set_result(None)
                return
        self._free += 1
```

- [ ] **Step 1: Write `tests/test_ceiling.py`:** `test_a_freed_slot_goes_to_speaking_first` (limit 1; one listening call holds it; then listening A, listening B and speaking C wait, in that order: the order of entry is first, C, A, B); `test_first_come_first_served_within_a_priority`; `test_the_limit_is_never_exceeded` (limit 2, ten mixed calls: at most 2 inside at once; all finish); `test_a_cancelled_waiter_takes_no_slot` (cancel a waiting task: the others all run, and afterwards a new call gets in at once).
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Write the code;** the engine takes `PriorityCeiling(self.options.ceiling)`.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Give speaking calls the first free slot under the ceiling"`.

---

### Task 8: Every awake member listens

The heart of the phase. Listening lives in `SalonEngine`, as methods next to the turn.

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/cli/simulate.py` (the stand-in answers listen calls)
- Test: `tests/test_listening.py`, `tests/test_simulations.py`, `tests/test_prompt_growth.py`

**Interfaces:**
- `causeurs.texts.toasts` adds (exact; all warnings): `LISTEN_CALL_FAILED = "{name} missed {seqs}: the model call failed."`, `LISTEN_REPLY_INVALID = "{name} missed {seqs}: the reply was not valid."`, `LISTEN_CUT_OFF = "{name} missed {seqs}: the reply was cut off at {tokens} tokens, {reasoning} of them reasoning."`; `seqs_text(seqs: Sequence[int]) -> str` — `", ".join(f"#{seq}" for seq in seqs)`.
- Logs (exact): WARNING `"Listen call failed for %s: %s"`; WARNING `"Invalid listen reply from %s after one repair attempt: %s"`; WARNING `"Listen reply cut off for %s: %d tokens, %d of them reasoning"`.
- `SimulatedModelClient` (`cli/simulate.py`) answers a listen request (its third message contains `"You are listening, "`) with `"{}"`, drawing nothing from its random source and not counting it in `calls`, so the golden test is unchanged.

**How listening runs** (spiked; the names are the plan's, the bodies the builder's):

- The engine keeps `self._busy: set[int]` (agents composing or listening) and `self._listeners: dict[int, asyncio.Task[None]]` (one task per listening agent).
- **A member listens** when it is invited, not snoozed, not *spent*, not *dozing*, not busy, and has **unheard messages**: messages after its `heard_seq` written by someone else (an agent's own messages are never heard by it).
- `_kick(self) -> None` (synchronous): when the salon's stored state is running or unattended, start `_listen_loop(agent)` as a task for every member that should listen (add it to `_busy` first). Called after every message lands: at the end of each speaking turn (after the agent leaves `_busy`), and after every order the engine applies (`apply` calls `apply_order`, then `_kick`).
- Helpers: `_running(self) -> bool` (the stored state is running or unattended); `_should_listen(self, member: CastMember) -> bool` (the condition above, minus busy); `_unheard(self, member: CastMember) -> list[int]` (the newest `listen_max_messages` unheard seqs, in order; older unheard ones are skipped); `_listen_request(self, member: CastMember, seqs: Sequence[int]) -> ChatRequest`.
- `_listen_loop(self, agent: AgentFacts) -> None`: repeat — take a `LISTENING` slot; inside it, check the stop reasons (stop: return, `heard_seq` unchanged), re-read the member and check `_should_listen` (no: return, so an agent made spent or put to doze stops listening), read its unheard seqs (none: return), build the request from the salon and the stretch's events as they are now (`build_listen_request` with `SPECS` and those seqs), make the call; after the slot, handle the outcome (`_heard`, below). Finally (always), remove the agent from `_busy` and `_listeners`.
- `_heard(self, agent: AgentFacts, seqs: list[int], outcome: ReplyOutcome) -> None`, in this order: `_after_call(agent, UsageKind.LISTENING, outcome)`; a reply → `apply_reply(ctx, reply, UsageKind.LISTENING)` with `ctx.heard = tuple(seqs)`, `ctx.beat` the salon's beat, `ctx.cast` the members not snoozed and `ctx.preset_raises_hand` the salon's preset's `mention_raises_hand`; failure `"call"`, `"invalid"` or `"cut_off"` → the warning toast and log above (`seqs` through `seqs_text`); then, unless the failure is `"budget"`, `set_heard(salon, agent, the highest unheard seq)` (skipped older ones included); then the agent's cap check (spent, as after a turn). Task 10 adds its step after these.
- `_wait_for_listeners(self) -> None`: while the salon runs: `_kick()`; no listener left → return; else `await asyncio.gather(*list(self._listeners.values()))` and go round again.
- **The beat:** `run_beat` does `_refresh_spent`, the stop check, then **`await self._wait_for_listeners()`**, the stop check again, then everything as before. Picked agents join `_busy` before their requests are built and leave it when their turn ends, followed by `_kick()`, so a speaker hears the burst's other messages after its own has landed.
- **The end of `run`** (max beats reached, or the salon stopped): if the salon still runs, `await self._wait_for_listeners()`; then await whatever listener tasks remain (calls in flight land), so no task outlives the engine. `run_beat` alone, as tests call it, leaves the listeners its messages started still running, by design: the next `run_beat` waits for them.

The spike's skeleton of the loop and the wait, for reference:

```python
async def _listen_loop(self, agent: AgentFacts) -> None:
    try:
        while True:
            async with self._ceiling.slot(CallPriority.LISTENING):
                if self._should_stop():
                    return
                member = self._member(agent.id)
                if not self._should_listen(member):
                    return
                seqs = self._unheard(member)
                if not seqs:
                    return
                request = self._listen_request(member, seqs)
                outcome = await get_reply(self.deps.client, request)
            self._heard(agent, seqs, outcome)
    finally:
        self._busy.discard(agent.id)
        self._listeners.pop(agent.id, None)


async def _wait_for_listeners(self) -> None:
    while self._running():
        self._kick()
        if not self._listeners:
            return
        await asyncio.gather(*list(self._listeners.values()))
```

- [ ] **Step 1: Write `tests/test_listening.py`** (the `Rig` helpers as in `test_engine.py`; agents Sally, Tom, Ida unless said):
  - `test_every_awake_member_but_the_author_hears_a_message` (Sally speaks, `run(max_beats=1)`: two listen requests, Tom's ending `"You are listening, Tom Berg. New: #1. Reply with the listening JSON object."`; reports stored for (#1, Tom) and (#1, Ida), none for Sally; `TokenUsage` rows of kind `listening` for Tom and Ida)
  - `test_speaking_goes_first_and_messages_pile_up` (ceiling 1, Sally and Tom picked together: `all_requests` is Sally speaking, Tom speaking, then the listen calls; Ida's one listen call says `New: #1, #2`; Sally hears `#2`, Tom hears `#1`)
  - `test_the_next_pick_waits_for_the_listeners` (a `ScriptedDirector` subclass that records, at each `pick`, the reports stored so far: at the second pick, #1 has reports from both listeners)
  - `test_a_chair_message_is_heard_by_everyone` (between beats, `engine.apply(Post("Where do we start?"))`: before the next pick, all three have reported on it)
  - `test_a_failed_listen_call_counts_as_heard` (`listen_scripts={"Tom Berg": [ModelCallError("HTTP 500")]}`: one warning toast `"Tom Berg missed #1: the model call failed."`; Tom's `heard_seq` is 1; the next beat runs, and #1 is never asked of Tom again)
  - `test_a_cut_off_listen_reply_is_not_repaired` (one listen request; the toast `"Tom Berg missed #1: the reply was cut off at 400 tokens, 380 of them reasoning."`)
  - `test_an_invalid_listen_reply_gets_one_repair` (an invalid reply, then a valid one: two listen requests for Tom, the report stored)
  - `test_listen_replies_react_and_raise_hands` (a listen reply with a reaction to #1 and `"hand": "up"`, and a `message` that is ignored)
  - `test_a_pause_stops_listening` (Review Focus 4: ceiling 1; the speaking call's fake applies `engine.apply(Pause())` before it returns: the message lands, no listen call starts, `run` returns, and the engine has no listener left)
  - `test_a_listener_reaching_its_cap_is_spent` (Tom's cap below one call's tokens: after hearing #1 he is *spent*, with the spent toast; he is not picked again)
  - `test_listening_needs_a_running_salon` (an order applied to a paused salon starts no listen call)
- [ ] **Step 2: Add to `tests/test_simulations.py`:** `test_the_ceiling_holds_with_listening` (`EveryoneDirector`, five agents, ceiling 2, 20 beats: `max_in_flight` ≤ 2, and every message has reports from every member but its author); `test_listeners_that_always_fail_never_stall_the_salon` (Review Focus 3: a `FakeModelClient` subclass whose listen calls all raise `ModelCallError("HTTP 500")`; 10 beats run; one warning toast per failed call; the run returns).
- [ ] **Step 3: Add to `tests/test_prompt_growth.py`:** `test_listen_and_speaking_prompts_share_the_prefix` (the first test's run, grouping `client.all_requests` by agent: for each agent's consecutive requests of either kind, message 1 equal and message 2 a prefix of the next, except across a jump).
- [ ] **Step 4: Run** them. Expected: FAIL.
- [ ] **Step 5: Write the code.** Then run the whole suite and adapt existing tests only as *Global Constraints* allows, logging each. One is known: `test_demo.py::test_run_demo_prints_the_salon` expects `Tokens used: {120 * len(client.all_requests)} of 30000`.
- [ ] **Step 6: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 7: Commit** `git commit -m "Let every awake member listen, one call at a time, before the next pick"`.

---

### Task 9: The engagement rules

Pure functions, no engine change.

**Files:**
- Create: `src/causeurs/rules/engagement.py`
- Test: `tests/test_engagement.py`

**Interfaces:**
- `EngagementSettings` (frozen; defaults exact):

```python
@dataclass(frozen=True)
class EngagementSettings:
    """How listening turns into engagement, dozing and waking. Phase 2d stores them."""

    smoothing: float = 0.5
    sharp_ears_from: float = 7.0
    doze_below: float = 3.0
    doze_after: int = 4
    doze_curiosity_messages: int = 4
    wake_words: int = 2
    wake_word_min_length: int = 5
    wake_curious_from: int = 7
    wake_engagement: float = 5.0
    awake_min: int = 2
```

- `Engagement(level: float, low_streak: int)` (frozen); `WakeCheck(text: str, mentioned: bool, quotes_agent: bool)` (frozen).
- `after_hearing(state: Engagement, relevances: Sequence[int], settings: EngagementSettings) -> Engagement` — for each relevance, in order, both steps inside the loop: `level += smoothing * (relevance - level)`, then `low_streak` becomes `low_streak + 1` when `level < doze_below`, else 0. Three low reports heard in one call add 3 to the streak.
- `doze_limit(curiosity: int, settings: EngagementSettings) -> int` — `doze_after + round(doze_curiosity_messages * curiosity / 10)`.
- `should_doze(state: Engagement, curiosity: int, awake_others: int, settings: EngagementSettings) -> bool` — `state.low_streak >= doze_limit(curiosity)` and `awake_others >= awake_min` (`awake_others`: the other members neither snoozed, spent nor dozing).
- `awake_state(level: float, settings: EngagementSettings) -> AgentState` — `SHARPENING_EARS` when `level >= sharp_ears_from`, else `LISTENING`.
- `COMMON_WORDS: frozenset[str]` (exact): `about above after again against being below between could doing during every first great having their theirs there these those think through under until where which while would should other others really something thing things because maybe perhaps still never always might shall yours yourself itself himself herself ourselves themselves without within before people point right salon chair`.
- `content_words(text: str, settings: EngagementSettings) -> set[str]` — the casefolded words of `re.findall(r"[^\W\d_]+", text)` with at least `wake_word_min_length` letters, minus `COMMON_WORDS`.
- `wakes(check: WakeCheck, agent: AgentFacts, settings: EngagementSettings) -> bool` — true when mentioned or quoting the agent; else the number of distinct shared words between `content_words(check.text)` and the content words of the agent's role, positions, motivation and assumptions is at least `wake_words`, less 1 when `agent.profile.curiosity >= wake_curious_from` (never below 1).

- [ ] **Step 1: Write `tests/test_engagement.py`:** `test_engagement_moves_halfway_to_each_relevance` (5.0 and relevances 9, 1 → 7.0, then 4.0); `test_the_low_streak_counts_and_resets` (from 5.0, relevances 0, 0, 0 give levels 2.5, 1.25, 0.625 and streaks 1, 2, 3; then a 9 gives 4.8125 and streak 0); `test_curiosity_holds_off_dozing` (`doze_limit(0) == 4`, `doze_limit(5) == 6`, `doze_limit(10) == 8`); `test_no_doze_below_the_awake_minimum` (streak at the limit: `awake_others` 2 → True, 1 → False); `test_sharpening_ears` (7.0 → `SHARPENING_EARS`, 6.9 → `LISTENING`); `test_content_words` (`"The Semiotician's triangle, again and again: 42 meanings!"` → `{"semiotician", "triangle", "meanings"}`); `test_named_or_quoted_always_wakes`; `test_two_shared_words_wake` (role `"software architect"`, text about `"software"` and `"architect"` → True; only `"software"` → False); `test_a_curious_agent_wakes_on_one_word` (curiosity 7, only `"software"` → True).
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Add the engagement, dozing and waking rules"`.

---

### Task 10: Dozing and waking in the engine

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`, `engine/recorder.py`, `src/causeurs/rules/floor.py` (`candidates` leaves out *dozing*)
- Test: `tests/test_listening.py`, `tests/test_floor.py`

**Interfaces:**
- `EngineOptions` + `engagement: EngagementSettings = field(default_factory=EngagementSettings)`.
- `Recorder.dozed(self, agent: AgentFacts) -> None` — state *dozing* (stream entry and status update, as any state) and a stream entry `dozed` {}. `Recorder.woke(self, agent: AgentFacts, message_seq: int) -> None` — a stream entry `woke` {`message_seq`}, then state *listening*.
- Logs (exact): INFO `"Agent dozing: %s in %s"` (name, label); INFO `"Agent woke: %s in %s (#%d)"` (name, label, seq).
- **After a listen reply** (in `_heard`, after the cap check of Task 8, and only when there was a reply and the agent is not spent): the agent's reports on `seqs` (`store.salon.reports`, filtered to the agent), their relevances in seq order → `after_hearing(Engagement(member.engagement, member.low_streak), …)` → `set_engagement`. Then, unless the agent is now *spent*: if `should_doze(…)` (`curiosity` from its profile; `awake_others` from the cast) → `Recorder.dozed` and the log; else `set_agent_state(awake_state(level))`. A failed listen call changes no engagement.
- **Wherever the engine sets an awake agent back to *listening*** — the end of a speaking turn, the turn's early return when the salon stopped, and `_refresh_spent` bringing an agent back from spent — it sets `awake_state(its engagement)` instead.
- **Waking, in `_kick`:** for each dozing member (not busy), the messages after its `heard_seq` by someone else, in order: the first for which `wakes(WakeCheck(text, agent.id in message.mention_ids, the quoted message's author is the agent), …)` holds → `set_engagement(wake_engagement, 0)`, `set_heard(seq - 1)`, `Recorder.woke`, the log; the agent then listens like any member. If none wakes it, `set_heard` to the last of those messages' seqs.
- `candidates()` leaves out members whose state is *dozing*, as it leaves out *spent* ones.

- [ ] **Step 1: Add to `tests/test_listening.py`:** `test_low_relevance_puts_an_agent_to_doze` (Ida, curiosity 0, reports relevance 0 on every message through the fake's `relevances`; four agents so the minimum holds: after her fourth low report she is *dozing*, with the stream entry and the log); `test_a_dozing_agent_neither_listens_nor_speaks` (no listen request from her afterwards; a `ScriptedDirector` view never lists her as a candidate); `test_an_at_mention_wakes_a_dozing_agent` (a message naming her: she wakes, her next listen call says `New: #k` for that message); `test_shared_words_wake_a_dozing_agent` (her role `"primary school teacher"`; a message about a `"primary school"`); `test_the_last_two_awake_never_doze` (three agents, all reporting 0: at most one dozes); `test_high_relevance_sharpens_ears` (reports of 10 → *sharpening_ears*; after she speaks, still *sharpening_ears*); `test_a_chair_mention_while_paused_wakes_on_resume` (Review Focus 5: Ida dozing, the salon paused, `apply_order` with `Post("@Ida what do you think?", mentions=("Ida",))` on a `Recorder`; then the salon stored *running* again, as `start` does, and a new engine's `run(max_beats=1)`: she woke at that message and reported on it).
- [ ] **Step 2: Add to `tests/test_floor.py`:** `test_dozing_members_are_not_candidates`.
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Write the code.**
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged (the stand-in sends no reports yet).
- [ ] **Step 6: Commit** `git commit -m "Let agents doze on low engagement and wake by rules"`.

---

### Task 11: The floor weighs engagement

The one task that changes how the floor is shared, and the one that re-records the golden test.

**Files:**
- Modify: `src/causeurs/modes/preset.py`, `src/causeurs/facts/records.py`, `src/causeurs/store/salon.py`, `src/causeurs/rules/floor.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/cli/simulate.py`
- Test: `tests/test_floor.py`, `tests/test_store.py`, `tests/test_simulate.py`, `tests/test_floor_golden.py`

**Interfaces:**
- `DirectorSettings` + (at the end) `engagement_weight: float = 2.0`, `challenge_bonus: float = 3.0`, `minority_bonus: float = 2.0`.
- `MentionFacts(agent_id: int, message_seq: int, author_id: int | None, named: int)` (frozen; `named` = how many agents that message names). `FloorFacts(total_messages: int, last_seq: Mapping[int, int], mentions: tuple[MentionFacts, ...], reports: tuple[ReportFacts, ...] = ())`.
- `store.salon.floor_facts(salon_id: int, beat: int) -> FloorFacts` — `total_messages` and `last_seq` over all messages, as before; `mentions` and `reports` only for the messages whose `beat` equals `beat` (the last beat's, the Chair's posts at that beat included). The engine passes `salon.beat` as stored before `start_beat()`.
- `Candidate` + (at the end) `mention_share: float = 0.0`, `engagement: float = 0.0`, `challenged: bool = False`, `minority: bool = False`, `contrarianism: int = 5`. `candidates()` fills them: `mention_share` = the sum of `1 / named` over the mentions of the agent by someone else in a message after the agent's own last one (phase 1's condition, kept: an agent named in #1 who answers in #2 gets no bonus); `mentioned = mention_share > 0`; `engagement` = the member's; `challenged` = any of its reports says challenged; `minority` = for some message, its report says *disagree* and the disagreeing reports on that message are fewer than half of all reports on it (`2 * disagreeing < reports`); `contrarianism` from the profile.
- `RulesDirector.score`, added to phase 1's terms (the random draw stays last, one per candidate): `engagement_weight * engagement / 10`; `mention_bonus * mention_share` **in place of** the flat `mention_bonus`; when challenged, `challenge_bonus * (0.5 + contrarianism / 10)`; when minority, `minority_bonus`. Constants by name (`TRAIT_SCALE = 10`, `CHALLENGE_BASE = 0.5`).
- `simulate`:
  - options `--relevances` (comma-separated, one per agent; default: `DEFAULT_RELEVANCE = 5` for every agent), `--relevance-noise` (int, default 3), `--challenge-chance` (0.1), `--disagree-chance` (0.3), and one option per `EngagementSettings` field, as for `DirectorSettings`; `engagement_from_args(args) -> EngagementSettings`.
  - `ListenerOptions(levels: tuple[int, ...], noise: int, challenge_chance: float, disagree_chance: float)` (frozen, in `cli/simulate.py`); `SimulatedModelClient(names, rng, hand_chance, mention_chance, listeners: ListenerOptions)`.
  - `SimulatedModelClient` answers a listen request with a report per seq heard, drawing in this order per seq: `relevance = min(10, max(0, level + rng.randint(-noise, noise)))` (the level of the agent named in the request's `Name:` line), `challenged = rng.random() < challenge_chance`, `stance = "disagree" if rng.random() < disagree_chance else "agree"`; `thread` `"answers"`, `moved` false, `tone` `"calm"`. It counts listen calls in `listen_calls`.
  - `run_simulation(args) -> SimulationResult`, `SimulationResult(agents: list[AgentFacts], floor: FloorStats, listen_calls: int, dozes: int)` (`dozes`: `agent_state` status updates to *dozing*, counted from a hub subscription); `format_report(args, result: SimulationResult) -> str`.
  - The report, exact layout: the first line as before; `Director: …` (now with `engagement-weight`, `challenge-bonus`, `minority-bonus`); `Engagement: smoothing 0.5, sharp-ears-from 7.0, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2` (each field and its value); `Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.1, disagree-chance 0.3`; the blank line, the table and the four figures as before; then `Listen calls: {n}` and `Dozed off: {n} times`.

- [ ] **Step 1: Write the tests:** `test_floor.py`: `test_engagement_ranks_higher`; `test_the_right_of_reply_grows_with_contrarianism` (with `jitter=0`, a challenged candidate scores more than the same candidate unchallenged by 1.5, 3.0 and 4.5 at contrarianism 0, 5 and 10); `test_the_minority_bonus_needs_fewer_than_half_disagreeing` (1 of 3 → bonus; 2 of 4 → none); `test_a_mention_of_several_splits_the_bonus` (named with two others: `mention_share` 1/3); `test_candidates_read_the_last_beats_facts`. `test_store.py`: `test_floor_facts_hold_only_the_last_beats_mentions_and_reports`. `test_simulate.py`: `test_a_low_relevance_agent_dozes` (`--relevances 0,6,6,6 --relevance-noise 0 --beats 60`: `dozes` > 0); `test_every_engagement_setting_is_an_option_with_its_default`.
- [ ] **Step 2: Change these existing tests** (named): `test_floor.py::test_default_settings` gains the three new fields; tests building a `Candidate` with `mentioned=True` also pass `mention_share=1.0`; tests building `FloorFacts` by hand use `MentionFacts`; `test_engine.py`'s spent assertion calls `floor_facts(salon.id, 0)`; `test_simulate.py` tests that unpack `run_simulation` or call `format_report` use `SimulationResult`, and `test_format_report` expects the new lines.
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Write the code.**
- [ ] **Step 5: Re-record the golden test.** Run each case of `tests/test_floor_golden.py` through `uv run python -m causeurs.cli.simulate <argv>` and replace its expected text with the output, character for character (keep the `# noqa: E501` placement). In the log, put each case's old and new figures side by side (messages per agent, bursts, longest silence, two beats running, busiest to quietest) and the new `Listen calls` and `Dozed off` lines. Expected direction: still nobody holds the floor (busiest to quietest below 2.0, no agent with two beats running more than the phase 1 figure plus a few); the reviewer checks the figures.
- [ ] **Step 6: Run** `./causeurs.sh check`. Expected: exit 0, with `test_simulations.py` passing unchanged (its listeners report relevance 5 everywhere).
- [ ] **Step 7: Commit** `git commit -m "Weigh engagement, the right of reply and the minority bonus on the floor"`.

---

### Task 12: The demo shows the listening

**Files:**
- Modify: `src/causeurs/cli/demo.py`, `src/causeurs/services/salons.py`, `README.md` (the demo paragraph: listening shows as `heard` lines)
- Test: `tests/test_demo.py`, `tests/test_services.py`

**Interfaces:**
- `SalonService.agent_tokens_by_kind(self, salon_id: int, agent_id: int) -> dict[UsageKind, int]`.
- `format_update` (exact lines):
  - `report`: `    {agent_name} heard #{message_seq}: relevance {relevance}, {stance}, {thread}, {tone}`, then `, challenged` when challenged and `, moved` when moved.
  - `agent_state` *dozing*: `    {agent_name} dozed off`; *sharpening_ears*: `    {agent_name} is sharpening ears`; other states: nothing (as before).
- The totals: `    {name}: {total} (speaking {speaking}, listening {listening})` for each agent, after `Tokens used: …`.

- [ ] **Step 1: Write the tests:** `test_format_update` gains one assertion per new line (a report with challenged and moved; one without; dozing; sharpening ears); `test_the_demo_shows_listening` (a fake run of one beat, built with `build_in_memory(…, random.Random(0))` so beat 1 has one speaker (scores 3.24, 2.96, 2.22, burst margin 0.25): a `heard #1` line for each of the two listeners and a `listening` tokens line for each); `test_the_totals_split_speaking_and_listening`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Then `./causeurs.sh simulate --relevances 1,6,6,9 --beats 200` prints a report with `Dozed off` above 0.
- [ ] **Step 5: Log** "Needs the owner: `./causeurs.sh demo --model <model> --beats 4` against the real endpoint (listen calls, their reasoning tokens and the reports visible); the container on the host with the named volume (Task 1)."
- [ ] **Step 6: Commit** `git commit -m "Show listening, reports and dozing in the demo"`.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions.*

### Task 1 — the named volume and the backup command (2026-12-12)

- Done: `store/backup.py` (`copy_database`, read-only source, online backup into memory, `serialize` to out), `services/backup.py` (`BackupError`, `write_backup`), `cli/backup.py` (`main`), `settings.data_dir_from`, `wiring.data_dir`, compose named volume `causeurs-data`, Dockerfile comment, `causeurs.sh backup`, `.env.example`, README (*Backups*).
- RED: `tests/test_backup.py` + the new settings test failed on `No module named 'causeurs.cli.backup'` and missing `data_dir_from`.
- Check: `./causeurs.sh check` exit 0; 260 tests passed.
- Deviation: the plan names the new settings test `test_data_dir_defaults_to_data`, but that name already exists in `tests/test_settings.py` (it tests `load_settings`). The new test is `test_data_dir_from_defaults_to_data`, same assertions.
- Needs the owner: `./causeurs.sh up` on the host starts with a new, empty database in the volume `causeurs-data` (the old host folder is no longer mounted); `./causeurs.sh backup > /tmp/c.db` writes a copy that opens.
- Commit: "Keep the container's data in a named volume, with an online backup command".

### Task 2 — migration step 2: the new columns and the reports table (2026-12-12)

- Done: new enums (`AgentState.SHARPENING_EARS`/`DOZING`, `SalonChange.GOAL`, four `StreamKind`s, `Stance`, `Thread`, `Tone`); `ReportFacts`, `START_ENGAGEMENT`; new record fields and columns; `Report` table in `ALL_TABLES`; `salon_facts` goal/stretch goal; `set_goal`, `set_engagement`, `set_heard`; `invite` heard_seq; `message_facts` mentions; `messages_after`, `add_report`, `reports`, `agent_tokens_by_kind`; `NewUsage.reasoning_tokens`; migration step 2 (columns, `STEP_2_SQL`, heard_seq backfill); `migrate` turns foreign keys off while migrating and checks them per step.
- RED: the new tests failed on `ImportError: cannot import name 'Stance'` and missing names.
- Check: `./causeurs.sh check` exit 0; 272 tests passed; golden test unchanged.
- Changed tests (as named in the plan): `test_a_newer_database_is_refused` (version 3, app version 2); `test_add_message_stores_the_mentions_and_one_event` (`mention_ids=(tom.id,)`).
- Deviation: `playhouse.migrate` ships no stubs, so its import carries `# type: ignore[import-untyped]  # no stubs`.
- Commit: "Add migration step 2: reports, engagement, motivation, assumptions and the goal".

### Task 3 — budget errors, causes, cut-off replies, refused reasoning (2026-12-12)

- Done: `ChatResult.reasoning_dropped`; `ModelCallError.budget`, `PAYMENT_REQUIRED`, `BUDGET_WORDS`, `is_budget_error`; budget errors raised as `HTTP <code> (budget)` and never retried; connection failures name the innermost cause; an empty reply is returned with its tokens; a model that refuses `reasoning_effort` is remembered and its calls go without the field, the retry marked `reasoning_dropped`; `UsageNumbers.reasoning_tokens`, `ReplyOutcome.failure` gains `budget`/`cut_off` and `reasoning_dropped`; `get_reply` fails a cut-off reply without repair and an empty one as a failed call; the engine treats the new failures like `"call"` until Task 4.
- RED: `ImportError: cannot import name 'is_budget_error'`; then the changed empty-reply tests failed on the old raise.
- Check: `./causeurs.sh check` exit 0; 285 tests passed; golden test unchanged.
- Changed tests (as named in the plan): `test_an_empty_response_is_a_failed_call` → `test_an_empty_response_is_returned_with_its_tokens`; `test_an_empty_reply_names_its_finish_reason` → `test_an_empty_reply_keeps_its_finish_reason`; `test_a_connection_failure_is_not_retried` kept its `match="connection failed"`.
- Deviation: the refusal log test captures INFO from `causeurs.llm.client` only, because httpx logs at INFO too.
- Commit: "Tell budget errors, cut-off replies and refused reasoning apart in the model client".

### Task 4 — turns that fail clearly (2026-12-12)

- Done: toast texts `CUT_OFF`, `BUDGET_PAUSED`, `REASONING_REFUSED`, `STILL_FINISHING`; `Recorder.record_usage` stores and publishes `reasoning_tokens`; `Recorder.reasoning_refused` (stream entry, then warning toast); `SalonEngine._after_call` (usage, reasoning text, refused reasoning, budget pause) and a cut-off branch that warns with the completion and reasoning tokens; `SalonService.start` refuses with `STILL_FINISHING` while a paused or closed salon lands its last calls; the demo's tokens line shows reasoning.
- RED: the five new tests failed on the missing texts, the missing `reasoning_tokens` payload key and the old `ALREADY_RUNNING` answer.
- Check: `./causeurs.sh check` exit 0; 290 tests passed; golden test unchanged.
- Changed tests (as named in the plan): `test_demo.py::test_format_update` (`reasoning_tokens=5`, `20 out (5 reasoning)`), `test_the_demo_prints_each_calls_tokens` (`20 out (0 reasoning)`), `test_recorder.py::test_usage_adds_up_per_agent_and_per_salon` (`"reasoning_tokens": 0`).
- Needs a browser check: the budget and cut-off toasts in a real salon.
- Commit: "Pause on a budget error, and say why a turn failed".

### Task 5 — motivation, assumptions and the goal (2026-12-12)

- Done: `MOTIVATION_HEADER`, `ASSUMPTIONS_HEADER`, `GOAL_LINE`, `GOAL_CLEARED`, `CHANGE_TEXTS[GOAL]`; `motivation_section`/`assumptions_section` in the builder, after positions and before knowledge; the salon section's goal line follows the topic; `render_entry` renders a goal change and its clearing; `SetGoal` with `GOAL_SET`, `GOAL_SAME`, `GOAL_CLEARED_RESULT`; the engine's jump and `refresh_stretch` carry the salon's goal into the stretch; `SalonService.create_salon(goal=...)`; the demo's personas gain motivation and assumptions.
- RED: the new tests failed on the missing headings, `KeyError: SalonChange.GOAL`, the missing `SetGoal` import and the missing `goal` parameter.
- Check: `./causeurs.sh check` exit 0; 297 tests passed; golden test unchanged.
- Changed test (as named in the plan): `test_prompt_sections_keep_the_cache_order` now places `# What drives you` and `# What you take for granted` between positions and knowledge.
- Deviation: `full_agent()` in `tests/test_prompt.py` gained a motivation and an assumption, so the order test has the new headings to pin; no existing assertion changed.
- Commit: "Give agents motivation and assumptions, and salons a goal".

### Task 6 — the listen request and the listen reply (2026-12-12)

- Done: `ActionSpec.calls`; `actions/reports.py` with `REPORTS_LINE`; `ActionContext.heard`; `apply_reply(ctx, reply, call=...)` applying only that call's actions; `ReportItem` and `Reply.reports` (case-insensitive enums, relevance 0-10); `Recorder.add_report` (stream entry, then `report` status, never a salon event); `PromptSettings.listen_max_tokens=400`, `listen_max_messages=5`; `REPLY_FORMAT_HEAD` rewritten, `LISTEN_FORMAT_HEAD`, `LISTEN_GUIDE`, `LISTEN_TURN`; `reply_format` with both shapes; the listen guide after the reply format; `listen_effort`; `build_listen_request`; the fake client's listen scripts, default reports, `listen_requests`/`all_requests`.
- RED: the new tests failed on the missing `build_listen_request`, `listen_effort`, `ReportItem`, `add_report`, `listen_requests` and the new texts.
- Check: `./causeurs.sh check` exit 0; 313 tests passed; golden test unchanged.
- Changed tests (as named in the plan): `test_the_reply_format_comes_from_the_specs`, `test_prompt_sections_keep_the_cache_order` (the new head and the `# When you listen` section).
- Changed test (not named, forced by `ACTIONS` gaining `reports`): `test_actions.py::test_actions_run_message_then_reactions_then_hand` now expects `"reports"` last.
- Deviation: `build_request` and `build_listen_request` share private `_system`/`_conversation` helpers so messages 1 and 2 are made once.
- Commit: "Add the listen request and the listen reply with its reports".

### Task 7 — speaking first under the ceiling (2026-12-12)

- Done: `engine/ceiling.py` with `CallPriority` (SPEAKING 1, LISTENING 2) and `PriorityCeiling` exactly as spiked; the engine's semaphore is now `PriorityCeiling(self.options.ceiling)`; speaking turns take a `SPEAKING` slot.
- RED: the new test module failed on the missing `causeurs.engine.ceiling`.
- Check: `./causeurs.sh check` exit 0; 317 tests passed; golden test unchanged.
- Deviation: the test helper `caller` returns a small `Protocol` instead of a `Callable` so the optional `inside` event type-checks under mypy strict; the `waiting` helper reads `ceiling._waiting` to know a call is queued (no `SLF001` rule is enabled, so no `noqa`).
- Commit: "Give speaking calls the first free slot under the ceiling".

### Task 8 — every awake member listens (2026-12-13)

- Done: `_busy`/`_listeners`; `_kick`, `_listen_loop`, `_heard`, `_listen_request`, `_unheard`, `_should_listen`, `_member`, `_running`, `_wait_for_listeners`; `run_beat` waits for listeners before the pick and picks with `_busy` set; `_turn` leaves `_busy` and kicks in `finally`; `run` lands remaining listeners; `apply` kicks; the three missed-message warnings and logs; `seqs_text`; `SimulatedModelClient` answers listen calls with `{}` without using its rng or `calls`.
- RED: 13 of the 14 new tests failed on the missing listening; `test_listen_and_speaking_prompts_share_the_prefix` passed vacuously, so it gained `assert any(is_listen_request(...))` to fail first (deviation).
- Check: `./causeurs.sh check` exit 0; 331 tests passed; golden test unchanged.
- Changed tests (only because listen calls now happen): `test_demo.py::test_run_demo_prints_the_salon` (`120 * len(client.requests)` → `120 * len(client.all_requests)`); `test_engine.py::test_an_overlong_message_is_a_failed_turn` (120 → 240 tokens: Sally hears the existing line before her turn); `test_simulations.py::test_spent_agents_are_never_picked_again` (`len(spoke) == 3` → `1`; the 360 tokens are now one speaking and two listening calls).
- Deviation: `SimulatedModelClient` answers a listen call with `ChatResult("{}", 0, 0)`; the plan fixes the text but not the token figures, and zero keeps the stand-in free.
- Needs a browser check: reports arriving after each message, and the "missed" warnings when a listen call fails or is cut off.
- Commit: "Let every awake member listen, one call at a time, before the next pick".

### Task 9 — the engagement rules (2026-12-13)

- Done: `rules/engagement.py` with `EngagementSettings`, `Engagement`, `WakeCheck`, `COMMON_WORDS`, `after_hearing`, `doze_limit`, `should_doze`, `awake_state`, `content_words`, `wakes`.
- RED: `tests/test_engagement.py` (9 tests) failed on `No module named 'causeurs.rules.engagement'`.
- Check: `./causeurs.sh check` exit 0; 340 tests passed; golden test unchanged.
- Deviation: the first test applies the relevances one call at a time (`[9]` then `[1]`) so it can assert 7.0 before 4.0; the rule itself is unchanged.
- Commit: "Add the engagement, dozing and waking rules".

### Task 10 — dozing and waking in the engine (2026-12-13)

- Done: `EngineOptions.engagement`; `Recorder.dozed`/`woke`; `candidates()` leaves out dozing; `_engage` (reports of the heard messages → `after_hearing` → `set_engagement`, then doze or `awake_state`); `_awake_state` used at the end of a speaking turn, its early return and `_refresh_spent`; `_kick` wakes a dozing member on a mention, a quote or shared words, and otherwise marks its messages heard; both INFO logs.
- RED: 7 of the 8 new tests failed (dozing never happened); `test_shared_words_wake_a_dozing_agent` passed vacuously, so it gained `assert ... state == DOZING` before the post (deviation).
- Check: `./causeurs.sh check` exit 0; 348 tests passed; golden test unchanged.
- Commit: "Let agents doze on low engagement and wake by rules".

### Task 11 — the floor weighs engagement (2026-12-13)

- Done: the three `DirectorSettings` fields; `MentionFacts` and `FloorFacts.reports`; `floor_facts(salon_id, beat)`; `Candidate`'s new fields and `candidates()` filling them; `score` adds engagement, the split mention bonus, the right of reply and the minority bonus, draw last; `simulate` gains `ListenerOptions`, the listener and engagement options, listen answers, `SimulationResult` and the new report lines.
- RED: the 8 new tests failed on `MentionFacts`, the missing fields, `floor_facts(salon_id)` and `engagement_from_args`.
- Check: `./causeurs.sh check` exit 0; 356 tests passed; `test_simulations.py` unchanged.
- Changed tests (as named in the plan): `test_default_settings`; the `mentioned=True` candidates gained `mention_share=1.0`; the hand-built `FloorFacts` use `MentionFacts`; `test_engine.py`'s spent assertion; `test_simulate.py`'s unpackers and `format_report` expectations.
- Golden re-recorded, old → new (messages per agent; bursts; longest silence; two beats running; busiest to quietest):
  - 200/seed 0: 52/59/64/72 → 44/51/60/67; 46 (23%) → 20 (10%); 4 → 6; 0 → 0; 1.38 → 1.52; listen 620, dozed 0.
  - 200/seed 3/town hall: 51/48/46/55 → 48/40/57/55; 0 → 0; 10 → 12; 40 → 53; 1.20 → 1.43; listen 600, dozed 0.
  - 120/seed 7: 29/34/34/41 → 25/35/32/34; 17 (14%) → 6 (5%); 6 → 6; 2 → 0; 1.41 → 1.40; listen 366, dozed 0.
- For the reviewer: town hall's two beats running rose 40 → 53, above the plan's "phase 1 plus a few"; the stand-in now draws its reports from the same rng, so hands and mentions fall on other replies. Nobody holds the floor (ratio below 2.0 in all three).
- Commit: "Weigh engagement, the right of reply and the minority bonus on the floor".

### Task 12 — the demo shows the listening (2026-12-13)

- Done: `SalonService.agent_tokens_by_kind`; `format_update` prints a `report` as `heard #n: relevance …, stance, thread, tone`, with `, challenged` and `, moved`; `agent_state` prints `dozed off` and `is sharpening ears`, and nothing for other states; the demo's totals are `{name}: {total} (speaking …, listening …)`; the README's demo paragraph.
- RED: `test_format_update` failed on the missing report and state lines; `test_the_demo_shows_listening` on the old totals line; `test_the_totals_split_speaking_and_listening` on the missing method.
- Check: `./causeurs.sh check` exit 0; 358 tests passed; golden test unchanged.
- Deviation: the plan's parenthetical scores for the one-beat demo (3.24, 2.96, 2.22) omit the engagement term (+1.0 each); with it they are 4.24, 3.96, 3.22, and beat 1 still has one speaker, as the test asserts.
- Note: `_format_status` would have had seven returns (ruff PLR0911), so the report and state lines moved to `_format_report` and `_format_agent_state`; no `noqa` added.
- Step 4: `./causeurs.sh simulate --relevances 1,6,6,9 --beats 200` prints `Dozed off: 1 times` (Agent 1, at relevance 1, speaks only twice).
- Needs the owner: `./causeurs.sh demo --model <model> --beats 4` against the real endpoint (listen calls, their reasoning tokens and the reports visible); the container on the host with the named volume (Task 1).
- Commit: "Show listening, reports and dozing in the demo".

### Review fixes (2026-12-13)

- Fix 1: `test_a_pause_stops_listening` now has Sally, Tom and Ida, `EngineOptions(ceiling=1)`, `ScriptedDirector([[sally.id, tom.id]])` and two scripted messages; Tom's speaking call pauses the salon, and the test asserts the pause, two messages, no listen request and no listener left.
- Fix 3: the budget test uses `ceiling=2` and asserts `len(client.all_requests) == 2`. Fix 4: the always-failing-listener test asserts `get_salon(salon.id).beat == 10`. Fix 5: the paused mention test asserts Ida's woke entries are `[{"message_seq": 5}]`.
- RED: fix 1 failed with the `_should_stop()` check removed from `_listen_loop` (Ida's waiting listener started a call, so `client.listen_requests` was not empty).
- Fixes 3, 4 and 5 pass at once on unchanged code, as the review said.
- Check: `./causeurs.sh check` exit 0; 358 tests passed.
- Commit: "Make the listening tests prove the review focus".
- Fix 2: the body of `run` is in try/finally; the finally gathers the listeners that remain with `return_exceptions=True`, so the error that ended the run is still the one raised. New `test_a_failing_listener_leaves_no_listener_behind`.
- RED: fix 2 failed on `engine._listeners == {}` (Ida's listener was still pending when `run` raised).
- Check: `./causeurs.sh check` exit 0; 359 tests passed.
- Commit: "Leave no listener running when the engine stops on an error".
- Fix 6: `TRAIT_SCALE = 10` in `rules/engagement.py`, used by `doze_limit`; `RELEVANCE_MIN` and `RELEVANCE_MAX` in `cli/simulate.py`. No behaviour change; the golden test is unchanged.
- Check: `./causeurs.sh check` exit 0; 359 tests passed.
- Commit: "Name the trait scale and the relevance range".
- Fix 7: `cli/backup.py` gains `if __name__ == "__main__": sys.exit(main())`, like `cli/demo.py` and `cli/simulate.py`; `test_the_module_runs_as_a_command` checks the SQLite header and `test_the_module_says_when_the_database_is_missing` checks exit 1 and the message (the "also run it" split into its own test so each has its own `tmp_path`).
- RED: both new tests failed before the fix: `python -m causeurs.cli.backup` exited 0 with empty stdout and stderr.
- Check: `./causeurs.sh check` exit 0; 361 tests passed.
- Commit: "Run the backup module as a command".
