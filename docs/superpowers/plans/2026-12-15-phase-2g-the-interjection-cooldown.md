# Phase 2g: The Interjection Cooldown — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-2g-cooldown` from `main` (`git switch -c phase-2g-cooldown`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** A blunt contrarian no longer takes the floor whenever it disagrees. An agent who cut in may cut in again only after `interjection_cooldown` messages, as an agent who burst out waits `outburst_cooldown` messages. Along with it, phase 2f's first note for later: a repair call is reserved under the salon's cap like any other call, so the cap holds.

**Architecture:** A cut-in's stream entry gains the message it cut in on, as an outburst's already does. At the pick, the engine reads each agent's last cut-in from those entries and hands them to `interjectors` with the salon's newest message number (`CutInHistory`); the rule lets an agent cut in again only when enough messages have passed since the one it last cut in on. The repair call, made inside `engine/reply.py`, reserves its tokens through a `RepairBudget` the engine passes in (its own `_may_start` and a new `_release`); a repair that does not fit is not made.

**Tech Stack:** Python 3.11, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. No migration: the new key lives in an existing JSON column.

**Spec:** `docs/roadmap.md` (*Phase 2g*; *Phase 2f*, notes for later), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 7 and 17), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-15-phase-2f-the-arc.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. No migration step.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly. Datetimes are timezone-aware UTC.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. `cli/` never imports `store`. Imports inside `causeurs` are absolute.
- **The golden test** (`tests/test_floor_golden.py`) changes in exactly two tasks: Task 1 (the nine `Director:` lines) and Task 2 (one new case). No other figure in the nine existing cases changes in any task: none of the Free floor cases has a blunt agent, Town hall and Montaigne have no cut-ins, and Babylon's cooldown is 0. If one moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (labels, explanations, printed lines, log lines, keys) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- **A command is tested as it is run** (`CLAUDE.md`): the existing `python -m` tests of `demo` and `simulate` keep passing.

## Settled with the owner (2026-12-15)

- **The clock counts from the message cut in on**, as the outburst cooldown counts from the message that provoked the outburst. A clock counted from the agent's last message of any kind (`Candidate.waited`) was rejected: every ordinary turn restarts it, so at 5 it allowed no cut-in at all in 200 beats.
- **`interjection_cooldown` defaults to 5 in `DirectorSettings`**, as `outburst_cooldown` does, so a mode where cut-ins are switched on later has a cooldown too. **Babylon sets 0**: it stays chaotic. Editable, 0 to 50.
- **The figures** (the reviewer's spike: `simulate`, 200 beats, Free floor, the real report shares, an agent with politeness 2 and contrarianism 9 as Agent 2; each cell is the ratio of the busiest to the quietest agent's messages, then the cut-ins):

  | Seed | Cooldown 0 (today) | 3 | 5 |
  |---|---|---|---|
  | 0 | 2.52, 158 (166 vs 66 messages) | 1.48, 51 | 1.45, 32 (80 vs 55) |
  | 1 | 2.72, 166 | 1.54, 48 | 1.43, 37 |
  | 2 | 2.64, 168 | 1.54, 51 | 1.56, 39 |
  | 3 | 2.53, 167 | 1.63, 52 | 1.55, 32 |
  | 4 | 2.73, 165 | 1.57, 54 | 1.56, 31 |

  The roadmap's *Done when* (no more than about twice the quietest agent) holds at 5 on every seed. With no blunt agent the ratio is already 1.30 (intensity alone). Babylon's golden case at 0, 3 and 5: 2.25, 1.40, 1.36.
