# The Architecture Fixes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First check that your copy of `main` is at the commit the start note on the note board names, then create the branch: `git fetch origin`, then `git switch --no-track -c architecture-fixes origin/main`. Do Tasks 1 to 9 in order, one commit each. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit adds this file too. Report the check's exit code (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** Every finding the owner marked *fix* in `docs/architecture-check.md` is fixed, except F3 (the engine split, its own plan). No feature, no change in how a salon behaves.

**Architecture:** Code moves to where the architecture puts it: words to `texts/`, reads of the `Agent` table to its owner, time to the injected clock, one copy of each constant and helper. The builder fixes everything below the screens (Tasks 1 to 9); the reviewer then fixes `web/` on the same branch.

**Tech Stack:** Python 3.11, FastAPI, Peewee, pytest. No new dependency.

**Spec:** `docs/architecture-check.md` (the findings), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (principles 5 to 7; decisions 3, 6, 13, 15, 16), `docs/roadmap.md` (*Between 4c and 5 — The architecture fixes*).

## Settled with the owner (2026-12-22)

1. **Names (F42–F44).** The salon owner asks the agents owner through its functions. Nothing above `store/` changes for it.
2. **The design scan (F52, F53)** moves to `tests/`, as the helper of the design test. The `tokens scan` command goes, with the test that only ran it. The check still scans on every run.
3. **The stand-in model (F4)** moves to `llm/simulated.py` and reaches the command through `wiring`, as `SystemClock` does. The simulator's statistics and report stay in its command.
4. **The resets (F8, F9)** become `PUT /agents/{agent_id}/version` with `version=first`, and `DELETE /settings/modes/{mode}/values`.
5. **One copy (F46, F47).** `RUNNING_STATES` lives in `facts/enums.py`, `TRAIT_SCALE` in `facts/records.py`.

## The reviewer's calls (the owner may veto)

- **The quiet wait (F6) is split in two.** `web/` may not import the clock (decision 15), so the wait becomes a function of the services (Task 6); the reviewer then uses it in `web/live.py`.
- **A seventh rule becomes a test:** shown words live in `texts/` (Task 9). Without it nothing proves that F10 to F41 are done, or keeps them done.
- **Two breaches the check missed are fixed too,** by the same rule: the reason a verdict without a category is refused, which the guard model reads in the repair prompt (`prompts/guard.py`), and the `tokens` command's usage and messages.
- **Words only a log or a programmer reads stay where they are:** `logger.` calls, `ValueError`, `TypeError` and `AssertionError`, and the two failure details in `engine/reply.py`, which reach nothing but the log.
- **F51 covers exact copies only.** Helpers that share a name but do different things (`report`, `a_salon`, `requests_of`, `agent_facts`, `PausingClient`, `service`) stay where they are, and so do small constants that only happen to be alike (`ROOT`, `SRC`, `SETTINGS`). The copied fixtures of the web tests are the reviewer's.

## What the spike showed (2026-12-22)

Tasks 1 to 8 were built on throwaway code against `main`, and of Task 9 the stand-in's move, `mode_in_a_sentence` and the new rule. The commands' other words (61 strings in `demo` and `simulate`) were listed by the rule, not moved. The golden test, `test_demo.py` and the saved `--help` hold most of them; Task 9 pins the rest first.

- The golden test and the prompt tests pass unchanged. Every Review Focus break fails its test.
- The simulator prints modes in the middle of a sentence ("free floor"). A second list of names was the duplicate; the golden test pins the words, so one function makes them from the one list.
- Without `store/schema.py`, a test that asks for every table sees only the modules something has imported: `test_migrations.py` passed with the others and failed alone. Task 3 imports them all.
- `nothing_runs` (Task 4) meets the made-up fault of the test it is used in, unless that fault is undone first.

## Global Constraints

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency.
- **The golden test (`tests/test_floor_golden.py`) and the prompt tests (`tests/test_prompt.py`, `tests/test_prompt_growth.py`, `tests/test_conversation.py`) do not change,** neither their files nor their results. If one fails, the change is wrong: stop if you cannot see why.
- **Every text keeps its characters.** A text that moves is the same text; one that was built with an f-string becomes a template filled with `.format`.
- Tests change only where a task names them. A changed import, or a call given a new argument the task introduces, is named by the task as a kind of change.
- In `web/`, change only the import lines Task 1 names. `cli/` is yours.
- What a task replaces, it removes, with the imports that only served it.
- `# type: ignore[attr-defined]  # Peewee adds the FK id accessor` is the way the code already reads `row.agent_id`; use it as it stands where mypy asks.

## Review Focus

Prove each by breaking, for a moment, the code it names, and log "RF n: fails with … changed".

