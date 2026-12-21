# Phase 4c: Study It — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-4c-study-it` from the planning branch on GitHub, which holds this plan (`git fetch origin`, then `git switch -c phase-4c-study-it origin/plan-phase-4c`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. You build Tasks 1 to 5 only: everything under *The screens* is the reviewer's.

**Goal:** The salon dashboard: a panel beside the salon, for the Chair only, with the salon's figures and the Salon stream, also for closed salons. Below the screens, what this plan has the builder build: a record of the Chair's limit changes, the figures, and the stream's lines, merged from three owners' tables and paged.

**Architecture:** The Salon stream is never stored apart (decision 4). It is assembled when it is read, from the salon's stream entries, its salon events and the evolution log of its cast. Each table is read only by its owner in `store/` (decision 15), each through its own function that returns rows beyond a cursor. `services/salon_stream.py` merges them in time order. The line for each row comes from a pure function in `services/stream_lines.py`, worded from `texts/stream.py`, and never carries model text. The figures are computed from stored rows too.

**Tech Stack:** Python 3.11, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. One migration step (indexes only).

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*The salon dashboard*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 3, 4, 15, 16, 17), `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*The Glasl ceiling*, *Guardrails*, *What the Salon stream shows*), `docs/style-guide.md`, `docs/roadmap.md` (*Phase 4*), `CLAUDE.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. One migration step: `SCHEMA_VERSION` goes from 7 to 8 in Task 3 and stays there.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, `ScriptedDirector`, a seeded `random.Random`.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. **No store module reads another owner's table**: `streams.py` reads `StreamEntry` only, `evolution.py` reads `AgentChange` only, `salon.py` reads its own tables. Imports inside `causeurs` are absolute. No new top-level package.
- **The golden test** (`tests/test_floor_golden.py`) does not change in any task, and the catalogue keeps its 199 settings. If either moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (lines, keys, docstrings given here) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`), 12 branches and 6 returns (ruff).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module.
- **Existing tests change only where a task names them.** If any other existing test fails, stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- No new command in `cli/`; the existing `python -m` tests keep passing. Nothing in `web/` or `templates/` changes.

## Settled with the owner (2026-12-20)

- **The figures, in tiles:** eight small ones (Phase, Heat, Disagreement, Glasl, Messages, Calls, Tokens in, Tokens out), four columns on desktop and two on a phone, then **Tokens** across the full width. Tokens is coloured by its share of the salon's cap, as the Side bar's token bar is; Tokens in and out stay neutral. Under Tokens in, the share read from the provider's cache.
- **Glasl:** the stage of the last message the listeners reported on, with its name ("2 · Debate and polemics"), and the mode's ceiling under it. Only the text is coloured, by the ceiling: under it `ok`, at it `warning`, over it `error` (over it is when the Rapporteur remarks).
- **No chart and no table for now.** The opinion map's place stays empty until phase 5, with no heading. A per-agent table would repeat the Side bar.
- **The Salon stream** shows what happened, never what was said: messages, replies and mentions, reactions, withheld and overlong messages; agents reaching their cap, raising a hand, dozing and waking, cutting in, bursting out, being moved; the Chair's changes to the salon, the floor, the limits and the cast's settings; the salon starting, pausing and closing; phases, problems and the Rapporteur's remarks. **The rule for an agent's lines** (owner, 2026-12-20): a line for what an agent chose to do and for a change with consequences; none for the steps every message goes through, nor for a measure that drifts. Left out: reasoning, failed reports, refused reasoning, beginning to write and going back to listening (steps of every message; the typing line shows who writes), sharpening ears (too fine: it can change with every message, and the Side bar shows it), lowered hands, unmoved reports.
- **"Updated memory"** comes with memory, in phase 5. **An agent changing itself** (phase 5) will need its own line then; the evolution log already holds it.
- **Filters:** All, Messages, States, Changes, Status. "Changes" stays, not "Evolution": it holds the Chair's changes to the salon too.
- **An edit to an agent shows in every salon the agent sits in** (it applies in all of them), **and says which salon it was made from** when that is another one: the context may explain why. The evolution log stores that salon from now on.
- **Live while open,** the newest 100 lines first, "Earlier" for more; closed salons the same way.
- **The architecture check** after 4c, done by the builder (roadmap, *Between 4c and 5*).

**Calls the reviewer made inside those** (the owner may veto in review):

1. Every line ends with a full stop, so the existing texts for phases, problems and withheld messages are reused, not copied without one.
2. Disagreement is shown as a number like heat, and as none while fewer listeners take sides than the arc's `sides_min`: below it the number means nothing (dynamics spec).
3. The Glasl stage names are the spec's, the second written out as "Debate and polemics" so it is not taken for the phase *Debate*. That is the stage's English heading in the summary of the model Glasl reviewed (mediate.com, "Debates and polemics"); Glasl's German has *Debatte, Polemik*.
4. The cast's changes shown are those made from the salon's first Start to its close, to any agent in its cast. An edit made from the agents list, not from a salon, names no salon. An edit before this phase has no salon stored and names none.
5. Free-text fields (role, company, knowledge, positions, motivation, assumptions) are named without their values; every other field shows from and to.
6. A reaction's emoji is left out: it was chosen by a model.
7. The Rapporteur's message has no line of its own: its remark has one.
8. Messages counts every message in the salon, the Chair's and the Rapporteur's too; Calls counts every model call, guard calls included.

## What the spike showed (2026-12-20)

On throwaway code over simulated salons (seed 3, six agents):

- **Merging works with each owner queried apart.** Each source returns its rows beyond a cursor, newest first; `heapq.merge` gives one order. Paging 100 at a time, backwards and forwards, matched the full list exactly.
- **Lines that share an instant are kept apart by the cursor** (time, then source, then row id). With every row forced into five instants, as a fake clock leaves them, paging still lost and repeated nothing.
- **Volume:** Free floor, 40 beats: 440 entries and 59 events give 145 lines. Babylon, 300 beats: 6,353 entries and 840 events give 2,153 lines; reports are two thirds of the entries and give almost none.
- **Speed:** one page of 100 on the Babylon salon took 22 ms without an index, 8 to 9 ms with one on (salon, created_at, id). The index is Task 3's migration.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/facts/enums.py` | domain | `StreamKind.LIMIT`, `Limit`, `LineGroup`, `LineSource`, `LineKey` |
| `src/causeurs/facts/records.py` | domain | `SalonFigures`, `UsageTotals`, `RowBound`, `TimedEntry`, `TimedEvent`, `StreamCursor`, `NameSpan`, `StreamLine`, `StreamPage` |
| `src/causeurs/texts/stream.py` (new) | domain | Every line's words |
| `src/causeurs/texts/arc.py` | domain | `GLASL_STAGES` |
| `src/causeurs/engine/recorder.py`, `orders.py` | application | `limit_changed` |
| `src/causeurs/store/salon.py`, `streams.py`, `evolution.py` | infrastructure | Totals; each owner's rows beyond a cursor |
| `src/causeurs/store/migrations.py` | infrastructure | Step 8 |
| `src/causeurs/services/stream_lines.py` (new) | application | One row to one line, pure |
| `src/causeurs/services/salon_stream.py` (new) | application | The merge and the pages |
| `src/causeurs/services/salons.py` | application | `figures`, `stream`, `stream_since` |
| `tests/test_dashboard.py` (new) | — | Tasks 1 and 2 |
| `tests/test_stream_rows.py` (new) | — | Task 3 |
| `tests/test_stream_lines.py` (new) | — | Task 4 |
| `tests/test_salon_stream.py` (new) | — | Task 5 |