- **The repair call is reserved** (2f's note 1: a Montaigne run ended at 60,364 of its 60,000 tokens). A repair that would pass the cap is not made, and the salon pauses at its cap. 2f's note 2 (*forks* reported often) waits for more runs.

**Calls the reviewer made inside those** (the owner may veto in review):

1. **The count at the pick.** The pick comes before the message to cut in on exists, so the rule counts the messages since the one the agent last cut in on, up to the newest message in the salon at the pick. The agent's own cut-in is usually one of them, so a cooldown of 1 rarely holds anyone back (only after a cut-in that wrote nothing).
2. **Entries from before 2g are skipped.** A cut-in stored before this phase holds only its beat; it counts as no cut-in. The owner's database has such entries from the 2c to 2f demos.
3. **The demo says what is cut in on**: `    Tom Berg cuts in on #2`, as an outburst says `is provoked by #2`. The status payload gains `message_seq`.
4. **The repair's reservation is a required parameter** of `get_reply` and `get_verdict`, so a call site that forgets it does not type-check. A refused repair returns the first attempt's failure (*invalid*); the two log lines lose "after one repair attempt", which would no longer always be true. A guard whose repair is refused fails closed, as with any invalid verdict.
5. **A pause stops a repair too.** `_may_start` refuses any call once the salon is not running, so a repair asked for after the Chair pauses is not made, and the turn ends as an invalid reply, with its toast. Before, the repair went ahead. Decision 17 says a pause stops new calls at once; a repair is one.
6. **The architecture's decision 7** says a repair is made "if it fits under the salon's cap" (the reviewer edits it with this plan).

## New setting

| Text key | Min | Max | E | Label | Explanation |
|---|---|---|---|---|---|
| `mode.interjection_cooldown` | 0 | 50 | E | Interjection cooldown | How many messages must pass after the one an agent cut in on before it cuts in again; its own cut-in is one of them. |

The catalogue then holds 198 settings.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/modes/preset.py`, `modes/babylon.py` | domain | `DirectorSettings.interjection_cooldown`; Babylon's 0 |
| `src/causeurs/catalog/specs.py`, `texts/settings.py` | domain | The setting's limits and texts |
| `src/causeurs/rules/interruptions.py` | domain | `CutInHistory`; the cooldown in `interjectors` |
| `src/causeurs/engine/recorder.py`, `engine/salon_engine.py` | application | The message cut in on, stored; the history at the pick; the repair budget |
| `src/causeurs/engine/reply.py` | application | `RepairBudget`; the repair reserved |
| `src/causeurs/cli/demo.py` | presentation | `cuts in on #N` |

## Review Focus

1. **An agent cuts in again only once the cooldown has passed.** Test in Task 2. Guards: the cooldown condition in `interjectors`.
2. **The engine counts from the newest message cut in on.** Tests in Task 2 (`test_the_cooldown_counts_from_the_message_cut_in_on`, `test_a_cut_in_on_a_burst_counts_from_its_newest_message`). Guards: the `CutInHistory` the engine builds at the pick (an empty history must fail the first) and `max(landed)` stored with the cut-in (`min(landed)` must fail the second).
3. **Each agent cools down from its own cut-in only, and entries from before 2g are skipped.** Test in Task 2. Guards: the history keyed by each entry's agent, and the filter on `"message_seq" in entry.data`.
4. **The blunt contrarian no longer dominates Free floor.** The new golden case in Task 2. Guards: `interjection_cooldown: int = 5` in `DirectorSettings` (0 must fail the case).
5. **A repair that would pass the cap is not made.** Tests in Task 3. Guards: the `budget.reserve` check before the repair in `_attempt`.
6. **A repair's reservation is released, even when the repair call fails.** Tests in Task 3. Guards: `budget.release` in the `finally` around the repair call.

---

### Task 1: The interjection cooldown setting

Nothing reads it yet, except the catalogue and `simulate`'s `Director:` line.

**Files:**
- Modify: `src/causeurs/modes/preset.py`, `src/causeurs/modes/babylon.py`, `src/causeurs/catalog/specs.py`, `src/causeurs/texts/settings.py`
- Test: `tests/test_floor.py`, `tests/test_catalog.py`, `tests/test_settings_service.py`, `tests/test_simulate.py`, `tests/test_floor_golden.py`

**Interfaces:**
- `DirectorSettings.interjection_cooldown: int = 5`, right after `interject_contrarianism_min`.
- Babylon's `DirectorSettings(...)` gains `interjection_cooldown=0`, right after `interjection_max=3`. No other mode changes.
- `_LIMITS` gains `"mode.interjection_cooldown": (0, 50, True)`, right after `"mode.interject_contrarianism_min"`. `_mode_specs` follows the fields already, so the key takes its place in each mode. 198 settings.
- `SETTING_TEXTS` gains, right after `"mode.interject_contrarianism_min"`, `"mode.interjection_cooldown": SettingText("Interjection cooldown", "How many messages must pass after the one an agent cut in on before it cuts in again; its own cut-in is one of them.")`.
- `simulate` prints every Director field already: its `Director:` line gains `interjection-cooldown 5` (Babylon's `0`) after `interject-contrarianism-min 7`. `simulate.py` does not change.

- [ ] **Step 1: Write the tests.**
  - `tests/test_catalog.py`: `test_the_interjection_cooldown_is_in_the_catalogue`: `spec_for("mode.free_floor.interjection_cooldown")` is `SettingKind.INT`, default 5, limits (0, 50), editable; `spec_for("mode.babylon.interjection_cooldown")` has default 0; `setting_label("mode.free_floor.interjection_cooldown") == "Free floor: Interjection cooldown"`; `SETTING_TEXTS["mode.interjection_cooldown"]` is the label and explanation above.
  - `tests/test_settings_service.py`: `test_the_interjection_cooldown_can_be_changed`: `save("mode.free_floor.interjection_cooldown", "3") == OrderResult(True, "Free floor: Interjection cooldown is now 3.")`; `save("mode.free_floor.interjection_cooldown", "51") == OrderResult(False, "Free floor: Interjection cooldown must be from 0 to 50.")`.
  - Changed (named): `tests/test_floor.py`, `test_default_settings`: the `DirectorSettings()` literal gains `interjection_cooldown=5` after `interject_contrarianism_min=7` (without it the test would pass with any default). `test_babylon_and_montaigne_presets`: Babylon's Director literal gains `interjection_cooldown=0` after `interjection_max=3`. Both literals carry `# fmt: skip`: re-wrap their lines by hand so none passes 100 characters. `tests/test_catalog.py`: `test_the_catalogue_follows_the_records` expects `len(CATALOG) == 198`; `test_what_is_editable` adds `"mode.interjection_cooldown"`. `tests/test_simulate.py`, `test_format_report`: its `Director:` text gains `"interjection-cooldown 5, "` after `"interject-contrarianism-min 7, "`. `tests/test_floor_golden.py`: the nine `Director:` lines gain `, interjection-cooldown 5` after `interject-contrarianism-min 7` (the Babylon case, `Simulated 60 beats, Babylon, seed 1`: `, interjection-cooldown 0`).
- [ ] **Step 2: Run** them. Expected: FAIL (no such field, no such key).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; in the golden test only the nine `Director:` lines changed.
- [ ] **Step 5: Commit** `git commit -m "Add the interjection cooldown setting"`.

---

### Task 2: The cooldown at the pick

**Files:**
- Modify: `src/causeurs/rules/interruptions.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/cli/demo.py`
- Test: `tests/test_interruptions.py`, `tests/test_interruptions_in_the_engine.py`, `tests/test_recorder.py`, `tests/test_demo.py`, `tests/test_floor_golden.py`

**Interfaces:**
- `rules/interruptions.py`:
  - Frozen `CutInHistory`, docstring `The newest message each agent last cut in on, and the newest message in the salon.`, fields `last_seqs: Mapping[int, int]` (agent id to message number) and `latest_seq: int`.
  - `interjectors(view: FloorView, picked: Sequence[int], history: CutInHistory) -> list[int]`, docstring `The agents who cut in on the pick: provoked, blunt, contrary, cooled down, best score first.` A candidate qualifies as today, and only if it has no entry in `history.last_seqs` or `history.latest_seq - last >= settings.interjection_cooldown`, `last` being its entry.
- `Recorder.interjected(self, agent: AgentFacts, message_seq: int, beat: int) -> None` (the order of `burst_out`'s parameters): the stream entry's data is `{"beat": beat, "message_seq": message_seq}`; the status payload is `{"agent_id": ..., "agent_name": ..., "beat": beat, "message_seq": message_seq}`.
- `SalonEngine.run_beat`, before it calls `interjectors`: the history from `entries_of_kind(self.salon_id, StreamKind.INTERJECTED)`, keeping each entry with an `agent_id` and `"message_seq"` in its data (an entry from before 2g holds only `beat`: skip it), a later entry replacing an earlier one of the same agent; `latest_seq` is `salon_store.last_seq(self.salon_id)`. `interjected` gets `max(landed)`, the newest message cut in on.
- `cli/demo.py`, `_format_status`: the `interjected` line is `f"    {payload['agent_name']} cuts in on #{payload['message_seq']}"`.

- [ ] **Step 1: Write the tests.**
  - `tests/test_interruptions.py` (it gains `NO_CUT_INS = CutInHistory({}, 0)`):
    - `test_an_agent_cuts_in_again_only_after_the_cooldown`: one candidate `candidate(1, challenged=True, politeness=2, contrarianism=8)`, settings `replace(SETTINGS, interjection_cooldown=5)`: with `CutInHistory({1: 3}, 7)` the result is `[]`; with `CutInHistory({1: 3}, 8)` it is `[1]`.
    - `test_a_cooldown_of_zero_holds_no_one_back`: the same candidate, `interjection_cooldown=0`, `CutInHistory({1: 7}, 7)`: `[1]`.
    - `test_the_cooldown_is_each_agents_own`: candidates 1 and 2, both `challenged=True, politeness=2, contrarianism=8`, settings `replace(SETTINGS, interjection_max=3, interjection_cooldown=5)`, `CutInHistory({1: 3}, 7)`: `[2]`.
  - `tests/test_interruptions_in_the_engine.py` (spike-proven; `report_for` makes every listener report every message as a challenge at relevance 5, too low for an outburst):

```python
async def test_the_cooldown_counts_from_the_message_cut_in_on(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(report_for=lambda seq: provoked_report(seq, relevance=5))
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id], [sally.id], [ida.id], [sally.id]]),
        with_director(interjection_max=1, interjection_cooldown=3),
    )

    beats = [await r.engine.run_beat() for _ in range(5)]

    assert beats == [[sally.id], [ida.id, tom.id], [sally.id], [ida.id], [sally.id, tom.id]]
    assert [
        entry.data for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == [{"beat": 2, "message_seq": 2}, {"beat": 5, "message_seq": 6}]
```

  Tom cuts in on #2 (his message is #3); at the pick of beat 3 one message has passed since #2, at beat 4 two, at beat 5 three.
    - `test_an_agent_cools_down_from_its_own_cut_in_only`: the same cast and `report_for`, `ScriptedDirector([[sally.id], [ida.id]])`, `with_director(interjection_max=1, interjection_cooldown=5)`. Before the run, two entries with `add_entry` (from `causeurs.store.streams`) at `T0` (from `factories`): `INTERJECTED` for Tom with `{"beat": 1}` (from before 2g) and `INTERJECTED` for Ida with `{"beat": 1, "message_seq": 1}`. Two beats: `[sally.id]`, then `[ida.id, tom.id]` (Ida's cut-in does not hold Tom back, and Tom's old entry neither counts nor breaks the pick).
    - `test_a_cut_in_on_a_burst_counts_from_its_newest_message`: the same cast and `report_for`, `ScriptedDirector([[sally.id], [ida.id, sally.id]])`, `with_director(interjection_max=1)`. The second beat returns `[ida.id, sally.id, tom.id]`, and Tom's entries are `[{"beat": 2, "message_seq": 3}]` (with one speaker, `min(landed)` and `max(landed)` are the same; only a burst tells them apart).
    - Changed (named): `test_a_provoked_blunt_contrarian_cuts_in`: the entries are `[{"beat": 2, "message_seq": 2}]` and the status payload gains `"message_seq": 2` after `"beat": 2`.
  - `tests/test_floor_golden.py`: a tenth case, the blunt contrarian in Free floor, below (the reviewer's spike output, exact; with the cooldown at 0 the same case gives Agent 2 53 messages, a ratio of 2.79 and 52 interjections).
  - Changed (named): `tests/test_interruptions.py`: every existing `interjectors(...)` call passes `NO_CUT_INS` as its third argument. `tests/test_recorder.py`, `test_interjections_and_outbursts_go_to_the_stream_and_the_hub_not_the_salon`: `recorder.interjected(facts(sally), message_seq=3, beat=2)`, the entry `(StreamKind.INTERJECTED, {"beat": 2, "message_seq": 3})`, and the `interjected` hub payload `{"agent_id": sally.id, "agent_name": "Sally Fisher", "beat": 2, "message_seq": 3}`. `tests/test_simulations.py`, `test_the_ceiling_holds_with_interruptions`, makes fewer cut-ins now (Free floor's cooldown is 5) but passes unchanged (spike-checked); if it fails, stop and log it. `tests/test_demo.py`, `test_format_update`: the `interjected` status gains `message_seq=2` and prints `"    Tom Berg cuts in on #2"`.

  The tenth case's arguments: `["--beats", "60", "--seed", "0", "--politeness", "5,2,5,5", "--contrarianism", "5,9,5,5"]`. Its output:

```text
Simulated 60 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, interjection-cooldown 5, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,2,5,5, contrarianism 5,9,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1        15
Agent 2            4        24
Agent 3            7        18
Agent 4           10        20

Bursts: 15 of 60 beats (25%)
Longest silence: 6 beats (Agent 3)
Spoke in two beats running: 5 times
Busiest to quietest: 1.60
Listen calls: 232
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 10
Outbursts: 7
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 81, converging 0
Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
```

- [ ] **Step 2: Run** them. Expected: FAIL (`CutInHistory` cannot be imported; the golden case shows 2.79).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the nine existing golden cases unchanged. Prove RF 1 to 4 by breaking their code (four runs, logged).
- [ ] **Step 5: Commit** `git commit -m "Let an agent cut in again only after the cooldown"`.

---

### Task 3: The repair call reserved

**Files:**
- Modify: `src/causeurs/engine/reply.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_reply.py`, `tests/test_guard.py`, `tests/test_engine.py`

**Interfaces:**
- `engine/reply.py`:
  - Frozen `RepairBudget`, docstring `How a repair call is fitted under the salon's cap: reserve its tokens, then release them.`, fields `reserve: Callable[[int], bool]` (True if the tokens fit, and then they are reserved) and `release: Callable[[int], None]`.
  - `get_reply(client: ModelClient, request: ChatRequest, budget: RepairBudget) -> ReplyOutcome` and `get_verdict(client: ModelClient, request: ChatRequest, budget: RepairBudget) -> VerdictOutcome`; both pass `budget` to `_attempt`, which takes it as its fourth parameter.
  - In `_attempt`, once the repair request is built: `amount = reservation(repair)` (`causeurs.prompts.tokens`). If `budget.reserve(amount)` is False, return the first attempt as it is (failure `"invalid"`, its detail, the first call's tokens), with no second call. Otherwise make the call and `budget.release(amount)` in a `finally`, so a repair call that raises releases it too. Nothing else in `_attempt` changes.
- `SalonEngine`:
  - `_release(self, amount: int) -> None`: takes `amount` off `self._reserved`.
  - `__init__` sets `self._repair_budget = RepairBudget(self._may_start, self._release)`, and the four calls pass it: the speaking turn, the outburst and the listen call (`get_reply`), and the guard (`get_verdict`). A repair that does not fit makes `_may_start` pause the salon at its cap, with its one toast, as any call that does not fit.
  - The two log lines: `"Invalid reply from %s: %s"` and `"Invalid listen reply from %s: %s"` (they lose `after one repair attempt`).

- [ ] **Step 1: Write the tests.**
  - `tests/test_reply.py` gains `NO_CAP = RepairBudget(lambda amount: True, lambda amount: None)` and a small `Ledger` helper class: `Ledger(fits: bool)`, with lists `reserved` and `released`; its method `reserve(amount: int) -> bool` appends to `reserved` and returns `fits`; `release(amount: int) -> None` appends to `released`; `budget() -> RepairBudget` returns `RepairBudget(self.reserve, self.release)`.
    - `test_a_repair_reserves_its_tokens_and_releases_them`: client `["not json", '{"message": "Fixed"}']`, a ledger that fits: the reply is `"Fixed"`; `reserved == released == [reservation(client.requests[1])]`.
    - `test_a_repair_that_does_not_fit_is_not_made`: the same client, a ledger that does not fit: one request; `reply is None`, `failure == "invalid"`, `detail` starts with `"Invalid JSON"`, `usage == UsageNumbers(100, 0, 20)`; `released == []`.
    - `test_a_failed_repair_call_releases_its_tokens`: client `["not json", ModelCallError("timed out")]`, a ledger that fits: `failure == "call"`; `released == reserved`, one amount each.
    - `test_a_reply_that_parses_reserves_nothing`: client `['{"message": "Hi"}']`, `Ledger(fits=True)`: `reserved == []`.
  - `tests/test_engine.py` (spike-proven, with `EngineOptions(guard=NO_GUARD)`):
    - `test_a_repair_that_would_pass_the_cap_is_not_made`: Sally alone, `token_cap=10_000`, client `["x" * 40_000, '{"message": "Fixed."}']` (the bad reply alone is about 10,000 tokens of the repair's prompt). After one beat: one request; no message; the salon paused; `r.toasts() == [Toast("warning", "The triangle of meaning paused: the salon's token cap is reached."), Toast("error", "Sally Fisher skipped a turn: the reply was not valid.")]`; `agent_tokens(salon.id, sally.id) == 120`; `"Invalid reply from Sally Fisher: Invalid JSON"` in the log.
    - `test_repair_reservations_are_released`: as `test_reservations_are_released` (Sally and Tom, `token_cap=12_000`, five beats by Sally), with the client `["nope", '{"message": "Fine."}'] * 5` and `EngineOptions(guard=NO_GUARD)`: Sally's five messages land; no toast.
  - Changed (named): every `get_reply(...)` call in `tests/test_reply.py` passes `NO_CAP` as its third argument; every `get_verdict(...)` call in `tests/test_guard.py` too (that module gets its own copy of `NO_CAP`). `tests/test_engine.py`, `test_an_invalid_reply_after_repair_skips_the_turn`: the log assertion becomes `"Invalid reply from Sally Fisher: Invalid JSON"`.
- [ ] **Step 2: Run** them. Expected: FAIL (`RepairBudget` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove RF 5 and 6 by breaking their code (logged).
- [ ] **Step 5: Commit** `git commit -m "Reserve the repair call under the salon's cap"`.
- [ ] **Step 6: Note for the owner** in this task's log entry: "Needs the owner: `./causeurs.sh demo --model <model> --cap 60000 --beats 8` in Free floor, with the blunt architect in the cast as always. Look at: how often the architect cuts in (`cuts in on #N`; after a cut-in on #N, the next on #N+6 at the earliest), and its share of the messages against the others'."

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: The interjection cooldown setting

- Done: `DirectorSettings.interjection_cooldown: int = 5`, after `interject_contrarianism_min`; Babylon's `interjection_cooldown=0` after `interjection_max=3`; `_LIMITS` `(0, 50, True)`; the text `Interjection cooldown`. `simulate` prints it without a change to `simulate.py`.
- Tests: new `test_the_interjection_cooldown_is_in_the_catalogue`, `test_the_interjection_cooldown_can_be_changed`; the named changes to `test_default_settings`, `test_babylon_and_montaigne_presets`, `test_the_catalogue_follows_the_records` (198), `test_what_is_editable`, `test_format_report` and the nine golden `Director:` lines (Babylon's `0`).
- Commit: `Add the interjection cooldown setting`.
- Check: `./causeurs.sh check` exit=0 (564 passed); in the golden test only the nine `Director:` lines changed.
- Deviation: none.

### Task 2: The cooldown at the pick

- Done: `CutInHistory(last_seqs, latest_seq)`; `interjectors` takes it and skips an agent whose last cut-in is younger than the cooldown; `Recorder.interjected(agent, message_seq, beat)` stores and publishes `message_seq`; `SalonEngine._cut_ins` reads `entries_of_kind(INTERJECTED)`, skips entries without `message_seq`, later entries replacing earlier ones, and `latest_seq` is `salon_store.last_seq`; the cut-in is stored with `max(landed)`; the demo prints `cuts in on #N`.
- Tests: new `test_an_agent_cuts_in_again_only_after_the_cooldown`, `test_a_cooldown_of_zero_holds_no_one_back`, `test_the_cooldown_is_each_agents_own`, `test_the_cooldown_counts_from_the_message_cut_in_on`, `test_an_agent_cools_down_from_its_own_cut_in_only`, `test_a_cut_in_on_a_burst_counts_from_its_newest_message`, and the tenth golden case (blunt contrarian, exact output); the named changes to the existing `interjectors` calls (`NO_CUT_INS`), `test_a_provoked_blunt_contrarian_cuts_in`, `test_interjections_and_outbursts_go_to_the_stream_and_the_hub_not_the_salon`, `test_format_update`.
- Commit: `Let an agent cut in again only after the cooldown`.
- Check: `./causeurs.sh check` exit=0 (571 passed); the nine existing golden cases unchanged, `test_simulations` unchanged and passing.
- RF 1: cooldown condition removed from `interjectors` -> `test_an_agent_cuts_in_again_only_after_the_cooldown` and `test_the_cooldown_is_each_agents_own` fail.
- RF 2: `_cut_ins` returns an empty `last_seqs` -> `test_the_cooldown_counts_from_the_message_cut_in_on` fails; `min(landed)` for `max(landed)` -> `test_a_cut_in_on_a_burst_counts_from_its_newest_message` fails.
- RF 3: the `"message_seq" in entry.data` filter dropped -> `test_an_agent_cools_down_from_its_own_cut_in_only` fails (`KeyError: 'message_seq'`); the history keyed by every cast member instead of the entry's agent -> the same test fails.
- RF 4: `interjection_cooldown: int = 0` -> the tenth golden case fails (Director line `0`, Agent 2 at 53 messages, 2.79, 52 interjections; the reviewer's figures confirmed).
- Deviation: the `interjectors` docstring's exact sentence is wrapped over two lines (ruff's 100-character limit; the wording is unchanged).

### Task 3: The repair call reserved

- Done: `RepairBudget(reserve, release)`; `get_reply` and `get_verdict` take it and pass it to `_attempt`, which reserves `reservation(repair)` before the repair call, returns the first attempt untouched when it does not fit, and releases in a `finally`; `SalonEngine` builds it from `_may_start` and a new `_release`, and passes it to all four calls; the two log lines lose `after one repair attempt`.
- Tests: new `test_a_repair_reserves_its_tokens_and_releases_them`, `test_a_repair_that_does_not_fit_is_not_made`, `test_a_failed_repair_call_releases_its_tokens`, `test_a_reply_that_parses_reserves_nothing`, `test_a_repair_that_would_pass_the_cap_is_not_made`, `test_repair_reservations_are_released`; the named changes to every `get_reply`/`get_verdict` call (`NO_CAP`) and to the log assertion in `test_an_invalid_reply_after_repair_skips_the_turn`.
- Commit: `Reserve the repair call under the salon's cap`.
- Check: `./causeurs.sh check` exit=0 (577 passed); the golden test unchanged.
- RF 5: the `budget.reserve` check turned into a bare call -> `test_a_repair_that_does_not_fit_is_not_made` and `test_a_repair_that_would_pass_the_cap_is_not_made` fail (two requests).
- RF 6: `budget.release` moved out of the `finally` -> `test_a_failed_repair_call_releases_its_tokens` fails; `budget.release` removed -> that test, `test_a_repair_reserves_its_tokens_and_releases_them` and `test_repair_reservations_are_released` fail.
- Needs the owner: `./causeurs.sh demo --model <model> --cap 60000 --beats 8` in Free floor, with the blunt architect in the cast as always. Look at: how often the architect cuts in (`cuts in on #N`; after a cut-in on #N, the next on #N+6 at the earliest), and its share of the messages against the others'.
- Deviation: none.