1. **The cast keeps its order.** `test_cast_includes_snoozed_agents_by_agent_id`, which exists (Task 2). Break: the `order_by` in `cast`.
2. **An old database is migrated as before.** `test_step_2_gives_each_invitation_its_own_salons_last_message` (Task 3). Break: the `WHERE` in `STEP_2_HEARD_SQL`.
3. **The built-in agents are dated by the time given.** The added assertion in `test_step_3_adds_settings_max_agents_and_the_built_in_agents` (Task 3). Break: another datetime in `_step_3`.
4. **No item is lost to a quiet while.** `test_a_quiet_while_is_the_clocks` (Task 6). Break: `next_within` returning None always; then its sleep on `asyncio.sleep` instead of the clock.
5. **The prompts are the same, byte for byte.** `tests/test_prompt.py`, unchanged (Task 7). Break: one character in `TRAIT_LINE`, then in `QUOTING_ENTRY` (`tests/test_conversation.py`).
6. **A shown word outside `texts/` fails the check.** `test_shown_words_outside_texts_are_seen` (Task 9). Break: the exemption of docstrings; then the pattern for a single capitalised word.

## File structure

The files that are new, go, or gain an interface; each task lists all of its own.

| Path | Change |
|---|---|
| `src/causeurs/facts/enums.py`, `facts/records.py` | Hold `RUNNING_STATES` and `TRAIT_SCALE` |
| `src/causeurs/store/agents.py`, `salon.py`, `views.py` | The salon owner asks for agents and names |
| `src/causeurs/store/__init__.py`, `migrations.py` | Time given; step 2 in frozen SQL; one reader of the version |
| `src/causeurs/store/schema.py` | Removed |
| `src/causeurs/services/watch.py` | `Watch.next_within` |
| `src/causeurs/llm/simulated.py` (new) | The stand-in model |
| `src/causeurs/texts/errors.py`, `texts/demo.py`, `texts/simulate.py`, `texts/tokens.py` (new) | Start-up and call errors; each command's words |
| `src/causeurs/cli/design.py` → `tests/design_scan.py` | The design scan |
| `tests/rigs.py` (new), `tests/factories.py` | The one copy of each test helper |

---

### Task 1: One copy of each constant and of the case fold (F46, F47, F49)

**Files:** `facts/enums.py`, `facts/records.py`, `engine/orders.py`, `engine/salon_engine.py`, `services/salons.py`, `services/agents.py`, `rules/floor.py`, `rules/engagement.py`, `prompts/reply.py`, `prompts/guard.py`; imports only in `web/live.py`, `web/salons.py`. Test: `tests/test_reply.py`.

**Produces:**
- `RUNNING_STATES = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)` in `facts/enums.py`, right after `SalonState`. The four copies go; every user imports it from there, `web/live.py` and `web/salons.py` too.
- `TRAIT_SCALE = 10` in `facts/records.py`, after `START_ENGAGEMENT`. The two copies go.
- `folded(value: object) -> object` in `prompts/reply.py`: a string stripped and in lower case, anything else unchanged. The three validators (`_enum_ignores_case`, `_hand_ignores_case`, `GuardVerdict._ignores_case`) call it.

- [ ] Write `test_folded_text_ignores_case_and_space`: `folded(" Agree ") == "agree"`, `folded(None) is None`, `folded(3) == 3`. See it fail on the import.
- [ ] Make the changes. `grep -rn "RUNNING_STATES = \|TRAIT_SCALE = " src` prints two lines.
- [ ] Check, log, commit: `Keep one copy of the running states, the trait scale and the case fold`.

### Task 2: The salon owner asks for agents (F42, F43, F44)

**Files:** `store/agents.py`, `store/salon.py`, `store/views.py`. Tests: `tests/test_store.py`, `tests/test_code_rules.py`.

**Produces:** `agents_by_id(agent_ids: Collection[int]) -> dict[int, AgentFacts]` in `store/agents.py`: those agents, built-ins included; an id no agent has is left out. One query.

- `cast` reads its invitations ordered by `Invitation.agent`, then takes the agents from `agents_by_id`.
- `author_name` takes the name from `get_agent(...)`, by `message.author_id`; no author is still `CHAIR_NAME`.
- `_message_views` takes names from `agent_names()`, called once. Its two joins on `Agent` go. The reactions query selects `Reaction.author` in place of `Agent.name`; a null author is `CHAIR_NAME`.
- `Agent` stays imported in `store/salon.py` for the foreign keys only.

- [ ] Write `test_agents_by_id_leaves_out_the_unknown` in `tests/test_store.py`: with Sally and Tom stored, `agents_by_id([sally.id, 999]) == {sally.id: sally}` and `agents_by_id([]) == {}`.
- [ ] In `tests/test_code_rules.py`, `KNOWN_OWNER_BREACHES: frozenset[tuple[str, str, str]] = frozenset()`. See `test_the_tables_keep_their_owners` fail, naming both breaches.
- [ ] Make the changes. Check, prove RF 1, log, commit: `Ask the agents' owner for names`.

### Task 3: Migrations take the time and use frozen SQL (F5, F45, F50, F56)

