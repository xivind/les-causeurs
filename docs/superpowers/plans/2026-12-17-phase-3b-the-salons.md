# Phase 3b: The Salons — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-3b-salons` from `main` (`git switch -c phase-3b-salons`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. You build Tasks 1 to 4 only: everything under *The screens* is the reviewer's.

**Goal:** The salons in the browser: the overview with a tile per salon and the archive bar, a new salon (cast, mode, topic and goal, the salon's own cap), and a plain salon page that closes, archives, restores and deletes. Below them, what this plan has the builder build: the archived state, deleting a salon, the salons' summaries, the new salon from a form, and the four lifecycle moves in the salons' service. On top, built by the reviewer once the services are reviewed: the overview, the new-salon screen and the salon page.

**Architecture:** *Archived* is a fifth salon state, stored like the others (no migration). Deleting a salon deletes its row; the foreign keys' `ON DELETE` clauses remove everything tied to it (spiked: every salon-linked table cascades, and the evolution log's link is set to null). The salons' service (`services/salons.py`) is the screens' contract: `overview`, `archived`, `summary`, `add`, `close`, `archive`, `restore`, `delete`. An archived salon is read-only: the service refuses every order and every start for it.

**Tech Stack:** Python 3.11, FastAPI, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. No migration step.

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Entry and the salon overview*, *Salons and their lifecycle*, *Settings*: salon settings), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 1, 2, 3 (resources), 4, 15, 17), `docs/style-guide.md`, `docs/roadmap.md` (*Phase 3*), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-16-phase-3a-the-shell-and-the-agents.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. No migration step: `SCHEMA_VERSION` stays 5.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, a seeded `random.Random`.
- Datetimes are timezone-aware UTC. The services take time from the `Clock` they are given.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. One owner never queries another's tables: `store/salon.py` never reads `streamentry`. Imports inside `causeurs` are absolute. No new top-level package.
- **The golden test** (`tests/test_floor_golden.py`) does not change in any task. If it moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (messages, log lines, keys) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- No new command in `cli/`; the existing `python -m` tests keep passing.

## Settled with the owner (2026-12-17)

- **The salon page is read-only until phase 4.** It shows the salon (topic, goal, mode, state, tokens of its cap) and its cast, and offers close, archive, restore and delete. No start or pause from the browser: running a salon comes with the live stream in phase 4. So no salon on the host holds messages in 3b.
- **Close, archive, delete.** Closing is one-way in 3b (a closed salon resumes only from phase 5) and asks for a confirmation. Archiving files a closed salon away; restoring makes it closed again; neither asks. Deleting asks for a confirmation and is allowed for any salon that is not running: paused, closed or archived. It is offered on the salon page and in the archive list.
- **The cast is fixed until phase 4.** It is chosen on the new-salon screen; inviting and snoozing come with the live salon, where they touch the running engine.
- **A salon takes at least two agents.** A conversation needs two. The design's *Settings* changes with this plan (it said the maximum is the only limit on a cast).
- **The secrets move** (from `.env` to a secret store command) is a reminder for the owner before the app holds salons the owner cares about; not a task here.

**Calls the reviewer made inside those** (the owner may veto in review):