## Review Focus

1. **No line carries what an agent or the Chair wrote.** Tests in Task 4. Guards: every template filled from names, labels and numbers only; the free-text fields named without values; the emoji left out.
2. **Paging loses and repeats nothing, also when lines share an instant.** Tests in Tasks 3 and 5. Guards: the id comparison at an equal time in each of the three `*_beyond`; the row id `0` or `MAX_ROW_ID` the service gives each source by its place in the order.
3. **Two salons are kept apart; the cast's changes only within the salon's open time.** Tests in Tasks 3 and 5. Guards: the salon condition in `entries_beyond` and `events_beyond`; the agent and time conditions in `changes_beyond`.
4. **What is left out stays out**, and a filter shows its group only. Tests in Tasks 4 and 5. Guards: each `None` branch named in Task 4; the group check in the merge.
5. **A limit change is stored before it is published, and never reaches the agents.** Test in Task 1. Guards: the entry written in `limit_changed` before `settings_changed`; no salon event.
6. **The figures read the effective settings:** a changed Glasl ceiling and `sides_min` show at once. Test in Task 2. Guards: `_current_options()` read in `figures`.

---

### Task 1: The Chair's changes are remembered

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/orders.py`, `src/causeurs/store/evolution.py`, `src/causeurs/services/agents.py`
- Test: `tests/test_dashboard.py` (new)

**Interfaces:**
- `facts/enums.py`: `StreamKind.LIMIT = "limit"`, last in the enum. New, after `StreamKind`: `class Limit(StrEnum)` with `TOKEN_CAP = "token_cap"` and `MAX_AGENTS = "max_agents"`.
- `engine/recorder.py`, before `settings_changed`: `limit_changed(self, limit: Limit, before: int, after: int) -> None`, docstring `A limit the Chair changed: an entry of the salon's own, then the screens are told.` It writes a salon-level entry (no agent) of kind `LIMIT` with data `{"limit": limit.value, "before": before, "after": after}` at the clock's time, then calls `settings_changed()`.
- `engine/orders.py`: `_set_token_cap` and `_set_max_agents` call `recorder.limit_changed(...)` with the old value from the salon and the new one, in place of `recorder.settings_changed()`. Nothing else changes; no salon event.
- **The salon an edit came from.** `store/evolution.py`: `update_agent(agent_id, blueprint, changes, now, salon_id: int | None = None)` and `reset_agent(agent_id, blueprint, now, salon_id: int | None = None)` store `salon_id` in each record they write (today always None). `_record` has five parameters already: its `now` becomes `stamp: _Stamp`, a private frozen dataclass of `now: datetime` and `salon_id: int | None`. `add_agent` stores None. `services/agents.py`: `save(self, agent_id: int, fields: Mapping[str, str], salon_id: int | None = None) -> AgentResult` and `reset(self, agent_id: int, salon_id: int | None = None) -> OrderResult` pass it on. The route gives only a salon it has found (the agent page's `?salon=`); the service does not check it.

- [ ] **Step 1: Write the test** in `tests/test_dashboard.py`:
  - `test_a_limit_change_is_remembered` (RF 5): a salon of Sally, Tom and Ida (cap 500,000, limit 6), a `FakeClock`. `SetTokenCap(600_000)` then `SetMaxAgents(4)` through `apply_order`, the clock advanced 5 seconds between them. `streams.entries_of_kind(salon_id, StreamKind.LIMIT)` gives exactly two entries, `agent_id` None, data `{"limit": "token_cap", "before": 500000, "after": 600000}` at the start time and `{"limit": "max_agents", "before": 6, "after": 4}` 5 seconds later. The status updates are `("settings", {})` twice, as before. `salon_store.events_from(salon_id, 1)` is empty. A refused change (`SetTokenCap(600_000)` again) adds no entry.
  - Write-first: a `Hub` subclass defined in this test file (as `CheckingHub` in `tests/test_recorder.py`; tests do not import each other) whose `publish`, on a `StatusUpdate` of kind `settings`, asserts that `entries_of_kind(salon_id, StreamKind.LIMIT)` already holds the entry. A subscriber's queue would read too late to prove anything.
  - `test_an_edit_remembers_its_salon`: Sally in a salon; `agents.save(sally, fields with politeness 4, salon_id)` stores one change with that `salon_id`; `agents.save` without it, and `add_agent`, store None; `agents.reset(sally, salon_id)` stores a `RESET` with that `salon_id`. `changes(sally)` gives them in order. The existing tests of `save` and `reset` pass unchanged.
- [ ] **Step 2: Run** them. Expected: FAIL (`StreamKind` has no `LIMIT`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 5 (the entry written after `settings_changed`; the entry left out).
- [ ] **Step 5: Commit** `git commit -m "Remember the Chair's limit changes, and where an edit was made"`.

---

### Task 2: The figures

**Files:**
- Modify: `src/causeurs/facts/records.py`, `src/causeurs/store/salon.py`, `src/causeurs/texts/arc.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_dashboard.py`

**Interfaces:**
- `facts/records.py`, after `SalonView`:

```python
@dataclass(frozen=True)
class UsageTotals:
    """Every model call of a salon, summed: tokens read, of which cached, and written."""

    calls: int
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int


@dataclass(frozen=True)
class SalonFigures:
    """The dashboard's figures, as of one moment; None where no message has been measured yet."""

    phase: Phase | None
    heat: float | None
    disagreement: float | None
    stage: int | None
    ceiling: int
    messages: int
    usage: UsageTotals
    token_cap: int
```

- `store/salon.py`, after `salon_tokens`: `usage_totals(salon_id: int) -> UsageTotals` (zeros for a salon without calls), `message_count(salon_id: int) -> int`, and `last_reported_stage(salon_id: int) -> int | None`, docstring `The stage of the last message the listeners reported on; None before any.`
- `texts/arc.py`, after `PROBLEM_ENDED`:

```python
GLASL_STAGES: Mapping[int, str] = {
    1: "Hardening",
    2: "Debate and polemics",
    3: "Actions, not words",
    4: "Images and coalitions",
    5: "Loss of face",
    6: "Threat strategies",
}
```

- `services/salons.py`, after `agent_tokens_by_kind`: `figures(self, salon_id: int) -> SalonFigures`, docstring `The dashboard's figures; SalonNotFound when no salon has the id.` From `salon_store.last_state`: phase, heat and disagreement, which is None when that state's `taking_sides` is below `self._current_options().arc.sides_min`. `ceiling` is `self._current_options().presets[salon.mode].arc.glasl_ceiling`. The total is not a field: the screen sums `usage.prompt_tokens + usage.completion_tokens`, the same sum as `salon_tokens`. **`stage`** is the stage of the last state whose `stage` is above 0 (`salon_store.last_reported_stage`), None when there is none: a message nobody reported on stores 0 (`rules.arc.stage`).

- [ ] **Step 1: Write the tests** in `tests/test_dashboard.py`:
  - `test_the_figures_of_a_new_salon`: a salon of three, Free floor, nothing said. `SalonFigures(phase=None, heat=None, disagreement=None, stage=None, ceiling=4, messages=0, usage=UsageTotals(0, 0, 0, 0), token_cap=500_000)`.
  - `test_the_figures_as_stored`: one Chair message and two agent messages; usage recorded for 3 calls (prompts 1,000, 2,000 and 500; cached 0, 1,200 and 0; completions 100, 200 and 50, one of them a guard call); three arc states stored, the second `stage=2`, the last `phase=DEBATE, taking_sides=0.6, disagreement=0.7, heat=0.42, stage=0` (nobody reported on it). Expected: phase `DEBATE`, heat `0.42`, disagreement `0.7`, stage 2, messages 3, `UsageTotals(3, 3_500, 1_200, 350)`; and `prompt_tokens + completion_tokens == service.salon_tokens(salon_id)`. Another salon's calls and messages are not counted.
  - `test_the_figures_follow_the_settings` (RF 6), with parts from `build_in_memory(...)` **without** `options`, so the service reads the stored settings: the same salon, last state `taking_sides=0.4`. With default settings disagreement is None (0.4 below 0.5). After `settings.save("arc.sides_min", "0.3")` and `settings.save("mode.free_floor.glasl_ceiling", "5")`, the same `figures` call gives disagreement `0.7` and ceiling 5.
  - An unknown salon raises `SalonNotFound`.
- [ ] **Step 2: Run** them. Expected: FAIL (no `figures`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; 199 settings. Prove, logged: RF 6 (the defaults' `ArcSettings()` and the `PRESETS` mapping read in place of `_current_options()`); the salon condition in each of the two new queries removed.
- [ ] **Step 5: Commit** `git commit -m "Add the salon dashboard's figures"`.

---

### Task 3: Rows beyond a cursor, from each owner

**Files:**
- Modify: `src/causeurs/facts/records.py`, `src/causeurs/store/streams.py`, `src/causeurs/store/salon.py`, `src/causeurs/store/evolution.py`, `src/causeurs/store/migrations.py`
- Test: `tests/test_stream_rows.py` (new), `tests/test_migrations.py`

**Interfaces:**
- `facts/records.py`, after `StreamEntryFacts`:

```python
MAX_ROW_ID = 2**63 - 1


@dataclass(frozen=True)
class RowBound:
    """Rows strictly older, or strictly newer, than (at, row_id), as (created_at, id) compares."""

    at: datetime
    row_id: int
    older: bool


@dataclass(frozen=True)
class TimedEntry:
    row_id: int
    entry: StreamEntryFacts


@dataclass(frozen=True)
class TimedEvent:
    row_id: int
    created_at: datetime
    event: SalonEventFacts
```

- Three functions, one per owner, each returning at most `limit` rows beyond the bound: **newest first when `bound` is None or `bound.older`, oldest first otherwise**, ordered by (`created_at`, `id`). "Beyond" means `(created_at, id) < (at, row_id)` when older, `>` when newer, as a tuple compares: an equal `created_at` falls back to the id.
  - `store/streams.py`: `entries_beyond(salon_id: int, kinds: Collection[StreamKind], bound: RowBound | None, limit: int) -> list[TimedEntry]`; only entries of those kinds. And `timed_entries_of_kind(salon_id: int, kind: StreamKind) -> list[TimedEntry]`, oldest first: the salon's state changes are few and read whole.
  - `store/salon.py`, after `events_from`: `events_beyond(salon_id: int, bound: RowBound | None, limit: int) -> list[TimedEvent]`. And `message_authors(salon_id: int, seqs: Collection[int]) -> dict[int, int | None]`: each message with one of those numbers to its author's agent id, None for the Chair. It reads `Message` only, never `Agent`: the service turns ids into names through `agent_names()` and `CHAIR_NAME`. (`cast()` and `author_name()` already join `Agent`; that is for the architecture check after 4c, not this phase.)
  - `store/evolution.py`, after `changes`: `changes_beyond(agent_ids: Collection[int], since: datetime, until: datetime | None, bound: RowBound | None, limit: int) -> list[ChangeFacts]`; only rows of those agents with `since <= created_at`, and `created_at <= until` when `until` is given.
- **Step 8:** the three indexes, as Peewee writes them, frozen as text, and the same indexes declared in each table's `Meta.indexes` (`(("salon", "created_at", "id"), False)`; `(("agent", "created_at", "id"), False)` for `AgentChange`), so a fresh database and a migrated one match:

```python
STEP_8_SQL = (
    'CREATE INDEX "streamentry_salon_id_created_at_id" ON "streamentry" ("salon_id", "created_at", "id")',
    'CREATE INDEX "salonevent_salon_id_created_at_id" ON "salonevent" ("salon_id", "created_at", "id")',
    'CREATE INDEX "agentchange_agent_id_created_at_id" ON "agentchange" ("agent_id", "created_at", "id")',
)
```

  `_step_8` has the docstring `Indexes for reading the Salon stream a page at a time.` If `test_migrating_an_empty_database_matches_the_tables` fails on spacing, stop and log it.

- [ ] **Step 1: Write the tests** in `tests/test_stream_rows.py`, every row written at **one instant** of a `FakeClock` unless a test says otherwise:
  - `test_entries_beyond_page_through_ties` (RF 2): 7 entries in salon A (kinds `STATE`, `HAND`, `REPORT` mixed), 2 in salon B. `entries_beyond(A, {STATE, HAND, REPORT}, None, 3)` gives the 3 newest ids, newest first; repeating with `RowBound(t, last_id, older=True)` gives the next 3, then 1, then `[]`: all 7 once. Forwards from `RowBound(t, 0, older=False)` gives them oldest first, all 7 once. With kinds `{HAND}` only the hand entries come. None of B's entries ever comes (RF 3).
  - `test_events_beyond_page_through_ties` (RF 2, RF 3): the same over 5 salon events (messages and a reaction) in A and 1 in B; `created_at` and `event.seq` as stored.
  - `test_changes_beyond_keep_to_the_cast_and_the_time` (RF 3): agents Sally Fisher, Tom Baker and Ida Lund, one change each at 10:00, one each at 11:00 (all three at the same instant) and one each at 13:00: nine rows. `changes_beyond({sally, tom}, 10:30, 12:00, None, 10)` gives Sally's and Tom's 11:00 changes only, newest id first; with `until=None` it gives their four from 11:00 and 13:00; paging those four by 1 gives each once.
  - `test_message_authors`: three messages, by the Chair, Sally and Tom → `{1: None, 2: sally.id, 3: tom.id}` for seqs `{1, 2, 3}`, and `{}` for `{9}`.
  - `tests/test_migrations.py`, **existing tests change** in these places only: the six `assert migrate(db) == 7` become `== 8`; `test_a_newer_database_is_refused` inserts version 9 and expects `"The database is at schema version 9, newer than this app (8). Use a newer version of the app."`. Add `test_step_8_adds_the_indexes`: after migrating, `sqlite_master` holds the three index names.
- [ ] **Step 2: Run** them. Expected: FAIL (no such functions).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 2 (the id comparison at an equal time made `<=` in each of the three); RF 3 (the salon condition in each of the two; the agent and each time condition in `changes_beyond`).
- [ ] **Step 5: Commit** `git commit -m "Read each owner's rows a page at a time"`.

---

### Task 4: One row, one line

**Files:**
- Create: `src/causeurs/texts/stream.py`, `src/causeurs/services/stream_lines.py`
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/facts/records.py`
- Test: `tests/test_stream_lines.py` (new)

**Interfaces:**
- `facts/enums.py`, after `Limit`:
  - `class LineGroup(StrEnum)`: `MESSAGES = "messages"`, `STATES = "states"`, `CHANGES = "changes"`, `STATUS = "status"`.
  - `class LineSource(IntEnum)`: `EVENT = 0`, `CHANGE = 1`, `ENTRY = 2`; docstring `Which owner a line comes from, and its place among lines of the same instant.`
  - `class LineKey(StrEnum)`: one member per key in the table below (rows with "/" hold two), the value the member's name in lower case.
- `facts/records.py`, after `TimedEvent`:

```python
@dataclass(frozen=True)
class StreamCursor:
    """Where a line stands in the Salon stream: its time, then its source, then its row."""

    at: datetime
    source: LineSource
    row_id: int


@dataclass(frozen=True)
class NameSpan:
    """An agent's name in a line: text[start:end]."""

    start: int
    end: int
    agent_id: int


@dataclass(frozen=True)
class StreamLine:
    cursor: StreamCursor
    group: LineGroup
    key: LineKey
    text: str
    names: tuple[NameSpan, ...]


@dataclass(frozen=True)
class LineContext:
    """What a line needs besides its row: every agent's name, message authors, the salon's states."""

    names: Mapping[int, str]
    authors: Mapping[int, str]
    started_row_id: int | None
    previous_states: Mapping[int, SalonState | None]
    salon_id: int
    salon_labels: Mapping[int, str]
```

  `names` is `agent_names()` (built-ins included); `authors` maps a message's number to its author's name; `started_row_id` is the row id of the salon's first `SALON_STATE` entry with state `running` or `running_unattended` (None before the first Start); `previous_states` maps each `SALON_STATE` entry's row id to the state of the entry before it (None for the first); `salon_id` is the salon whose stream it is; `salon_labels` maps the other salons the changes name to `salon_label(salon)`.

- `services/stream_lines.py`, docstring `The Salon stream's lines: one stored row to one line in the app's own words, or none.`:
  - `event_line(timed: TimedEvent, context: LineContext) -> StreamLine | None`
  - `entry_line(timed: TimedEntry, context: LineContext) -> StreamLine | None`
  - `change_line(change: ChangeFacts, context: LineContext) -> StreamLine | None`
  
  Each line's cursor is (its time, its source, its row id). To stay within the ruff limits, dispatch by kind through a mapping of small private functions, one per kind or change. Each name an agent's name fills is a `NameSpan`, in order, with the agent's id: from the row's id where it has one, else the id in `names` whose name it is (a name no agent has gets no span). The Chair is "You" as the subject and "you" otherwise (a name equal to `CHAIR_NAME`); it gets no span. Names in a list are joined "A", "A and B", "A, B and C".
- `texts/stream.py`, docstring `The Salon stream's lines: what happened, never what was said.` Every **new** template below, as a constant named as its key in upper case; numbers with thousands commas. The existing texts the table names are not copied or aliased there: `stream_lines.py` imports them from their own modules: `PHASE_LINE`, `PHASE_NAMES`, `PROBLEM_BEGAN`, `PROBLEM_ENDED`, `PROBLEM_STATES` (`texts/arc.py`); `MESSAGE_WITHHELD`, `GUARD_FAILED` (`texts/toasts.py`) with `GUARD_RULE_NAMES` (`texts/guard.py`); `MODE_NAMES` (`texts/prompt.py`); `FIELD_LABELS`, `EFFORT_LABELS` (`texts/agents.py`).

| Key | Group | From | Line |
|---|---|---|---|
| `SENT` | messages | message event, no quote, no mentions | `{author} sent a message.` |
| `SENT_MENTIONING` | messages | the same, with mentions | `{author} sent a message, mentioning {names}.` |
| `REPLIED` | messages | message event with a quote | `{author} replied to {quoted}.` |
| `REPLIED_MENTIONING` | messages | the same, with mentions | `{author} replied to {quoted}, mentioning {names}.` |
| `REACTED` | messages | reaction event | `{author} reacted to a message from {target}.` |
| `WITHHELD` | messages | `WITHHELD` entry with a category | `MESSAGE_WITHHELD`, `{rule}` from `GUARD_RULE_NAMES` |
| `GUARD_FAILED` | messages | `WITHHELD` entry, category None | `GUARD_FAILED` |
| `TOO_LONG` | messages | `TOO_LONG` entry | `{name} skipped a turn: over the max length.` |
| `CAP_REACHED` | states | `STATE` spent | `{name} reached their token cap.` |
| `RAISED_HAND` | states | `HAND` raised | `{name} raised a hand.` |
| `DOZED` | states | `DOZED` entry | `{name} dozed off.` |
| `WOKE` | states | `WOKE` entry | `{name} woke up.` |
| `CUT_IN` | states | `INTERJECTED` entry | `{name} cut in.` |
| `BURST_OUT` | states | `BURST_OUT` entry | `{name} burst out.` |
| `MOVED` | states | `REPORT` with moved | `{name} was moved by a message from {author}.` (`authors[message_seq]`) |
| `LEFT` | changes | `CHAIR_LEFT` | `You left the salon.` |
| `RETURNED` | changes | `CHAIR_RETURNED` | `You came back.` |
| `TOPIC` / `TOPIC_CLEARED` | changes | `TOPIC`, value set / empty | `You changed the topic.` / `You cleared the topic.` |
| `GOAL` / `GOAL_CLEARED` | changes | `GOAL`, value set / empty | `You changed the goal.` / `You cleared the goal.` |
| `MODE` | changes | `MODE` | `You changed the mode to {mode}.` (`MODE_NAMES`) |
| `INVITED` | changes | `INVITED` | `You invited {name}.` (the name only: the event's value is `introduced(agent)`, the name and the role; `{name}` is the longest name in `names` that starts the value, and the role is never shown) |
| `SNOOZED` | changes | `SNOOZED` | `You snoozed {name}.` |
| `WOKEN` | changes | `WOKEN` | `You woke {name}.` |
| `FLOOR` | changes | `FLOOR` with an agent | `You gave the floor to {name}.` |
| `TOKEN_CAP` | changes | `LIMIT` token_cap | `You changed the token cap from {before} to {after}.` |
| `AGENT_LIMIT` | changes | `LIMIT` max_agents | `You changed the agent limit from {before} to {after}.` |
| `AGENT_CHANGED` | changes | change `CHANGED` by you, other fields, from this salon or none | `You changed {name}'s {field} from {before} to {after}.` |
| `AGENT_TEXT_CHANGED` | changes | change `CHANGED` by you, a free-text field | `You changed {name}'s {field}.` |
| `AGENT_RESET` | changes | change `RESET` by you | `You reset {name}.` |
| `AGENT_CHANGED_ELSEWHERE` | changes | as `AGENT_CHANGED`, made from another salon | `In {salon}, you changed {name}'s {field} from {before} to {after}.` |
| `AGENT_TEXT_CHANGED_ELSEWHERE` | changes | as `AGENT_TEXT_CHANGED`, from another salon | `In {salon}, you changed {name}'s {field}.` |
| `AGENT_RESET_ELSEWHERE` | changes | as `AGENT_RESET`, from another salon | `In {salon}, you reset {name}.` |
| `STARTED` | status | `SALON_STATE` running, the row `started_row_id` | `You started the salon.` |
| `STARTED_UNATTENDED` | status | `SALON_STATE` running_unattended, the row `started_row_id` | `You started the salon and left it to run on its own.` |
| `RESUMED` | status | `SALON_STATE` running or running_unattended, a later row, previous paused | `You resumed the salon.` (leaving or coming back at the same time has its own line, from its event) |
| `PAUSED` | status | `SALON_STATE` paused, reason chair | `You paused the salon.` |
| `PAUSED_BECAUSE` | status | `SALON_STATE` paused, another reason | `The salon paused: {reason}.` |
| `PAUSED_PLAIN` | status | `SALON_STATE` paused, no reason | `The salon paused.` |
| `CLOSED` | status | `SALON_STATE` closed | `You closed the salon.` |
| `PHASE` | status | `PHASE` entry | `PHASE_LINE` |
| `PROBLEM_BEGAN` / `PROBLEM_ENDED` | status | `PROBLEM` entry | `PROBLEM_BEGAN` / `PROBLEM_ENDED` |
| `REMARKED` | status | `REMARK` entry with a problem | `The Rapporteur remarked on {about}.` |
| `REMARKED_MIDPOINT` | status | `REMARK` entry, problem None | `The Rapporteur remarked on the halfway point.` |

  - `{field}` is the label from `FIELD_LABELS` in lower case. Free-text fields: `FREE_TEXT_FIELDS = frozenset({"role", "company", "knowledge", "positions", "motivation", "assumptions"})`, in `texts/stream.py`. `reasoning_effort` values through `EFFORT_LABELS`; whole numbers with commas; anything else as stored.
  - `PAUSE_REASONS: Mapping[PauseReason, str]` for `{reason}`: `SALON_CAP` "its token cap is reached", `BUDGET` "the model endpoint says the budget is spent", `ERROR` "something went wrong", `RESTART` "the app restarted while it was running", `BEATS_DONE` "its beats are done".
  - `REMARK_ABOUT: Mapping[Problem, str]`: `EARLY_AGREEMENT` "early agreement", `CIRCLING` "the circling", `SCATTERING` "the scattering", `OVER_CEILING` "going past the Glasl ceiling".
  - **None** (no line) for: a message by the Rapporteur; `REASONING`, `NO_REPORT`, `REASONING_REFUSED`; `STATE` composing, listening or dozing (dozing has its `DOZED` line); `HAND` lowered; `FLOOR` with no agent; `REPORT` not moved; `SALON_STATE` running after running_unattended, or running_unattended after running (leaving and returning have their lines); `STATE` sharpening_ears (it can change with every message heard, and the Side bar shows it); a change `CREATED`, or by an agent (phase 5 gives that its line).

- [ ] **Step 1: Write the tests** in `tests/test_stream_lines.py`, building rows as facts (no database), with `names = {1: "Hana Okafor", 2: "Carl Mendes", 3: "Jonas Berg", 9: "The Rapporteur"}`:
  - `test_every_line_as_worded`: one case per key in the table, parametrized, each asserting the exact text and group; the key's own text checked for every `LineKey` member, so a key without a case fails. Among them: a message by Hana quoting the Chair and mentioning Carl and Jonas → `"Hana Okafor replied to you, mentioning Carl Mendes and Jonas Berg."`; a Chair's message mentioning Carl → `"You sent a message, mentioning Carl Mendes."`; the Chair reacting to Hana → `"You reacted to a message from Hana Okafor."`; `LIMIT` 500000 to 600000 → `"You changed the token cap from 500,000 to 600,000."`; Jonas's politeness 6 to 4 → `"You changed Jonas Berg's politeness from 6 to 4."`; his reasoning effort `model_default` to `high` → `"You changed Jonas Berg's reasoning effort from Model default to High."`; his politeness changed from salon 7, labelled `"The triangle of meaning"`, seen in salon 3 → `"In The triangle of meaning, you changed Jonas Berg's politeness from 6 to 4."`, and seen in salon 7 itself → the line without "In …"; a withheld message of category hate → `"A message from Carl Mendes was withheld (guardrail: hate)."`; a paused state at the cap → `"The salon paused: its token cap is reached."`; an invitation of value `"Carl Mendes (historian)"` → `"You invited Carl Mendes."`.
  - `test_names_are_marked`: in `"Hana Okafor replied to you, mentioning Carl Mendes and Jonas Berg."` the spans are exactly `(0, 11, 1)`, `(39, 50, 2)` and `(55, 65, 3)`; "you" has none. In the invitation above, one span `(12, 23, 2)`.
  - `test_no_line_carries_what_was_written` (RF 1): rows holding the sentinel `"SECRET-7"` wherever a row holds text: a message's text and quote text, a reaction's message text and emoji (`"SECRET-7"` as the emoji), a withheld and an overlong entry's text, a reasoning entry, a topic and a goal change's value, an invitation of value `"Carl Mendes (SECRET-7)"`, a change of `positions` from `"SECRET-7"` to `"SECRET-7 too"`. No line's text contains `"SECRET-7"`.
  - `test_what_is_left_out` (RF 4): each row in the **None** list above gives `None`, parametrized.
  - `test_the_salon_starts_once`: two `SALON_STATE` rows at **the same instant**, ids 5 and 6, `started_row_id=5`: row 5 running → `STARTED`; row 6 running after paused → `RESUMED`. Row 5 running_unattended → `STARTED_UNATTENDED`; running after running_unattended → None.
- [ ] **Step 2: Run** them. Expected: FAIL (no such module).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 1 (the free-text check removed, so positions show their values; a message's text put in `SENT`); RF 4 (each of the `REPORT` not moved, `STATE` listening and Rapporteur message branches removed, one at a time).
- [ ] **Step 5: Commit** `git commit -m "Word the Salon stream's lines"`.

---

### Task 5: The stream, merged and paged

**Files:**
- Create: `src/causeurs/services/salon_stream.py`
- Modify: `src/causeurs/facts/records.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_salon_stream.py` (new)

**Interfaces:**
- `facts/records.py`, after `StreamLine`:

```python
@dataclass(frozen=True)
class StreamPage:
    """Lines of the Salon stream, newest first; more is True when the source has lines beyond them."""

    lines: tuple[StreamLine, ...]
    more: bool
```

- `services/salon_stream.py`, docstring `The Salon stream: each owner's rows merged in time order, a page at a time; never stored apart (decision 4).` `STREAM_PAGE = 100`.
  - `stream_page(salon_id: int, groups: Collection[LineGroup], cursor: StreamCursor | None, older: bool) -> StreamPage`.
  - **The order** of the whole stream is by (`at`, `source`, `row_id`) of each line's cursor. A page is the `STREAM_PAGE` lines beyond `cursor` in that order, in the `groups` asked for: the newest ones when `cursor` is None; the next older ones when `older`; the next newer ones otherwise. Lines are always returned newest first. `more` is True when at least one more line lies beyond the page in the same direction.
  - **Each source gets its own bound** from the cursor: its own `row_id` when it is the cursor's source; `MAX_ROW_ID` when it comes before the cursor's source in `LineSource` order; `0` when it comes after. Both directions use the same rule, so rows of the same instant from other sources fall on the right side.
  - **Rows that make no line, or a line of a group not asked for, are skipped**, and the source is read on in batches of `STREAM_PAGE` until it has given enough lines or ends. The stream entries are asked only for the kinds that can make a line.
  - **The cast's changes:** of the agents in the cast (`salon_store.cast`, snoozed ones included), from the first Start's time to the time of the salon's `SALON_STATE` closed entry (none while open); none before the first Start.
  - `LineContext`: `agent_names()`; `authors` from `message_authors` for the moved reports in the batch, each id through `agent_names()`, None as `CHAIR_NAME`; `started_row_id` and the evolution window's start (that row's time) from `timed_entries_of_kind(salon_id, SALON_STATE)`; `previous_states` from the same rows; `salon_labels` from `salon_store.find_salon` for each other salon a change names (a salon deleted since has its `salon_id` set to None by the store, so it names none).
- `services/salons.py`, after `figures`:
  - `stream(self, salon_id: int, groups: Collection[LineGroup], before: StreamCursor | None = None) -> StreamPage`, docstring `The Salon stream's newest lines, or the ones older than a line shown; SalonNotFound when no salon has the id.`
  - `stream_since(self, salon_id: int, groups: Collection[LineGroup], after: StreamCursor) -> StreamPage`, docstring `The lines newer than the newest one shown; when more is True the page should start over.`

- [ ] **Step 1: Write the tests** in `tests/test_salon_stream.py`. No engine runs: a helper `write_history(parts, clock, close: bool)` writes rows through `Recorder` and the stores, the `FakeClock` advanced 1 second before each row unless a test says not to. Salon A has Hana Okafor, Carl Mendes and Jonas Berg; salon B has Jonas and Eva Lindqvist; Jonas's politeness is 5. In order: A running; Hana composing (no line); Hana's message mentioning Carl; Carl's hand raised; Carl's report moved on message 1; the Chair's reaction to message 1; Jonas listening and a reasoning entry (no lines); B running; Jonas's hand raised in B; `limit_changed(TOKEN_CAP, 500_000, 600_000)` in A; A paused by the Chair; `agents.save(jonas, politeness 4, salon_id=A)`; A running; a `PHASE` entry; B closed; then, when `close`, A closed. The parts come from `build_in_memory`.
  - `test_the_whole_stream_once` (RF 2): `stream` with every group, then `before` the last line of each page until `more` is False: every line once, newest first, and the same lines as a single page with `STREAM_PAGE` patched to 1,000. `STREAM_PAGE` patched to 3, the same holds.
  - `test_ties_across_sources` (RF 2): `write_history` with the clock never advanced, so every row shares one instant; paging by 3 backwards and forwards gives each line once, and in one instant the event lines stand before the change lines, before the entry lines.
  - `test_new_lines_since`: `write_history(close=False)`; the cursor of A's newest line; then Hana's hand raised and Carl's message; `stream_since` gives exactly `"Carl Mendes sent a message."` and `"Hana Okafor raised a hand."`, in that order, `more` False. With `STREAM_PAGE` patched to 1, `more` is True.
  - `test_a_filter_shows_its_group` (RF 4): with `{LineGroup.CHANGES}` only changes come, and paging through gives every change once; with `{MESSAGES, STATUS}` no state line comes.
  - `test_two_salons_apart` (RF 3): `"Jonas Berg raised a hand."` appears in B and not in A; the edit to Jonas made from A appears in A as `"You changed Jonas Berg's politeness from 5 to 4."` and in B as `"In <A's label>, you changed Jonas Berg's politeness from 5 to 4."`; two more edits to Jonas written for this test, one before B's first Start and one after B's close but before A's, appear in A but not in B.
  - `test_a_closed_salon_has_its_stream`: after close, `stream` still gives every line, the last one `"You closed the salon."`.
  - An unknown salon raises `SalonNotFound`, for both methods.
- [ ] **Step 2: Run** them. Expected: FAIL (no such module).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 2 (the other sources' bound made always `0`; made always `MAX_ROW_ID`); RF 3 (the `until` of the closed entry dropped; the window's start dropped); RF 4 (the group check removed).
- [ ] **Step 5: Commit** `git commit -m "Merge the Salon stream and page it"`.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

Not the builder's. Listed so the phase is whole, and so the services above are known to suffice. The owner approved the sketches (*Salon-Dashboard*, *Dashboard-Phone*, *Salon-Stream*); the tiles change as settled above.

| On the page | Route | Service |
|---|---|---|
| The dashboard | `GET /salons/{id}/dashboard` | `figures`, `stream` |
| The figures, refreshed | `GET /salons/{id}/figures` | `figures` |
| The stream, a filter, Earlier | `GET /salons/{id}/stream` (`groups`, `before`) | `stream` |
| New lines | `GET /salons/{id}/stream` (`groups`, `after`) | `stream_since` |

- **The panel**, opened from More: slides over the conversation and the Side bar from the right on desktop (`min(640px, 100%)`), full screen with a way back on a phone; two tabs, *Map and statistics* and *Salon stream*.
- **The tiles** as settled: Tokens across the full width with the Side bar's colours by share of the cap (accent below 75%, `warning` from 75%, `error` from 90%); Glasl's text in `ok-text`, `warning-text` or `error-text` by the ceiling, with "ceiling 4" under it; "62% cached" under Tokens in; a tile with nothing measured yet shows a dash. Nothing below the tiles.
- **The stream:** the filter chips; each line its time (`HH:MM:SS`), its icon (by key; states with the style guide's state icons) and its text, names in their agent's hue from the spans; newest at the top; Earlier at the bottom.
- **Live:** while the panel is open, each item the page's stream receives asks for the lines since the newest shown and the figures; `more` True starts the list over. Closed, it asks for nothing.
- **The agent page** passes the salon it was opened from (`?salon=`, already resolved there) to `save` and `reset`.
- **The cursor in a URL** is the line's time, source and row id, read back by the route; a malformed one is a 400.
- **Web tests:** the routes behind the gate (`GATED`); two salons apart; a line with a name holding `<` escaped; a closed salon's stream. Browser checks by the reviewer, then the owner, at phone and desktop widths, in both themes.
- **Docs:** the style guide (the panel, the tiles, the urgency list adding the Glasl tile and the Tokens tile); the dynamics spec (*What the Salon stream shows*: the dashboard shows the figures as they are now, not over time, until the map; *The Glasl ceiling*: stage 2 as "debate and polemics", with the summary Glasl reviewed in the sources); the design's examples in they/them; the roadmap (*Now*, 4c done).
- **On the host (the owner):** the container on the real database (migration step 8), a salon with real models, the dashboard open while it runs: the tiles move, the stream keeps up, a filter, Earlier, a closed salon's stream; the cache share against the calls' cached tokens.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: The Chair's changes are remembered

- Done: `StreamKind.LIMIT` and `Limit`; `Recorder.limit_changed` stores the salon-level `LIMIT` entry then calls `settings_changed`; `_set_token_cap` and `_set_max_agents` call it; `_Stamp` and `salon_id` on `update_agent`/`reset_agent`; `AgentService.save` and `reset` take and pass `salon_id`.
- Tests: `test_a_limit_change_is_remembered`, `test_an_edit_remembers_its_salon` in `tests/test_dashboard.py` (saw them fail first).
- Reviewer's amendment 1 (Whisper, Phase 4c: plan amendment 1): tests/test_facts.py::test_new_enum_values now pins the last four StreamKind values.
- Commit: `Remember the Chair's limit changes, and where an edit was made`.
- Check: first run exit=1 (`tests/test_facts.py::test_new_enum_values` pinned the last three `StreamKind` values); after amendment 1, `./causeurs.sh check; echo "exit=$?"` → exit=0.
- RF 5: fails with the limit entry written after `settings_changed`; fails with the entry left out.
- Deviations: none. Left undone: none.

### Task 2: The figures

- Done: `UsageTotals`, `SalonFigures`; `salon_store.usage_totals`, `message_count`, `last_reported_stage`; `GLASL_STAGES`; `SalonService.figures`.
- Tests in `tests/test_dashboard.py`: `test_the_figures_of_a_new_salon`, `test_the_figures_as_stored`, `test_the_figures_follow_the_settings`, `test_the_figures_follow_the_options`, `test_the_figures_of_an_unknown_salon` (saw collection fail first).
- Reviewer's amendment 3 (Whisper, Phase 4c: plan amendment 3) replaces amendment 2: RF 6 is two tests, the stored Glasl ceiling and sides_min through EngineOptions. (The plan's `settings.save("arc.sides_min", ...)` was refused as read-only; amendment 2's `set_override` was dropped by `valid_overrides`.)
- Commit: `Add the salon dashboard's figures`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1002 passed).
- RF 6: fails with `ArcSettings().sides_min` in place of `options.arc.sides_min` (`test_the_figures_follow_the_options`); fails with `PRESETS[salon.mode]` in place of `options.presets[salon.mode]` (`test_the_figures_follow_the_settings`).
- Salon conditions: fails with `.where(TokenUsage.salon == salon_id)` removed; fails with `.where(Message.salon == salon_id)` removed.
- Deviations: RF 6 split into two tests per amendment 3. Left undone: none.

### Task 3: Rows beyond a cursor, from each owner

- Done: `MAX_ROW_ID`, `RowBound`, `TimedEntry`, `TimedEvent`; `entries_beyond`, `timed_entries_of_kind`, `events_beyond`, `message_authors`, `changes_beyond`; step 8 indexes and the matching `Meta.indexes`.
- Tests: `tests/test_stream_rows.py` (the four planned tests plus `test_timed_entries_of_kind`); `tests/test_migrations.py` updated as named (`== 8`, version 9, `test_step_8_adds_the_indexes`).
- Commit: `Read each owner's rows a page at a time`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1008 passed).
- RF 2: fails with the id comparison `<=` at an equal time in `_beyond` (entries), `_event_beyond` (events), `_change_beyond` (changes), one at a time.
- RF 3: fails with the salon condition removed in `entries_beyond` and in `events_beyond`; fails with the agent condition, the `since` condition, and the `until` condition removed in `changes_beyond`, each one at a time.
- Deviations: none. Left undone: none.

### Task 4: One row, one line

- Done: `LineGroup`, `LineSource`, `LineKey`; `StreamCursor`, `NameSpan`, `StreamLine`, `LineContext`; `texts/stream.py` (new templates, `FREE_TEXT_FIELDS`, `PAUSE_REASONS`, `REMARK_ABOUT`); `services/stream_lines.py` (`event_line`, `entry_line`, `change_line`, dispatch per kind or change, name spans, Chair as You/you).
- Tests: `tests/test_stream_lines.py` (`test_every_line_as_worded` over every `LineKey`, `test_names_are_marked`, `test_no_line_carries_what_was_written`, `test_what_is_left_out`, `test_the_salon_starts_once`); saw collection fail first (no module).
- Commit: `Word the Salon stream's lines`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1072 passed).
- RF 1: fails with the free-text check removed (`test_no_line_carries_what_was_written`); fails with the message's text put in `SENT` (same test; the sentinel list includes a plain message).
- RF 4: fails with the `REPORT` not-moved branch, the `STATE` listening branch and the Rapporteur message branch removed, each one at a time (`test_what_is_left_out`).
- Deviations: none. Left undone: none.

### Task 5: The stream, merged and paged

- Done: `StreamPage`; `services/salon_stream.py` (`STREAM_PAGE`, `stream_page`, per-source bounds, batched reading, cast-changes window, on-demand authors and salon labels); `SalonService.stream`, `stream_since`.
- Tests: `tests/test_salon_stream.py` (`test_the_whole_stream_once`, `test_ties_across_sources`, `test_new_lines_since`, `test_a_filter_shows_its_group`, `test_two_salons_apart`, `test_a_closed_salon_has_its_stream`, `test_an_unknown_salon_has_no_stream`); saw collection fail first (no module).
- Commit: `Merge the Salon stream and page it`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1079 passed).
- RF 2: fails with the other sources' bound always `0` (`test_ties_across_sources`); fails with it always `MAX_ROW_ID` (same test loops until killed after 20 s).
- RF 3: fails with the closed entry's `until` dropped (`test_two_salons_apart`); fails with the window's start dropped (same test).
- RF 4: fails with the group check removed (`test_a_filter_shows_its_group`).
- Deviations: `services/stream_lines.py` gains `ENTRY_KINDS` (from `_ENTRY_LINES`) so the stream asks only for kinds that can make a line; the plan's Files list omits it. Left undone: none. Open questions: none.

### After the owner's run (reviewer, 2026-12-21)

- The owner's exception: the reviewer built these, the skipped-turn line included though it is below the screens, as too small for a builder round. Not a precedent.
- Lost turns: `StreamKind.FAILED` (`failure`, `outburst`, `tokens`, `reasoning`), stored by `Recorder.turn_failed` before the toast; `TOO_LONG` entries carry `outburst`. Seven new line keys, worded with the toasts' texts (`texts/toasts.py`), plus `texts.stream.OUTBURST_TOO_LONG`; entries stored before this have no `outburst` and read as a turn. `_land` takes `outburst` instead of the texts. Commit `29a72bb`; check exit 0. Mutations: dropping the call's note, and a false `outburst`, each fail.
- Screens: the Phase tile's icon (`door-open`, `merge` vendored from Lucide 0.460.0, sums updated); Heat's bar; Disagreement's bar leaning from the even split. Commit `489e746`; check exit 0.
- Needs a browser check: looked at on a throwaway server (dark theme, desktop); the owner looks on the host, light theme and phone included.