**Files:** `store/migrations.py`, `store/__init__.py`, `wiring.py`; remove `store/schema.py`. Tests: `tests/conftest.py`, `test_migrations.py`, `test_store.py`, `test_backup.py`, `test_wiring.py`, `test_web.py`, `test_live.py`, `test_dashboard_web.py`, `test_taking_part_web.py`, `test_code_rules.py`.

**Produces:**
- `migrate(db: SqliteDatabase, now: datetime) -> int`; each step is `Callable[[SqliteDatabase, datetime], None]`; `init_db(path: str | Path, now: datetime) -> SqliteDatabase`; `open_database(data_dir: Path, now: datetime) -> SqliteDatabase`.
- `wiring.build` makes its `SystemClock` first and passes `clock.now()`; `build_in_memory` passes its clock's.
- `_step_3` writes `now`, in the format it writes today.
- `_step_2` ends with `_execute(db, STEP_2_HEARD_SQL)`; the imports of `Invitation`, `Message` and `fn` go:

```python
STEP_2_HEARD_SQL = (
    'UPDATE "invitation" SET "heard_seq" = (SELECT COALESCE(MAX("message"."seq"), 0) '
    'FROM "message" WHERE "message"."salon_id" = "invitation"."salon_id")'
)
```

- `_file_version(path)` opens a `SqliteDatabase` of its own on the file, returns `current_version(...)` of it and closes it in a `finally`. Its docstring: `The schema version in a file, read on a connection of its own.`

- [ ] Tests, named changes: every call of `migrate`, `init_db` and `open_database` gets `T0` from `factories`; the two made-up steps in `test_migrations.py` (`failing`, `breaks`) take `now: datetime`. In `test_migrating_an_empty_database_matches_the_tables`, `ALL_TABLES` becomes `BaseModel.__subclasses__()` (from `store/db.py`), so a new table is seen without a list; before it, import every module of the package (`pkgutil.iter_modules(store.__path__)` and `importlib.import_module`), or the test sees only what others imported. `uv run pytest tests/test_migrations.py` passes on its own. In `test_code_rules.py`, strike `store/schema.py` off `NO_OWNER` and the `_step_3` entry off `KNOWN_CLOCK_BREACHES`; the `web/live.py` entry stays for the reviewer.
- [ ] Write `test_step_2_gives_each_invitation_its_own_salons_last_message` (RF 2): `_a_version_1_database()`, plus a second salon (id 2) with no messages and an invitation (id 2) of agent 1 to it; after `migrate(db, T0)`, `SELECT id, heard_seq FROM invitation ORDER BY id` gives `[(1, 2), (2, 0)]`.
- [ ] Add to the step 3 test (RF 3): `SELECT DISTINCT created_at FROM agent WHERE kind != 'member'` gives `[("2026-12-05T00:00:00.000000+00:00",)]`.
- [ ] Make the changes. Check, prove RF 2 and 3, log, commit: `Give the migrations the time, and freeze step 2`.

### Task 4: Leftovers, and one copy of each test helper (F51, F54, F55)

**Files:** `services/salons.py`, `store/agents.py`; new `tests/rigs.py`; `tests/factories.py` and the tests below.

- Remove `SalonService.running_salon_id` and `create_agent`.

**Produces, in `tests/factories.py`:**
- `make_member(name: str = "Sally Fisher", **fields: Any) -> AgentFacts`: `agent_facts(make_agent(...))`. It replaces every `create_agent(...)` in `test_store.py`, `test_evolution.py` and `test_backup.py`, the profile's fields given as keywords. `test_create_agent_returns_facts_with_defaults` becomes `test_an_agent_is_read_with_its_defaults`, its assertions unchanged.
- `member(salon_id: int, agent: Agent) -> CastMember` and `report_keys() -> set[tuple[int, int]]`, moved as they are.

**Produces, in `tests/rigs.py`** (docstring: `An engine with its fakes, for the tests that run beats. Import with` and then `` `from rigs import ...`. ``):
- `Rig` (`engine`, `hub`, `clock`; `toasts()`, `kinds()`), as in `test_engine.py`.
- `rig(salon_id: int, client: FakeModelClient, director: Director, options: EngineOptions | None = None) -> Rig`. Callers that passed a salon pass its id.
- `with_director`, `PausingSpeakingClient`, `the_parts`, moved as they are.

| Test module | Its own copies go |
|---|---|
| `test_engine`, `test_cast_changes` | `Rig`, `rig`, `member` |
| `test_guard` | `Rig`, `rig`, `member`, `with_director` |
| `test_interruptions_in_the_engine` | `Rig`, `rig`, `member`, `with_director`, `report_keys` |
| `test_listening` | `Rig`, `member`, `report_keys`, `PausingSpeakingClient`. Its own `rig` keeps its signature, which takes the salon, so its callers do not change; the module does `import rigs`, and `rig` returns `rigs.rig(salon.id, client, director, options or EngineOptions(engagement=ENGAGEMENT_2B))` |
| `test_arc_in_the_engine` | `PausingSpeakingClient` |
| `test_actions`, `test_recorder` | `member` |
| `test_agent_service`, `test_settings_service` | `the_parts` |
| `test_floor`, `test_stream_lines` | `T0`: imported from `factories` |
| `test_guard`, `test_reply` | `NO_CAP`: moved to `rigs.py` as it is |