1. **Archived is a salon state**, `archived`, in the salon's `state` column like the others: no migration.
2. **Archiving and restoring write no stream entry and publish nothing.** They file the salon; they are not something that happened in it. Closing keeps its stream entry (as today), so the archive list's "Closed" date is when the salon was closed, and restoring does not move it.
3. **A salon's last activity** is the newest salon event (a message, a reaction, a remark, a change to the salon), else its creation. Closing, archiving and restoring are not activity. Tiles and archive rows are ordered by it, newest first.
4. **An untitled salon's tile shows "Salon 7"** (`salon_label`, as every toast already does). Titles from the utility model wait until a phase builds the utility model's jobs (noted in the roadmap).
5. **The Workspace switch** on the new-salon screen is shown greyed out until phase 6; nothing is stored for it.
6. **Topic and goal have no length limit**, as an agent's text fields in 3a; a tile shows two lines at most.
7. **Most agents and the token cap** on the new-salon form are checked as the settings are, with the same limits and texts (`check_value("salon.max_agents", …)`, `check_value("salon.token_cap", …)`).
8. **"Create and enter"** creates the salon paused and opens its page.
9. **The cast on a tile** is in invitation order by agent id, as `store.salon.cast` returns it.
10. **An agent named twice in a submitted cast counts once** (a hand-made request; checkboxes cannot repeat).

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/facts/enums.py` | domain | `SalonState.ARCHIVED` |
| `src/causeurs/facts/records.py` | domain | `SalonSummary` |
| `src/causeurs/catalog/records.py` | domain | `SALON_MIN_AGENTS` |
| `src/causeurs/texts/toasts.py` | domain | The salons' messages |
| `src/causeurs/store/salon.py` | infrastructure | `find_salon`, `all_salons`, `last_activity`, `delete_salon` |
| `src/causeurs/services/salons.py` | application | The salons' service: the screens' contract |

## Review Focus

1. **Deleting a salon removes every row of it, and nothing of another salon; its agents and their evolution log stay.** Test in Task 1. Guards: `delete_salon` deleting the one salon row (with the database's foreign keys on).
2. **A running salon, or one whose engine is still finishing, is never deleted.** Tests in Task 4. Guards: the state check and the engine check in `SalonService.delete`.
3. **An archived salon is read-only: no order and no start reaches it.** Tests in Task 4. Guards: the archived checks in `SalonService.send` and `SalonService.start`.
4. **Only a closed salon is archived, and only an archived salon is restored.** Tests in Task 4. Guards: the state checks in `archive` and `restore`.
5. **A refused new salon stores nothing.** Test in Task 3. Guards: the errors check in `SalonService.add` before `create_salon`.
6. **A cast below two or above the form's Most agents is refused.** Tests in Task 3. Guards: the two comparisons in `add`.
7. **The overview never shows an archived salon, and the archive list shows nothing else.** Test in Task 2. Guards: the state filter in `overview` and in `archived`.

---

### Task 1: The archived state and deleting a salon in the store

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/store/salon.py`
- Test: `tests/test_store.py`

**Interfaces:**
- `SalonState` gains `ARCHIVED = "archived"`, last.
- `store/salon.py`:
  - `find_salon(salon_id: int) -> SalonFacts | None`: the salon, or None when no salon has that id.
  - `all_salons() -> list[SalonFacts]`: every salon, by id.
  - `last_activity(salon_id: int) -> datetime`, docstring `When the newest salon event was written, or the salon was created if it has none.`: `MAX(SalonEvent.created_at)` of the salon, else `Salon.created_at`.
  - `delete_salon(salon_id: int) -> None`, docstring `Delete the salon; its foreign keys delete everything tied to it.`: deletes the one `Salon` row. No other code: the tables' `ON DELETE` clauses do the rest (spiked on a database migrated from step 1 to 5: `invitation`, `message`, `salonevent`, `tokenusage`, `report`, `arcstate`, `streamentry` cascade from `salon`; `mention` and `reaction` from `message`; `agentchange.salon_id` is set to null).

- [ ] **Step 1: Write the tests** in `tests/test_store.py` (the `db` fixture; `make_agent`, `make_salon`, `T0` from `factories`):
  - `test_find_salon`: a salon's id gives its facts; `find_salon(999) is None`.
  - `test_all_salons_by_id`: three salons made in the order B, A, C (by topic) come back in id order.
  - `test_last_activity_is_the_newest_event_or_the_creation`: `make_salon(created_at=T0)`: `last_activity == T0`; after `add_message` at `T0 + 5 minutes`: that time; after `add_salon_change(id, SalonChange.TOPIC, "x", T0 + 9 minutes)`: that time; another salon's later event does not count.
  - `test_an_archived_salon_keeps_its_state`: `set_state(id, SalonState.ARCHIVED)`; `get_salon(id).state is SalonState.ARCHIVED`.
  - `test_deleting_a_salon_removes_everything_of_it` (RF 1): two salons, A and B, each with Sally and Tom invited and, made through the store's functions or the table classes, at least one row in each of `message`, `mention`, `reaction`, `salonevent`, `tokenusage`, `report`, `arcstate`, and in `streamentry` one salon-level entry and one agent's entry; plus one `AgentChange` row with `salon=` A. A helper `rows_of(db, salon_id) -> dict[str, int]` counts, with SQL through `db.execute_sql`, the salon's rows in each of the nine tables (`mention` and `reaction` through their message's `salon_id`). Before: every count for A and for B is above 0. After `delete_salon(A)`: `find_salon(A) is None`; every count for A is 0; B's counts are what they were; both agents are still there (`get_agent`); the `AgentChange` row is still there and unlinked: `changes(agent_id)[0].salon_id is None` (`causeurs.store.evolution.changes`, as `tests/test_evolution.py` does).