`test_floor.py` has a `member` of its own that does something else: it stays.

- [ ] In `test_services.py`, a helper takes the place of `running_salon_id() is None` in its six tests:

```python
async def nothing_runs(salons: SalonService) -> bool:
    """Whether another salon may start: it may only when no engine runs."""
    other = make_salon(make_agent("Una Rowe"), state=SalonState.PAUSED.value)
    result = await salons.start(other.id, max_beats=0)
    await salons.wait()
    return result.ok
```

  In `test_an_error_while_settling_frees_the_running_salon`, call `monkeypatch.undo()` first, or the helper meets the made-up fault. In `test_wiring.py`, `test_build_pauses_salons_left_running` becomes `async` and its last line becomes `assert (await parts.salons.start(salon.id, max_beats=0)).ok`, then `await parts.salons.wait()`.
- [ ] Prove the helper: with `self._running = None` removed from `_run`, `test_an_error_while_settling_frees_the_running_salon` fails. Log it.
- [ ] The number of tests is the same as after Task 3. Check, log, commit: `Remove leftovers and copied test helpers`.

### Task 5: The design scan leaves the commands (F52, F53)

**Files:** `git mv src/causeurs/cli/design.py tests/design_scan.py`; `cli/tokens.py`; `tests/test_design_scan.py`, `tests/test_code_rules.py`.

- `tests/design_scan.py` is unchanged, its import of `causeurs.cli.tokens` too. `test_design_scan.py` imports `scan` from `design_scan`.
- `cli/tokens.py`: `scan` leaves the docstring, `COMMANDS` and `main`, with the import inside the function.
- `run_scan` and `test_the_scan_command_runs` go: they only served the command.

- [ ] In `test_code_rules.py`, `KNOWN_COMMAND_BREACHES: frozenset[tuple[str, str]] = frozenset()`; see its test fail, naming both.
- [ ] Write `test_scan_is_no_longer_a_command` in `tests/test_tokens.py`: `run("scan").returncode == 2`. See it fail.
- [ ] Make the changes. Check, log, commit: `Move the design scan to the tests`.

### Task 6: The quiet wait takes the clock (F6, the part below the screens)

**Files:** `services/watch.py`, `services/salons.py`. Test: `tests/test_watch.py`.

**Produces:**
- `watching(hub: Hub, clock: Clock, salon_id: int, after: int)`; `Watch` takes the clock as its last argument. `SalonService.watch` keeps its signature. The three calls in `test_watch.py` pass `FakeClock()`.
- `async def next_within(self, seconds: float) -> HubItem | None` on `Watch`: `The next item, or None when that many seconds pass without one.` It races `self.next()` against `self._clock.sleep(seconds)` with `asyncio.wait(..., return_when=asyncio.FIRST_COMPLETED)`; if the item is there it wins, also when both are done; both tasks are cancelled in a `finally`. No `asyncio.wait_for`.

- [ ] Write `test_a_quiet_while_is_the_clocks` (RF 4): with nothing published, `await watcher.next_within(15.0) is None` and `clock.sleeps == [15.0]`; then publish one change and `await watcher.next_within(15.0)` returns it.
- [ ] Make the changes. `web/live.py` keeps its `_next` until the reviewer's part. Check, prove RF 4, log, commit: `Let the watch wait by the clock`.

### Task 7: The prompts' words (F34, F35, F36, and the verdict's reason)

**Files:** `texts/prompt.py`, `prompts/builder.py`, `prompts/conversation.py`, `prompts/reply.py`, `prompts/guard.py`, `engine/reply.py`. Tests: `tests/test_reply.py` (its import of `REPAIR_TEXT` only), new `tests/test_entries.py`.

**Produces, in `texts/prompt.py`, exact:**

```python
PERSONA_HEADER = "# Who you are"
NAME_LINE = "Name: {name}"
ROLE_LINE = "Role: {role}"
COMPANY_LINE = "Company: {company}"
TEMPERAMENT_HEADER = "# Your temperament\nEach trait is on a scale from 0 to 10."
TRAIT_LINE = "- {trait} {value}/10: {text}"
POSITIONS_HEADER = "# Your positions\nStances you hold and defend:"
KNOWLEDGE_HEADER = "# What you know"
SALON_HEADER = "# This salon"
TOPIC_LINE = "Topic: {topic}"
MODE_LINE = "Mode: {mode}"
MESSAGE_ENTRY = "#{seq} {author}: {text}"
QUOTING_ENTRY = '#{seq} {author} (quoting #{quote_seq} {quote_author}: "{quote}"): {text}'
REACTION_ENTRY = '{author} reacted {emoji} to #{seq} {message_author}: "{quote}"'
WITHHOLD_NEEDS_CATEGORY = "a withhold needs a category"
```

- `REPAIR_TEXT` moves there from `prompts/reply.py`, unchanged. That module's docstring becomes `The structured reply an agent returns: its schema and validation.`
- The keys of `TRAIT_TEXTS` become the fields' names (`"politeness"` and so on), as in `texts/agents.py`; the trait's word in the prompt is `FIELD_LABELS[trait]`. The names are then written once.
- Text a person or a model wrote is only ever an argument of `.format`, never part of the template: a message holding `{` must come through as it is.

- [ ] Write `test_braces_in_a_message_are_kept` in a new module, `tests/test_entries.py`: `render_entry` of a message event by Ida Holm, number 1, no quote, text `Use {name} here.`, gives `#1 Ida Holm: Use {name} here.` It passes before the change too.
- [ ] Make the changes. Check, prove RF 5, log, commit: `Move the prompts' words to texts`.

### Task 8: The app's own errors, and the Chair's "You" (F29, F37 to F41)

**Files:** new `texts/errors.py`; `texts/stream.py`, `settings.py`, `store/__init__.py`, `store/migrations.py`, `services/backup.py`, `services/stream_lines.py`, `cli/backup.py`, `cli/demo.py`, `llm/client.py`. Tests: none change; the present ones pin these texts.

**Produces, in `texts/errors.py`, exact** (docstring: `What the app says when it cannot start, copy its database or reach a model.`):

```python
NOT_SET = "{name} is not set"
SECRET_TOO_SHORT = "{name} must be at least {minimum} characters"
NO_DATABASE = "no database at {path}"
COMMAND_FAILED = "causeurs {command}: {error}"
DATABASE_UNVERSIONED = (
    "The database has tables but no schema version: it was made before phase 2a. "
    "Move the file aside and start again."
)
DATABASE_NEWER = (
    "The database is at schema version {version}, newer than this app ({known}). "
    "Use a newer version of the app."
)
STEP_BROKE_A_KEY = "Step {step} broke a foreign key: {rows}"
DATABASE_REFUSED = "{path}: {error}"
CALL_TIMED_OUT = "timed out"
CALL_STATUS = "HTTP {status}"
CALL_OVER_BUDGET = "HTTP {status} (budget)"
CALL_NOT_CONNECTED = "connection failed ({reason})"
```

- `CHAIR_SUBJECT = "You"` and `CHAIR_OBJECT = "you"` in `texts/stream.py`, used by `_name_atom`.

- [ ] Make the changes; the texts are pinned by `test_settings.py`, `test_wiring.py`, `test_migrations.py`, `test_backup.py`, `test_model_client.py`, `test_agent_service.py` and `test_stream_lines.py`. Break `CALL_OVER_BUDGET` and `CHAIR_OBJECT` for a moment and log which test fails.
- [ ] Check, log, commit: `Move the app's error texts to texts`.

### Task 9: The stand-in model and the commands' words (F4, F31, F32, F33)

**Files:** new `llm/simulated.py`, `texts/demo.py`, `texts/simulate.py`, `texts/tokens.py`; `texts/prompt.py`, `cli/simulate.py`, `cli/demo.py`, `cli/tokens.py`, `wiring.py`. Tests: `tests/test_simulate.py`, `tests/test_demo.py` (imports, and the pins below), `tests/test_code_rules.py`.