- [ ] **Step 2: Run** them. Expected: FAIL (`find_salon` cannot be imported; no `SalonState.ARCHIVED`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove RF 1 (logged): `delete_salon`'s delete removed fails the test; and deleting every salon (`Salon.delete().execute()`) fails it on B's counts.
- [ ] **Step 5: Commit** `git commit -m "Add the archived state and deleting a salon"`.

---

### Task 2: The salons' summaries

What the overview, the archive list and the salon page show of each salon.

**Files:**
- Modify: `src/causeurs/facts/records.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_services.py`

**Interfaces:**
- `facts/records.py`, after `SalonFacts`:

```python
@dataclass(frozen=True)
class SalonSummary:
    """A salon as the overview shows it: the salon, its cast, its tokens and its times."""

    salon: SalonFacts
    cast: tuple[AgentFacts, ...]
    tokens: int
    last_activity: datetime
    closed_at: datetime | None
```

- `services/salons.py`:
  - `class SalonNotFound(Exception)`, docstring `No salon has that id.`
  - `summary(self, salon_id: int) -> SalonSummary`: raises `SalonNotFound` when `find_salon` gives None. `cast`: each `CastMember.agent` of `salon_store.cast(salon_id)`, in its order, snoozed ones included. `tokens`: `salon_tokens`. `last_activity`: `salon_store.last_activity`. `closed_at`: the `created_at` of the newest `StreamKind.SALON_STATE` entry (`entries_of_kind`) whose `data["state"]` is `"closed"`, else None.
  - `overview(self) -> list[SalonSummary]`: the summaries of every salon whose state is not `ARCHIVED`, newest `last_activity` first; on equal times, the higher id first.
  - `archived(self) -> list[SalonSummary]`: the archived ones, in the same order.

- [ ] **Step 1: Write the tests** in `tests/test_services.py` (the module's `service()` helper; `make_agent`, `make_salon`, `T0`):
  - `test_the_overview_leaves_out_archived_salons` (RF 7): salons P (paused, `created_at=T0`), C (closed, `T0 + 1 hour`), A (archived, `T0 + 2 hours`), and a message in P at `T0 + 3 hours`: `[s.salon.id for s in overview()] == [P, C]`; `[s.salon.id for s in archived()] == [A]`.
  - `test_equal_times_put_the_newer_salon_first`: two paused salons, both `created_at=T0`: the higher id first.
  - `test_a_summary`: a salon with Tom (made second) and Sally (made first) invited, Tom snoozed (`Invitation.snoozed`), usage recorded for Sally (prompt 120, completion 30) and Tom (prompt 50, completion 0): `summary(id)` has `cast` names `("Sally Fisher", "Tom Berg")`, `tokens == 200`, `last_activity == T0` (no event), `closed_at is None`.
  - `test_closed_at_is_when_it_was_closed`: a paused salon closed through `salons.send(id, Close())` at the clock's time `t1`, then the clock advanced and the salon archived with `salon_store.set_state(id, SalonState.ARCHIVED)`: `summary(id).closed_at == t1`. A salon never closed: None.
  - `test_an_unknown_salon_is_not_found`: `summary(999)` raises `SalonNotFound`.
- [ ] **Step 2: Run** them. Expected: FAIL (`SalonSummary` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove RF 7 (logged): the filter removed from `overview`, then from `archived`, each fails the test.
- [ ] **Step 5: Commit** `git commit -m "Add the salons' summaries"`.

---

### Task 3: A new salon from the form

**Files:**
- Modify: `src/causeurs/catalog/records.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_services.py`

**Interfaces:**
- `catalog/records.py`: `SALON_MIN_AGENTS = 2`, after `SALON_MAX_AGENTS`.
- `texts/toasts.py` gains, after `CAST_TOO_LARGE`:

```python
CAST_TOO_SMALL = "A salon needs at least {minimum} agents."
CAST_UNKNOWN = "An agent in this cast no longer exists."
MODE_MISSING = "Pick a mode."
SALON_CREATED = "{label} is created."
SALON_NOT_CREATED = "Not created: check the marked fields."
```

- `services/salons.py`:
  - Frozen `SalonResult`, docstring `What creating a salon did: whether it was created, the toast, the salon, and a refusal per field.`: `ok: bool`, `message: str`, `salon: SalonFacts | None = None`, `errors: Mapping[str, str] = field(default_factory=dict)`.
  - `add(self, fields: Mapping[str, str], agent_ids: Sequence[str]) -> SalonResult`, docstring `Create a salon, paused, from the new-salon form; a refused field stores nothing.` The fields: `topic`, `goal`, `mode`, `max_agents`, `token_cap` (a missing key counts as `""`). The checks, each refusal under its key in `errors`:
    - `mode`: not a `Mode` value: `MODE_MISSING`.
    - `max_agents`, `token_cap`: `int(check_value("salon.max_agents", text))` and `int(check_value("salon.token_cap", text))` (both settings are whole numbers; `int` keeps mypy strict without an ignore); a `SettingRefused` gives its text under the field's key. Most agents is held as `int | None` (None when refused) until the cast comparison.
    - `cast`, in a private helper `_check_cast(agent_ids: Sequence[str], max_agents: int | None) -> tuple[list[int], str | None]` (the ids, and the refusal or None), so `add` stays under ruff's branch limit: the ids, duplicates counted once in their first order. One that is not a whole number or not a member's id (`find_member`): `CAST_UNKNOWN`. Else fewer than `SALON_MIN_AGENTS`: `CAST_TOO_SMALL.format(minimum=SALON_MIN_AGENTS)`. Else, when `max_agents` passed its check, more than it: the existing `CAST_TOO_LARGE.format(max_agents=…, count=…)`.
    - Any refusal: `SalonResult(False, toasts.SALON_NOT_CREATED, None, errors)`, nothing stored.
    - Else `create_salon(topic.strip(), mode, ids, goal.strip(), SalonSettings(token_cap, max_agents))`, then `SalonResult(True, toasts.SALON_CREATED.format(label=toasts.salon_label(salon)), salon)` and the log line `"Salon created: %s"` with the label.
  - `create_salon` keeps its signature and behaviour (the demo and tests use it).

- [ ] **Step 1: Write the tests** in `tests/test_services.py`. Members Sally, Tom and Ana made with `make_agent`; `FIELDS = {"topic": "  Who owns a river?  ", "goal": "", "mode": "town_hall", "max_agents": "6", "token_cap": "200000"}`.
  - `test_add_creates_a_paused_salon`: `add(FIELDS, [str(sally), str(tom)])` is `SalonResult(True, "Who owns a river? is created.", <facts>, {})`; the stored salon: topic `"Who owns a river?"`, goal `""`, mode `TOWN_HALL`, state `PAUSED`, `max_agents == 6`, `token_cap == 200000`; its cast Sally and Tom; `"Salon created: Who owns a river?"` in the log (`caplog`, INFO).
  - `test_an_untitled_salon_is_named_by_its_id`: `add({**FIELDS, "topic": ""}, …)` says `f"Salon {id} is created."`.
  - `test_a_goal_is_stored`: `{**FIELDS, "goal": " A map "}`: the salon's goal and its stretch's goal are `"A map"`.
  - `test_one_agent_is_too_few` (RF 6): `[str(sally)]` gives `SalonResult(False, "Not created: check the marked fields.", None, {"cast": "A salon needs at least 2 agents."})`; `[]` the same.
  - `test_a_cast_above_the_forms_most_agents_is_refused` (RF 6): `{**FIELDS, "max_agents": "2"}` with three agents: `errors == {"cast": "A salon takes at most 2 agents; this cast has 3."}`; with two: created.
  - `test_an_agent_named_twice_counts_once`: `[str(sally), str(sally), str(tom)]`: created, cast of two.
  - `test_unknown_agents_are_refused`: `"999"`, `"x"` and the Rapporteur's id (`causeurs.store.agents.built_in(AgentKind.RAPPORTEUR).id`), each with Sally and Tom: `errors == {"cast": "An agent in this cast no longer exists."}`.
  - `test_refused_fields_store_nothing` (RF 5): `{**FIELDS, "mode": "chaos", "max_agents": "1", "token_cap": "lots"}` with Sally and Tom: `errors == {"mode": "Pick a mode.", "max_agents": "Most agents must be from 2 to 20.", "token_cap": "Salon token cap must be a whole number."}` and no cast error (the cast size is not compared with a refused Most agents); `all_salons() == []`. Second case, only the cast refused: valid `FIELDS` with `[str(sally)]`: `all_salons() == []` (with the errors check removed, this case stores a salon).
  - `test_the_form_limits_are_the_settings_limits`: `token_cap` `"9999"`: `"Salon token cap must be from 10,000 to 10,000,000."`.
- [ ] **Step 2: Run** them. Expected: FAIL (`SalonResult` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove RF 5 (the errors check removed: the stored-nothing test fails) and RF 6 (each comparison removed, each fails its test), logged.
- [ ] **Step 5: Commit** `git commit -m "Create a salon from the new-salon form"`.

---

### Task 4: Close, archive, restore, delete

**Files:**
- Modify: `src/causeurs/texts/toasts.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_services.py`

**Interfaces:**
- `texts/toasts.py` gains, after `SALON_NOT_CREATED`:

```python
ARCHIVED = "{label} is archived."
ALREADY_ARCHIVED = "{label} is already archived."
ARCHIVE_NOT_CLOSED = "Only a closed salon can be archived. Close {label} first."
RESTORED = "{label} is restored: it is closed again."
NOT_ARCHIVED = "{label} is not archived."
READ_ONLY = "{label} is archived. Restore it first."
SALON_DELETED = "{label} is deleted."
```

- `services/salons.py`. The four new methods (`close`, `archive`, `restore`, `delete`) raise `SalonNotFound` when no salon has the id; `send` and `start` keep their behaviour for an unknown id. `label` is `toasts.salon_label(salon)`.
  - `send` (changed): a salon that is `ARCHIVED` gets `OrderResult(False, toasts.READ_ONLY.format(label=label))`, whatever the order; nothing is written.
  - `start` (changed): after the existing other-salon checks, an `ARCHIVED` salon gets `OrderResult(False, toasts.READ_ONLY.format(label=label))`, next to the existing `CLOSED` refusal.
  - `close(self, salon_id: int) -> OrderResult`: `self.send(salon_id, Close())`; when it took effect, the log line `"Salon closed: %s"`.
  - `archive(self, salon_id: int) -> OrderResult`: `ARCHIVED` already: `(False, ALREADY_ARCHIVED)`; not `CLOSED`: `(False, ARCHIVE_NOT_CLOSED)`; else `salon_store.set_state(salon_id, SalonState.ARCHIVED)` (no stream entry, nothing published), `(True, ARCHIVED)`, log `"Salon archived: %s"`.
  - `restore(self, salon_id: int) -> OrderResult`: not `ARCHIVED`: `(False, NOT_ARCHIVED)`; else `salon_store.set_state(salon_id, SalonState.CLOSED)`, `(True, RESTORED)`, log `"Salon restored: %s"`.
  - `delete(self, salon_id: int) -> OrderResult`: two checks, in this order. The salon's state is in `RUNNING_STATES`: `(False, toasts.ALREADY_RUNNING.format(other=label))`. This service's engine still has it (`self._running == salon_id`; paused, its last calls landing): `(False, toasts.STILL_FINISHING.format(label=label))`. Else `salon_store.delete_salon(salon_id)`, `(True, SALON_DELETED)`, log `"Salon deleted: %s"`.

- [ ] **Step 1: Write the tests** in `tests/test_services.py`:
  - `test_close_a_paused_salon`: `close(id) == OrderResult(True, "The triangle of meaning closed.")`; state `CLOSED`; `"Salon closed: The triangle of meaning"` in the log. Again: `OrderResult(False, "The triangle of meaning is already closed.")`, no second log line.
  - `test_archive_and_restore` (RF 4): a salon made closed (`make_salon(sally, state=SalonState.CLOSED.value)`): `archive` is `(True, "The triangle of meaning is archived.")`, state `ARCHIVED`; again: `(False, "The triangle of meaning is already archived.")`; `restore`: `(True, "The triangle of meaning is restored: it is closed again.")`, state `CLOSED`; again: `(False, "The triangle of meaning is not archived.")`. No stream entry was written by either (`entries_of_kind(id, StreamKind.SALON_STATE)` unchanged), and `hub.published == []`.
  - `test_only_a_closed_salon_is_archived` (RF 4): paused: `(False, "Only a closed salon can be archived. Close The triangle of meaning first.")`, state still `PAUSED`.
  - `test_an_archived_salon_takes_no_order` (RF 3): archived: `send(id, SetTopic("x"))`, `send(id, Close())` and `close(id)` each `(False, "The triangle of meaning is archived. Restore it first.")`; topic and state unchanged; no salon event written.
  - `test_an_archived_salon_does_not_start` (RF 3): `await start(id)` is the same refusal; `running_salon_id() is None`; state `ARCHIVED`.
  - `test_delete_a_paused_salon`: `delete(id) == OrderResult(True, "The triangle of meaning is deleted.")`; `find_salon(id) is None`; `"Salon deleted: The triangle of meaning"` in the log; its agents are no longer in `invitation_counts()` (so they can be deleted). Do not call `build_in_memory` in a `db`-fixture test: it opens a new in-memory database.
  - `test_closed_and_archived_salons_are_deleted`: each deleted.
  - `test_a_running_salon_is_not_deleted` (RF 2): a salon made paused (`make_salon(sally, state=SalonState.PAUSED.value)`; `make_salon` makes a running one by default), started with the module's `WaitingClient` and `ScriptedDirector([[sally.id]])`, after `await client.started.wait()`, as `test_start_while_the_last_calls_land_says_so` does: `delete(id) == OrderResult(False, "The triangle of meaning is running. Pause or close it first.")`; the salon is still there. To end it: `send(id, Pause())`, `client.release.set()`, `await wait()`.
  - `test_a_salon_still_finishing_is_not_deleted` (RF 2): the same start, then `send(id, Pause())` while the call waits: `delete(id) == OrderResult(False, "The triangle of meaning is still finishing its last calls. Try again in a moment.")`; after `client.release.set()` and `await wait()`, `delete` succeeds.
  - `test_an_unknown_salon_is_not_found_by_any_move`: `close`, `archive`, `restore`, `delete` raise `SalonNotFound` for `999`.
- [ ] **Step 2: Run** them. Expected: FAIL (no `close`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove RF 2 (the state check removed: the running test gets the finishing text and fails; the engine check removed: the finishing test deletes the salon and fails), RF 3 (the check in `send`, then the one in `start`, each removed) and RF 4 (each state check removed), logged.
- [ ] **Step 5: Commit** `git commit -m "Close, archive, restore and delete a salon"`.
- [ ] **Step 6: Report** on the note board: "Phase 3b: built", with the head commit and the last check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

Not the builder's. Listed so the phase is whole, and so the services above are known to suffice.

- `web/salons.py`, as `web/agents.py`: `GET /salons` (the overview and the archive bar), `GET /salons/new`, `POST /salons`, `GET /salons/{id}`, `PUT /salons/{id}/state` (form field `state`: `closed` closes a salon, or restores an archived one; `archived` archives), `DELETE /salons/{id}`. `SalonNotFound` gets a 404 page as `AgentNotFound` does.
- Signing in lands on `/salons`; the header's nav: Salons, Agents, Settings (greyed until 3c).
- The overview: a tile per salon (state badge, mode, topic, goal, the cast's discs in their hues, agents, tokens of the cap, last activity), "New salon"; the archive bar below, closed until opened, with its count, each row's restore and delete. No salon yet: a line inviting the first, and, with fewer than two members, a link to make agents first.
- The new salon: topic and goal, the cast as cards to pick (with the listen-call line the sketch shows, updated as agents are picked), the five modes with their one-line descriptions, Most agents and the token cap from the stored defaults, the Workspace switch greyed; each refusal under its field; "Create and enter" opens the salon page.
- The salon page: topic, goal, mode, state, tokens of the cap, the cast; close (confirm), archive, restore, delete (confirm, naming what is lost); an archived salon says it is read-only.
- Web tests: each route behind the gate (`GATED` gains the six), each page's status and key texts, toasts in `HX-Trigger`, refusals under their fields, escaping of topic and goal. The design scan clean. Browser checks by the reviewer, then the owner, on phone and desktop widths and in both themes.
- Docs: the design's *Settings* (a cast of at least two), the roadmap (*Now*, 3b done; tile titles from the utility model to a later phase).
- The container on the host: `./causeurs.sh up`, make a salon, close, archive, restore, delete it.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: the archived state and deleting a salon in the store

- Built `SalonState.ARCHIVED`; `store/salon.py` gains `find_salon`, `all_salons`, `last_activity`, `delete_salon`.
- Tests: `test_find_salon`, `test_all_salons_by_id`, `test_last_activity_is_the_newest_event_or_the_creation`, `test_an_archived_salon_keeps_its_state`, `test_deleting_a_salon_removes_everything_of_it` (with `rows_of` and `fill_salon`) in `tests/test_store.py`. No other test changed.
- Commit: `Add the archived state and deleting a salon`.
- Check: `./causeurs.sh check` exit=0 (698 passed); the golden test unchanged.
- RF 1: fails with `delete_salon`'s delete removed (`find_salon(A)` still finds the salon); fails with `Salon.delete().execute()` on B's counts. Both restored.
- Deviations: none. Open questions: none.

### Task 2: the salons' summaries

- Built `SalonSummary` in `facts/records.py`; `services/salons.py` gains `SalonNotFound`, `summary`, `overview`, `archived`, `_summary_of`, `_summaries`, `_closed_at`.
- Tests: `test_the_overview_leaves_out_archived_salons`, `test_equal_times_put_the_newer_salon_first`, `test_a_summary`, `test_closed_at_is_when_it_was_closed`, `test_an_unknown_salon_is_not_found` in `tests/test_services.py`. No other test changed.
- Commit: `Add the salons' summaries`.
- Check: `./causeurs.sh check` exit=0 (703 passed); the golden test unchanged.
- RF 7: fails with the filter removed from `overview`, then with the filter removed from `archived`. Both restored.
- Deviations: none. Open questions: none.

### Task 3: a new salon from the form

- Built `SALON_MIN_AGENTS = 2`; the six new toasts; `SalonResult` and `SalonService.add` with `_check_cast`; `create_salon` unchanged.
- Tests: `test_add_creates_a_paused_salon`, `test_an_untitled_salon_is_named_by_its_id`, `test_a_goal_is_stored`, `test_one_agent_is_too_few`, `test_a_cast_above_the_forms_most_agents_is_refused`, `test_an_agent_named_twice_counts_once`, `test_unknown_agents_are_refused`, `test_refused_fields_store_nothing`, `test_the_form_limits_are_the_settings_limits` in `tests/test_services.py`. No other test changed.
- Commit: `Create a salon from the new-salon form`.
- Check: `./causeurs.sh check` exit=0 (712 passed); the golden test unchanged.
- RF 5: fails with `or errors` removed from `add`'s refusal check (the cast-only refusal stores a salon).
- RF 6: fails with the too-small comparison removed (one agent is created); fails with the too-large comparison removed (`create_salon` raises `SalonRefused`). All restored.
- Deviations: none. Open questions: none.

### Task 4: close, archive, restore and delete

- Built the seven toasts; `send` refuses an archived salon; `start` adds the archived refusal; `SalonNotFound` through `_salon`; `close`, `archive`, `restore`, `delete`.
- Tests: `test_close_a_paused_salon`, `test_archive_and_restore`, `test_only_a_closed_salon_is_archived`, `test_an_archived_salon_takes_no_order`, `test_an_archived_salon_does_not_start`, `test_delete_a_paused_salon`, `test_closed_and_archived_salons_are_deleted`, `test_a_running_salon_is_not_deleted`, `test_a_salon_still_finishing_is_not_deleted`, `test_an_unknown_salon_is_not_found_by_any_move` in `tests/test_services.py`. No other test changed.
- Commit: `Close, archive, restore and delete a salon`.
- Check: `./causeurs.sh check` exit=0 (722 passed); the golden test unchanged.
- RF 2: fails with the state check removed (the running test gets the finishing text); fails with the engine check removed (the finishing test deletes the salon, then an FK error). Both restored.
- RF 3: fails with the check removed from `send`, then from `start`. Both restored.
- RF 4: fails with `archive`'s archived check removed, with its closed check removed, and with `restore`'s check removed. All restored.
- Deviations: none. Open questions: none.

### Review fixes

#### Fix 1: a salon still finishing is not archived

- `SalonService.archive` refuses with `STILL_FINISHING` when `self._running == salon_id`, after the archived and closed state checks; nothing is written.
- Test: `test_a_salon_still_finishing_is_not_archived` in `tests/test_services.py`: close a paused salon while a call is in flight, archive is refused and the state stays `CLOSED`; after the call lands, archive succeeds.
- Commit: `Refuse to archive a salon still finishing its calls`.
- Check: `./causeurs.sh check` exit=0 (734 passed); the golden test unchanged.
- Mutation: the new check removed, the test fails (the archive succeeds while the call is in flight); restored.
- Deviations: none. Open questions: none.

#### Fix 2: `closed_at`'s two guards are tested

- Extended `test_closed_at_is_when_it_was_closed` with a third salon whose `SALON_STATE` entries are `closed` at T0, `closed` at T0 + 1 hour, `paused` at T0 + 2 hours, written with `add_entry`; it asserts `closed_at == T0 + 1 hour`.
- Commit: `Test that closed_at takes the newest closing`.
- Check: `./causeurs.sh check` exit=0 (734 passed); the golden test unchanged.
- Mutations: `reversed(...)` removed, the test fails (`closed_at` is T0); the `state == "closed"` filter removed (its condition forced true), it fails (`closed_at` is T0 + 2 hours). Both restored.
- Deviations: none. Open questions: none.