**Produces:**
- `llm/simulated.py`: `ListenerOptions`, `SpeakerOptions`, `SimulatedModelClient` and `_choose`, with `RELEVANCE_MIN` and `RELEVANCE_MAX`, moved as they are, but for one line: `self._levels[name]` in place of `.get(name, DEFAULT_RELEVANCE)`, since every listener is one of the names given; a request that names no one is a fault, and now fails. `wiring` hands on the first three in its `__all__`; `cli/simulate.py` imports them from `wiring`. `DEFAULT_RELEVANCE` stays in the command, for its option.
- `OUTBURST_TEXT = "Outburst "` in `texts/simulate.py`, used by the stand-in and by the command's figures.
- `mode_in_a_sentence(mode: Mode) -> str` in `texts/prompt.py`: the name from `MODE_NAMES`, in lower case, except Babylon, Montaigne and Chair-led, which keep their capitals. The three are held in a constant and looked up there, never compared with `Mode.X`: `test_no_code_branches_on_the_mode` forbids that. It replaces the simulator's own `MODE_NAMES`.
- Every other word the three commands print or show in `--help` goes to `texts/demo.py` (with `DEFAULT_TOPIC` and `PERSONAS`), `texts/simulate.py` and `texts/tokens.py` (the usage, which is no longer the module's docstring, and the two messages of `check`). Each `prog` moves too. The names of these constants are yours: each says what its line says. The rule below is a floor, not the list: it does not see single words with a colon and a space (`Bursts: `, `Salon: `), `missing `, or the table's heading, and those move too. The made-up names and lines, `Agent {index}` and `Line {n}`, are data, and stay. Option names and format widths stay in the command.
- In `tests/test_code_rules.py`, the rule. `WORDS`, `WORDS_ELSEWHERE` and `WORDS_READ` exact:

```python
WORDS = re.compile(r"[a-z]{2,} [A-Za-z(]|^ ?[A-Z][a-z]+[.:]?$|^ [a-z]{2,}")
WORDS_ELSEWHERE = ("texts/", "actions/", "names.py", "store/migrations.py", "web/")
WORDS_READ = frozenset(
    {
        ("cli/tokens.py", ": written from tokens.json by python -m causeurs.cli.tokens css */"),
        ("cli/tokens.py", "@media (prefers-color-scheme: dark) {"),
        ("engine/reply.py", "cut off"),
        ("engine/reply.py", "empty response (finish_reason: "),
        ("llm/simulated.py", "You are listening, "),
        ("llm/simulated.py", "You are listening, (.+?)\\. New: ([^.]*)\\."),
        ("llm/simulated.py", "provoked you, "),
    }
)
```

  `_word_breaches(sources: Mapping[str, str]) -> set[tuple[str, str]]`: every string constant that `WORDS` finds, as `(path, value)`; paths starting with one of `WORDS_ELSEWHERE` are skipped (`web/` until the reviewer's part). Not counted: a string that is a statement of its own (a docstring), anything inside a call of `logger.<level>`, `TypeVar`, `TypeError`, `ValueError` or `AssertionError`, and an assignment to `__all__`. The pieces of an f-string are constants, and count.

- [ ] Before any change, keep the help: `COLUMNS=100 uv run python -m causeurs.cli.demo --help > /tmp/demo-help.txt`, and the same for `simulate` and for `tokens` with no argument (its usage, on stderr). Keep the demo's data too: `uv run python -c "from causeurs.cli.demo import DEFAULT_TOPIC, PERSONAS; print(repr((DEFAULT_TOPIC, PERSONAS)))" > /tmp/demo-data.txt`.
- [ ] Before any change, pin what no test holds, and see each pass: in `tests/test_demo.py`, the last assertion of `test_main_needs_the_model_endpoint` becomes exact (`capsys.readouterr().err == "causeurs demo: CAUSEURS_MODEL_BASE_URL is not set\n"`), and `test_an_interrupted_demo_says_so` (`causeurs.cli.demo.build` patched to return `None`, `run_demo` patched with a plain function that raises `KeyboardInterrupt`: `main` returns 130 and stderr is `Stopped.` and a line break); in `tests/test_simulate.py`, `test_report_says_when_someone_never_spoke` also asserts that the report's lines hold `Busiest to quietest: someone never spoke`.
- [ ] Write `test_shown_words_outside_texts_are_seen` (RF 6): these made-up modules give exactly `{("engine/c.py", " spoke first"), ("engine/c.py", "Paused")}`:

```python
{
    "texts/a.py": 'HELLO = "All is well"\n',
    "actions/a.py": 'SHAPE = "say it here"\n',
    "engine/b.py": (
        '"""A docstring of words."""\n\n'
        'T = TypeVar("Parsed")\n__all__ = ["Parts"]\n'
        'SQL = "SELECT 1 FROM agent"\nSTATE = "running_unattended"\n\n'
        "def f(name):\n"
        '    """More words here."""\n'
        '    logger.info("Salon paused: %s", name)\n'
        '    raise ValueError("not a value here")\n'
    ),
    "engine/c.py": 'def f(n):\n    return f"{n} spoke first"\n\nSTATE = "Paused"\n',
}
```

- [ ] Write `test_shown_words_live_in_texts`: `_word_breaches(_sources(SRC, SRC)) == WORDS_READ`. See it fail, naming only the commands (and `llm/simulated.py` missing). If it names anything else, Task 7 or 8 left a word behind: stop.
- [ ] Write `test_a_mode_in_a_sentence` in `tests/test_simulate.py`: `free floor`, `town hall`, `Babylon`, `Montaigne`, `Chair-led`.
- [ ] Make the changes. The three helps and the demo's data (now imported from `texts/demo.py`) are the same, byte for byte (`cmp`; log it).
- [ ] Check, prove RF 6, log, commit: `Move the stand-in model and the commands' words out of the commands`.

---

## The reviewer's part: `web/`, on the same branch

Built after the review of Tasks 1 to 9, with tests, and looked at in a browser.

- **F6:** `web/live.py` calls `watch.next_within(QUIET_SECONDS)`; `_next` goes, and the last entry of `KNOWN_CLOCK_BREACHES`.
- **F8, F9:** `PUT /agents/{agent_id}/version` (`version=first`; anything else is refused) and `DELETE /settings/modes/{mode}/values`, with their two buttons and the tests that name the old routes. The old routes go.
- **F10 to F28:** the words to `texts/`; icons and CSS classes stay. `"web/"` leaves `WORDS_ELSEWHERE`, and only markup joins `WORDS_READ`.
- **F30:** the app's title goes. **F48:** one accessor per service, in one module.
- **F51, web tests:** the copied `parts`, `chair`, `agents` and `recorder`, with `PASSWORD` and `HTMX`.
- `docs/architecture-check.md` gets a closing line, the architecture (decision 13) the new rule, the roadmap its *Now*.

## Progress log

The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, each Review Focus proof, any deviation and why, anything left undone, open questions.

### Task 1 — done (2026-12-22)

- Moved `RUNNING_STATES` to `facts/enums.py` and `TRAIT_SCALE` to `facts/records.py`; added `folded` in `prompts/reply.py` and used it in all three validators. Imports updated in `web/live.py` and `web/salons.py` only.
- `test_folded_text_ignores_case_and_space` failed on import, then passed.
- Check: `./causeurs.sh check` exit 0 (1138 passed).
- Commit: Keep one copy of the running states, the trait scale and the case fold.
- Deviation: none. Open questions: none.

### Task 2 — done (2026-12-22)

- Added `agents_by_id`; `cast` uses it ordered by `Invitation.agent`; `author_name` uses `get_agent` by `author_id`; `_message_views` calls `agent_names()` once and drops both `Agent` joins. `KNOWN_OWNER_BREACHES` is empty.
- `test_agents_by_id_leaves_out_the_unknown` failed on import, then passed; `test_the_tables_keep_their_owners` failed naming both breaches, then passed.
- RF 1: fails with the `order_by` in `cast` removed (`assert [4, 3] == [3, 4]`).
- Check: `./causeurs.sh check` exit 0 (1139 passed).
- Commit: Ask the agents' owner for names.
- Deviation: none. Open questions: none.

### Task 3 — done (2026-12-22)

- `migrate`, `init_db`, `open_database` take `now`; steps take `(db, now)`; `_step_3` writes `now.isoformat(timespec="microseconds")`; step 2 ends with `STEP_2_HEARD_SQL`; `_file_version` uses its own `SqliteDatabase` and `current_version`; `wiring.build` makes `SystemClock` first. `store/schema.py` removed; tests pass `T0` and the table test imports every store module and uses `BaseModel.__subclasses__()`.
- RF 2: fails with the `WHERE` in `STEP_2_HEARD_SQL` removed (`[(1, 2), (2, 2)] != [(1, 2), (2, 0)]`).
- RF 3: fails with `now.replace(day=6)` in `_step_3` (`2026-12-06… != 2026-12-05…`).
- Check: `./causeurs.sh check` exit 0 (1140 passed).
- Commit: Give the migrations the time, and freeze step 2.
- Deviation: none. Open questions: none.

### Task 4 — done (2026-12-22)

- Removed `SalonService.running_salon_id` and `create_agent`; added `make_member`, `member`, `report_keys` to `tests/factories.py`; created `tests/rigs.py` with `Rig`, `rig`, `with_director`, `PausingSpeakingClient`, `the_parts`, `NO_CAP` and moved each module's copies per the table (`test_listening` keeps its own `rig` delegating; `test_floor`'s own `member` stays).
- `test_services.py` uses `nothing_runs` in its six tests and calls `monkeypatch.undo()` in the error-settling test; `test_build_pauses_salons_left_running` is async and checks that another salon starts.
- Helper proof: with `self._running = None` removed from `_run`, `test_an_error_while_settling_frees_the_running_salon` fails at `assert await nothing_runs(salons)`.
- Check: `./causeurs.sh check` exit 0 (1140 passed).
- Commit: Remove leftovers and copied test helpers.
- Deviation: in `test_a_salon_whose_beats_are_done_is_paused`, `nothing_runs` comes after the `caplog.records` assertion, because the helper logs an INFO line and `test_demo` leaves the `causeurs` logger at INFO. Open questions: none.

### Task 5 — done (2026-12-22)

- Moved `cli/design.py` unchanged to `tests/design_scan.py`; `test_design_scan.py` imports `scan` from `design_scan` and loses `run_scan` and `test_the_scan_command_runs`. `cli/tokens.py` drops `scan` from its docstring, `COMMANDS` and `main`, and the inner import.
- `KNOWN_COMMAND_BREACHES` is empty; its test failed naming both `cli/design.py` breaches first. `test_scan_is_no_longer_a_command` failed with `assert 0 == 2` first.
- Check: `./causeurs.sh check` exit 0 (1140 passed).
- Commit: Move the design scan to the tests.
- Deviation: none. Open questions: none.

### Task 6 — done (2026-12-22)

- `watching` takes the clock second; `Watch` takes it last; `SalonService.watch` passes `self._clock`; `test_watch.py` passes `FakeClock()` to its three `watching` calls. `Watch.next_within` races `next()` and `clock.sleep()` with `asyncio.wait` and cancels both in `finally`.
- `test_a_quiet_while_is_the_clocks` failed first with `TypeError: watching() got multiple values for argument 'after'`.
- RF 4: fails with `next_within` returning `None` always (`assert None == SalonUpdate(...)`); fails with its sleep on `asyncio.sleep` instead of the clock (`assert [] == [15.0]`).
- Check: `./causeurs.sh check` exit 0 (1141 passed).
- Commit: Let the watch wait by the clock.
- Deviation: none. Open questions: none.

### Task 7 — done (2026-12-22)

- Added the prompt words and `REPAIR_TEXT` to `texts/prompt.py`; `TRAIT_TEXTS` keys are field names and the builder prints `FIELD_LABELS[trait]`. `prompts/builder.py`, `conversation.py` and `guard.py` use the templates; `engine/reply.py` imports `REPAIR_TEXT` from `texts.prompt`; `test_reply.py` changes only that import. New `tests/test_entries.py` pins braces in a message.
- `test_braces_in_a_message_are_kept` passed before the change, as planned.
- RF 5: fails with `;` for `:` in `TRAIT_LINE` (`test_persona_temperament_positions_and_knowledge_texts`), and with `;` in `QUOTING_ENTRY` (`test_render_entry_formats`).
- Check: `./causeurs.sh check` exit 0 (1142 passed).
- Commit: Move the prompts' words to texts.
- Deviation: none. Open questions: none.

### Task 8 — done (2026-12-22)

- Added `texts/errors.py` with the exact texts; used in `settings.py`, `store/__init__.py`, `store/migrations.py`, `services/backup.py`, `cli/backup.py`, `cli/demo.py` and `llm/client.py`. `CHAIR_SUBJECT` and `CHAIR_OBJECT` are in `texts/stream.py`, used by `_name_atom`. No test changed.
- `CALL_OVER_BUDGET` broken: `test_a_litellm_budget_error_is_a_budget_error` and `test_payment_required_is_a_budget_error` fail (`HTTP 402 over budget` vs `HTTP 402 (budget)`).
- `CHAIR_OBJECT` broken: `test_every_line_as_worded[replied_mentioning]` and `test_names_are_marked` fail (`yourself` vs `you`).
- Check: `./causeurs.sh check` exit 0 (1142 passed).
- Commit: Move the app's error texts to texts.
- Deviation: none. Open questions: none.

### Task 9 — done (2026-12-22)

- Moved the stand-in model to `llm/simulated.py` (`self._levels[name]`); `wiring` re-exports `ListenerOptions`, `SimulatedModelClient`, `SpeakerOptions`. `OUTBURST_TEXT` in `texts/simulate.py`; `mode_in_a_sentence` and `CAPITALISED_MODES` in `texts/prompt.py`. Command words in `texts/demo.py`, `texts/simulate.py`, `texts/tokens.py`; `cli/tokens.py` usage is no longer its docstring. `WORDS`, `WORDS_ELSEWHERE`, `WORDS_READ` and `_word_breaches` in `tests/test_code_rules.py`.
- Pins added first (`test_an_interrupted_demo_says_so`, exact demo error, `Busiest to quietest: someone never spoke`) and passed. `test_shown_words_live_in_texts` failed first naming only the commands and the three missing `llm/simulated.py` strings. `test_a_mode_in_a_sentence` failed on import, then passed.
- RF 6: fails with the docstring exemption removed (`engine/b.py` docstrings extra); fails with the single-capitalised-word pattern removed (missing `('engine/c.py', 'Paused')`).
- Three helps and demo data compared with `cmp`: all identical byte for byte.
- Check: `./causeurs.sh check` exit 0 (1146 passed).
- Commit: Move the stand-in model and the commands' words out of the commands.
- Deviation: none. Open questions: none.

### Review of Tasks 1 to 9, and the reviewer's part — done (2026-12-22)

- Review: no fixes for the builder. The plan's text is unchanged; the golden and prompt tests are unchanged; the exact texts match by script; the demo's and the simulator's output is the same as on `main`. The RF breaks fail their tests, and so do most breaks the plan did not name. Tests added for three that survived: `_file_version`, the built-ins in `agents_by_id`, `WITHHOLD_NEEDS_CATEGORY`.
- F8, F9: `PUT /agents/{agent_id}/version` (`version=first`, anything else 422) and `DELETE /settings/modes/{mode}/values`.
- F6: `Watch.next_within` in `web/live.py`; `KNOWN_CLOCK_BREACHES` is empty.
- F10 to F28: words in `texts/salon.py`, `settings.py`, `agents.py`, `session.py` (new) and `toasts.py`. Icons and classes stay. The salon's label and the Chair's "You" had a copy in `texts/` already; the copies went. `"web/"` left `WORDS_ELSEWHERE`; five pieces of markup joined `WORDS_READ`.
- F30: the title is gone. F48: `web/access.py`. F51: `tests/web_rigs.py`, and the fixtures `clock`, `parts`, `web` and `chair` in `conftest.py`.
- 109 answers of the web app compared with `main`: only the two reset buttons' requests differ, and a line of white space. Looked at in a browser at phone and desktop widths, in both themes; both resets pressed.
