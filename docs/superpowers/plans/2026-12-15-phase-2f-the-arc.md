# Phase 2f: The Arc — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-2f-arc` from `main` (`git switch -c phase-2f-arc`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** The salon knows where it stands. After each message the engine measures the salon's state from the listeners' reports: its phase (Opening, Exploring, Debate, Converging) and its problems (agreeing too early, circling, scattering, going over the mode's Glasl ceiling). When a problem has lasted long enough, the Rapporteur says so in the salon, in our own words, and the agents hear it. Every speaker is told the mode's ceiling. `simulate` and the demo show the phases, the problems and the remarks. Two notes from the phase 2e demo come along: a missing report says what the listener reported on instead, and each call's time is printed.

**Architecture:** The arc is pure rules (`rules/arc.py`): `measure` gives the state after one message from its reports and the window's; `due_remark` gives the one remark due at the start of a beat. The settings are `ArcSettings` (global, read-only) and `ModeArc` (per mode, in the preset; the ceiling and patience editable). The engine measures at the start of each beat, after the listeners have reported, and when the salon stops. It stores one state per message (migration step 4, table `arcstate`), then notes phase changes and problems beginning and ending in the Salon stream. A remark is a message by the built-in Rapporteur (`AuthorKind.RAPPORTEUR`); listeners hear it before the beat's pick, but it counts in no measure. During early agreement the minority bonus is multiplied by `early_agreement_factor`. The ceiling's line goes in the last part of every speaking prompt, so it is always the ceiling in force.

**Tech Stack:** Python 3.11, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. One migration step (step 4: the `arcstate` table). The new author kind and stream kinds are new values in existing text columns.

**Spec:** `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*The salon's state*, *Phases*, *Problems*, *The Rapporteur's remarks*, the modes table), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 6, 15, 16, 17), `docs/roadmap.md` (*Phase 2e*: notes for 2f; *Phase 2f*), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-14-phase-2e-demo-fixes-and-the-guard.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. One migration step, in Task 5.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly. Datetimes are timezone-aware UTC.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. `cli/` never imports `store`. Imports inside `causeurs` are absolute.
- **The golden test** (`tests/test_floor_golden.py`) changes in exactly three tasks: Task 2 (the five cases' figures and `Listeners:` line), Task 3 (their `Director:` line) and Task 9 (three new lines in each case, and four new cases). In every other task it passes unchanged; in Task 7 too, which is a check that remarks and the factor leave salons without problems alone. If it fails anywhere else, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (labels, explanations, prompt texts, remarks, printed lines, keys) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- **A command is tested as it is run** (`CLAUDE.md`): the existing `python -m` tests of `demo` and `simulate` keep passing; Task 9 extends simulate's.

## Settled with the owner (2026-12-15)

- **Where the settings live.** A global, read-only group `arc.*` holds how the salon is measured (14 settings). Each mode's preset gains its arc: the Glasl ceiling and patience (editable), `heat_challenge`, four switches for the problems it remarks on and one for the midpoint remark (read-only). `early_agreement_factor` joins each mode's Director settings, read-only.
- **The ceiling in the prompt.** The sentence about personal jabs leaves every mode text. A line chosen from the ceiling's value tells speakers how far they may go (texts in Task 8).
- **Remarks.** A remark is a message by the Rapporteur, never the Chair: author kind `rapporteur`. It counts in no measure: no state of its own, its reports in no window and not among the floor's reports, not counted in anyone's wait for the floor, not a floor turn in `simulate`. Listeners hear it and may react or raise a hand; their reports on it are stored and ignored. No guard call on a remark.
- **Timing.** The engine measures at the start of each beat, after the listeners. At most one remark a beat, the oldest due first. After a remark the beat waits for the listeners to hear it, then picks. A remark costs about 5,000 tokens with three agents: each listens to one more message.
- **Which modes remark on what** (the spec's table): Babylon only on the ceiling; Free floor on everything but scattering; Town hall, Montaigne and Chair-led on everything. The midpoint remark in Town hall, Montaigne and Chair-led.
- **The 2e demo's notes:** (1) a missing report notes the messages the listener reported on instead; (2) the architect's dominance was measured (below); (3) the cap stays as it is; (4) each call's seconds are printed.
- **The texts:** the remarks (three variants each), the midpoint remark and the ceiling lines are the owner's, approved 2026-12-15 (Tasks 7 and 8). Ceiling 6 stays: it is the setting with no limit.
- **The architect's dominance is phase 2g.** In `simulate` with the real report shares, an agent with politeness 2 and contrarianism 9 wrote 166 of 369 messages in 200 beats, with 158 cut-ins. The cause is the interjection rule (no limit on how often), not the arc: the early-agreement factor at 2.0 or 1.0 moved that agent by a few messages either way. An interjection cooldown is phase 2g (roadmap).

**Calls the reviewer made inside those** (the owner may veto in review):

1. **Moved since debate counts from when the salon last *entered* Debate**, not from when it last left it (the spec's words). Read literally, someone persuaded during a real debate would no longer count once the debate ended, and that agreement would be called too early.
2. **Remark variants take turns** (the first remark on a problem uses its first variant, the next its second, and so on) instead of a random draw. The same order every time, and no random source to inject.
3. **Opening counts every member who is not snoozed**, and ends after `opening_max` messages at most.
4. **One ceiling remark a beat.** If two crossings land in the same beat, the second goes without a remark.
5. **The early-agreement factor applies in every mode**; Babylon's is 1.0, so it changes nothing there.
6. **A house rule introduces the Rapporteur** (Task 8), so agents do not argue with it as a fourth guest.
7. **The defaults of `simulate`'s stand-in listeners come from the owner's three demo runs** (43 reports, 2026-12-15): disagree 65%, neither 23%, agree 12%; 70% challenged, never on an agreeing report; forks 23%; sharp 12%; nobody moved. The old defaults (disagree 0.3, challenged 0.1) gave a salon that converged a third of the time, so they could not judge the arc.
8. **Challenge adds little heat** (the spec's words): `heat_challenge` 0.05, Babylon 0.1, Montaigne and Chair-led 0.02. With seven reports in ten challenged, a calm debate then sits near 0.24.
9. **The ceiling's line goes in the last part of the prompt** (with the turn), not in the cached head. It is always the ceiling in force, even when the owner edits it mid-salon, and no written line changes. It costs about 15 uncached tokens per speaking call.
10. **The variant and the remark are chosen in the engine** from the Salon stream; `rules/arc.py` decides only which remark is due.

## New settings

Added to the catalogue (the 2d plan's columns). A mode key's label is prefixed with the mode's name, as for the other mode settings. The `arc` group comes after `guard`, before the modes, its keys in `ArcSettings`' field order. Each mode's keys gain `early_agreement_factor` (after `outburst_cooldown`, as the last Director field), then the `ModeArc` fields in order. The catalogue then holds 193 settings.

| Text key | Min | Max | E | Label | Explanation |
|---|---|---|---|---|---|
| `arc.window` | 1 | 50 | | Window | How many of the latest messages the salon's state is measured over. |
| `arc.sides_min` | 0.0 | 1.0 | | Taking sides | The share of reports that agree or disagree, at or above which the salon can be in Debate or Converging. |
| `arc.disagreement_high` | 0.0 | 1.0 | | Debate from | The share of disagreement among those taking sides at which the salon is in Debate. |
| `arc.agreement_high` | 0.0 | 1.0 | | Converging from | The share of agreement among those taking sides at which the salon is Converging. |
| `arc.opening_max` | 1 | 50 | | Opening length | The most messages the Opening lasts, if not everyone has spoken by then. |
| `arc.heat_decay` | 0.0 | 1.0 | | Heat decay | How much of the heat each message keeps from the one before: 0.8 keeps four fifths. |
| `arc.heat_sharp` | 0.0 | 1.0 | | Heat: sharp | What a message adds to the heat when every report on it calls it sharp. |
| `arc.heat_personal` | 0.0 | 1.0 | | Heat: personal | What a message adds to the heat when every report on it calls it personal. |
| `arc.heat_humiliating` | 0.0 | 1.0 | | Heat: humiliating | What a message adds to the heat when every report on it calls it humiliating. |
| `arc.heat_threatening` | 0.0 | 1.0 | | Heat: threatening | What a message adds to the heat when every report on it calls it threatening. |
| `arc.servile_min` | 1 | 50 | | Servile reports | How many reports in the window that agree while challenged, without being moved, make agreement too early. |
| `arc.repeats_high` | 0.0 | 1.0 | | Circling from | The share of reports saying a message repeats a point at which the salon is circling, if no one in the window was moved. |
| `arc.scatter_high` | 0.0 | 1.0 | | Scattering from | The share of reports saying a message forks or ignores the thread at which the salon is scattering. |
| `arc.remark_cooldown` | 0 | 50 | | Remark cooldown | The fewest messages between two of the Rapporteur's remarks; a message over the ceiling is remarked on at once. |
| `mode.early_agreement_factor` | 1.0 | 10.0 | | Early agreement factor | What the minority bonus is multiplied by while the salon agrees too early. |
| `mode.glasl_ceiling` | 1 | 6 | E | Glasl ceiling | How far the tone may go: 1 calm, 2 sharp, 4 personal, 5 humiliating, 6 threatening. The Rapporteur remarks at once on a message past it. |
| `mode.patience` | 1 | 50 | E | Patience | For how many messages a problem must last before the Rapporteur remarks on it. |
| `mode.heat_challenge` | 0.0 | 1.0 | | Heat: challenged | What a message adds to the heat when every report on it says it challenged the listener. |
| `mode.acts_on_early_agreement` | | | | Remarks on early agreement | Whether the Rapporteur remarks when the salon agrees too early. |
| `mode.acts_on_circling` | | | | Remarks on circling | Whether the Rapporteur remarks when the salon goes in circles. |
| `mode.acts_on_scattering` | | | | Remarks on scattering | Whether the Rapporteur remarks when the salon scatters. |
| `mode.acts_on_ceiling` | | | | Remarks on the ceiling | Whether the Rapporteur remarks when a message goes past the Glasl ceiling. |
| `mode.midpoint_remark` | | | | Midpoint remark | Whether the Rapporteur asks what has been learned when half the salon's tokens are spent. |

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/rules/arc.py` | domain | `ArcSettings`; `measure`, `stage`, `opening_over`, `change`, `acts_on`, `due_remark` |
| `src/causeurs/modes/preset.py`, `modes/*.py` | domain | `ModeArc`; `DirectorSettings.early_agreement_factor`; each mode's values |
| `src/causeurs/rules/floor.py` | domain | The factor on the minority bonus; remarks left out of the wait |
| `src/causeurs/facts/enums.py`, `facts/records.py` | domain | `Phase`, `Problem`, new author and stream kinds; `EpisodeFacts`, `SalonStateFacts`, `FloorFacts.early_agreement` |
| `src/causeurs/texts/arc.py` (new), `texts/prompt.py`, `texts/settings.py` | domain | The remarks, the arc's lines, the ceiling lines, the house rule, the settings' texts |
| `src/causeurs/prompts/builder.py` | domain | The ceiling's line in the speaking endings |
| `src/causeurs/catalog/records.py`, `catalog/specs.py`, `catalog/values.py` | domain | `Tuning.arc`; the new settings |
| `src/causeurs/store/salon.py`, `store/schema.py`, `store/migrations.py` | infrastructure | The `arcstate` table; the Rapporteur's author kind; remarks left out of the floor's figures |
| `src/causeurs/engine/recorder.py`, `engine/salon_engine.py` | application | Storing and noting states; remarks; call seconds; reported-on numbers |
| `src/causeurs/services/salons.py` | application | `states`, `remarks` for `simulate` |
| `src/causeurs/cli/simulate.py`, `cli/demo.py` | presentation | The stand-in's knobs; the arc's lines |
| `tests/fakes.py` | tests | The fake model client can advance a clock |

## Review Focus

1. **Agreement after a debate in which someone was moved is not early.** Test in Task 4. Guards: the reset of `moved_since_debate` only when the salon *enters* Debate.
2. **A ceiling crossing is remarked on at once, past patience and the cooldown, in modes that act on it.** Test in Task 4. Guards: the crossing branch at the top of `due_remark`.
3. **A problem is remarked on once per episode, after patience, never within the cooldown.** Test in Task 4. Guards: the cooldown check and the `remarked` check in `due_remark`.
4. **Two messages in a row over the ceiling get one remark.** Test in Task 7. Guards: `held == 1` in the engine's crossing (the spike remarked on every message over the ceiling: 68 remarks from 26 episodes).
5. **A remark counts in no measure.** Test in Task 7. Guards: the `RAPPORTEUR` filter in `measured_authors`.
6. **The pick waits until the listeners have heard the remark.** Test in Task 7. Guards: the second `_wait_for_listeners` after a remark in `run_beat`.
7. **The early-agreement factor multiplies the minority bonus only during early agreement.** Test in Task 7. Guards: the condition on `candidate.early_agreement` in `base_score`.
8. **Speakers are told the ceiling in force.** Test in Task 8. Guards: the engine passing the current mode's `glasl_ceiling` from its options to `PromptInput`.

---

### Task 1: The reported-on numbers and each call's seconds

The phase 2e demo's notes 1 and 4.

**Files:**
- Modify: `src/causeurs/engine/recorder.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/cli/demo.py`, `tests/fakes.py`
- Test: `tests/test_listening.py`, `tests/test_recorder.py`, `tests/test_engine.py`, `tests/test_demo.py`

**Interfaces:**
- `Recorder.no_report(self, agent: AgentFacts, message_seqs: Sequence[int], reported_on: Sequence[int]) -> None`: the entry's data and the status payload gain `"reported_on": list(reported_on)`, after `message_seqs`.
- The engine, after a listen reply is applied: `reported_on` is the message numbers in the reply's reports that are not among the heard messages, each once, in ascending order. They are passed to `no_report` with the missing ones. The log line is unchanged.
- `Recorder.record_usage(self, agent: AgentFacts, kind: UsageKind, result: UsageNumbers, seconds: float) -> None`: the `"tokens"` status payload gains `"seconds": seconds`, after `reasoning_tokens`. Nothing new is stored.
- The engine times each model call it awaits (speaking, listening, outburst, guard) with `self.deps.clock.now()` just before and just after the `await`, the repair attempt included, and passes the difference in seconds (`timedelta.total_seconds()`) to `record_usage`.
- `tests/fakes.py`: `FakeModelClient.__init__` gains the keyword argument `call_seconds: float = 0.0`, and the client a public attribute `clock: FakeClock | None = None` (set after construction, since `rig()` makes its clock after the client). When `clock` is set, every call (guard calls too) advances it by `call_seconds` (its `_now`, without recording a sleep) before returning.
- `cli/demo.py`: the tokens line ends `f", {payload['seconds']:.1f} s"`: `    tokens: Ida Holm speaking: 100 in (60 cached), 20 out (5 reasoning), 3.4 s`. The `no_report` line, when `reported_on` is not empty, ends `f" (reported on {seqs_text(reported_on)})"`: `    Tom Berg gave no report on #7 (reported on #6)`.

- [ ] **Step 1: Write the tests.**
  - `tests/test_listening.py`: `test_a_missing_report_names_what_was_reported_on`: as `test_a_missing_report_is_noted`, with Tom's listen script `['{"reports": [{"message": 7, "relevance": 5, "challenged": false, "stance": "neither", "thread": "answers", "moved": false, "tone": "calm"}, {"message": 7, ...same...}]}']` (two reports on #7, a message he did not hear): the `NO_REPORT` entry is `{"message_seqs": [1], "reported_on": [7]}`.
  - `tests/test_engine.py`: `test_each_call_reports_its_seconds`: `client = FakeModelClient(call_seconds=2.5, guard_script=[ChatResult('{"verdict": "pass"}', 30, 2)])` (the guard's usage is recorded only when it is not zero), `r = rig(...)`, then `client.clock = r.clock`; after one beat by Sally, her `"tokens"` status for `speaking` has `"seconds": 2.5`, and the one for `guard` too.
  - `tests/test_demo.py`, in `test_format_update`: the tokens status with `seconds=3.42` prints `"    tokens: Ida Holm speaking: 100 in (60 cached), 20 out (5 reasoning), 3.4 s"`; a `no_report` status with `message_seqs=[7], reported_on=[6]` prints `"    Tom Berg gave no report on #7 (reported on #6)"`.
  - Changed (named): `test_a_missing_report_is_noted` expects the entry `{"message_seqs": [1], "reported_on": []}` and the status payload with `"reported_on": []`. `tests/test_recorder.py`'s `test_no_report_is_noted` calls `recorder.no_report(facts(sally), [1, 2], [3])` and expects `{"message_seqs": [1, 2], "reported_on": [3]}` in the entry and the payload. In `test_format_update`, the existing tokens status gains `seconds=0.0` and its line ends `, 0.0 s`; the existing `no_report` status gains `reported_on=[]` and its line is unchanged. Any test calling `record_usage` directly passes `seconds` (search `tests/` for `record_usage(`), and `tests/test_recorder.py`'s `test_usage_adds_up_per_agent_and_per_salon`, which compares the whole tokens payload, expects `"seconds": 0.0` after `reasoning_tokens` (its calls pass `0.0`).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Note what a listener reported on instead, and time each call"`.

---

### Task 2: The stand-in listeners report like real ones

`simulate`'s stand-in gives every report field from a chance, with defaults from the owner's three demo runs. Nothing else in the app changes.

**Files:**
- Modify: `src/causeurs/cli/simulate.py`
- Test: `tests/test_simulate.py`, `tests/test_floor_golden.py` (all five cases)

**Interfaces:**
- `LISTENER_DEFAULTS: dict[str, float]`, a module constant, in this order (exact): `{"challenge": 0.8, "servile": 0.0, "disagree": 0.65, "neither": 0.25, "moved": 0.0, "forks": 0.25, "repeats": 0.0, "ignores": 0.0, "sharp": 0.1, "personal": 0.0}`.
- `ListenerOptions` (frozen), every field without a default, in this order: `levels: tuple[int, ...]`, `noise: int`, `challenge_chance: float`, `servile_chance: float`, `disagree_chance: float`, `neither_chance: float`, `moved_chance: float`, `forks_chance: float`, `repeats_chance: float`, `ignores_chance: float`, `sharp_chance: float`, `personal_chance: float`. `listener_options(args)` fills them from the arguments.
- `parse_args`: `--challenge-chance` and `--disagree-chance` are replaced by one option per key of `LISTENER_DEFAULTS`, in its order: `--<key>-chance`, `type=float`, the default from the mapping, `help="per report, 0-1"`.
- `_choose(draw: float, chances: Sequence[tuple[str, float]], rest: str) -> str`: the first name whose chance covers the draw, taken in order; `rest` if none does. Code from the spike:

```python
def _choose(draw: float, chances: Sequence[tuple[str, float]], rest: str) -> str:
    """The first name whose chance covers the draw, taken in order; the rest if none does."""
    for name, chance in chances:
        if draw < chance:
            return name
        draw -= chance
    return rest
```

- The stand-in's report on each heard message. The golden figures depend on the exact order of the random draws, so keep this order, from the spike:

```python
relevance = min(
    RELEVANCE_MAX,
    max(RELEVANCE_MIN, level + self._rng.randint(-listeners.noise, listeners.noise)),
)
stance = _choose(
    self._rng.random(),
    (("disagree", listeners.disagree_chance), ("neither", listeners.neither_chance)),
    "agree",
)
challenge = listeners.servile_chance if stance == "agree" else listeners.challenge_chance
challenged = self._rng.random() < challenge
thread = _choose(
    self._rng.random(),
    (
        ("forks", listeners.forks_chance),
        ("repeats", listeners.repeats_chance),
        ("ignores", listeners.ignores_chance),
    ),
    "answers",
)
tone = _choose(
    self._rng.random(),
    (("sharp", listeners.sharp_chance), ("personal", listeners.personal_chance)),
    "calm",
)
```

  The report is `{"message": seq, "relevance": relevance, "challenged": challenged, "stance": stance, "thread": thread, "moved": self._rng.random() < listeners.moved_chance, "tone": tone}` (the `moved` draw last).
- The report's `Listeners:` line (exact form): `f"Listeners: relevances {levels}, relevance-noise {noise}, "` followed by `", ".join(f"{key}-chance {value}")` for every key of `LISTENER_DEFAULTS` in its order, with the value from the arguments. Example: `Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0`.

- [ ] **Step 1: Write the tests** in `tests/test_simulate.py`:
  - `test_choose`: `_choose(0.1, (("a", 0.2), ("b", 0.3)), "c") == "a"`; `0.3` gives `"b"`; `0.6` gives `"c"`.
  - `test_an_agreeing_report_is_challenged_only_by_the_servile_chance`: a `SimulatedModelClient` with `disagree_chance=0.0`, `neither_chance=0.0`, `challenge_chance=1.0`, `servile_chance=0.0` and the other chances 0: every report it gives for a listen request on `#1` and `#2` is `agree` and not challenged; with `servile_chance=1.0`, every one is challenged.
  - `test_every_listener_chance_is_an_option_with_its_default`: for each key of `LISTENER_DEFAULTS`, `getattr(parse_args([]), f"{key}_chance") == value`.
  - Changed (named): `test_the_stand_in_model_passes_every_message` builds `ListenerOptions` with all twelve fields (the chances 0.0). `test_format_report`'s expected `Listeners:` line becomes `"Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0\n"` (split over string lines as now).
  - Changed (named): `tests/test_floor_golden.py`, all five cases. In each, the `Listeners:` line and the lines from `Agent      Intensity  Messages` to `Named spoke next` become the reviewer's spike output below (exact). The other lines do not change.

  Case 1 (`Simulated 200 beats, free floor, seed 0`):

```text
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
```

```text
Agent      Intensity  Messages
Agent 1            1        50
Agent 2            4        55
Agent 3            7        55
Agent 4           10        65

Bursts: 25 of 200 beats (12%)
Longest silence: 8 beats (Agent 3)
Spoke in two beats running: 0 times
Busiest to quietest: 1.30
Listen calls: 701
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 32
Named spoke next: no mentions
```

  Case 2 (`Simulated 200 beats, town hall, seed 3`):

```text
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
```

```text
Agent      Intensity  Messages
Agent 1            1        44
Agent 2            4        54
Agent 3            7        50
Agent 4           10        52

Bursts: 0 of 200 beats (0%)
Longest silence: 12 beats (Agent 3)
Spoke in two beats running: 47 times
Busiest to quietest: 1.23
Listen calls: 656
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 20
Named spoke next: 30 of 30 beats with a mention
```

  Case 3 (`Simulated 120 beats, free floor, seed 7`):

```text
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
```

```text
Agent      Intensity  Messages
Agent 1            1        27
Agent 2            4        33
Agent 3            7        29
Agent 4           10        39

Bursts: 8 of 120 beats (7%)
Longest silence: 7 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.44
Listen calls: 407
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 15
Named spoke next: 18 of 21 beats with a mention
```

  Case 4 (`Simulated 60 beats, Babylon, seed 1`):

```text
Listeners: relevances 5,5,5,5,5, relevance-noise 3, challenge-chance 0.3, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
```

```text
Agent      Intensity  Messages
Agent 1            1        54
Agent 2            3        24
Agent 3            5        24
Agent 4            7        52
Agent 5           10        28

Bursts: 57 of 60 beats (95%)
Longest silence: 3 beats (Agent 2)
Spoke in two beats running: 95 times
Busiest to quietest: 2.25
Listen calls: 456
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 99
Outbursts: 13
Named spoke next: 33 of 43 beats with a mention
```

  Case 5 (`Simulated 60 beats, Montaigne, seed 2`):

```text
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.3, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
```

```text
Agent      Intensity  Messages
Agent 1            1        13
Agent 2            4        11
Agent 3            7        16
Agent 4           10        20

Bursts: 0 of 60 beats (0%)
Longest silence: 7 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.82
Listen calls: 189
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 3
Named spoke next: 19 of 22 beats with a mention
```

  If your output differs from these figures, stop and log both.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Let the stand-in listeners report like the real ones"`.

---

### Task 3: The arc's settings

Nothing reads them yet, except the catalogue.

**Files:**
- Create: `src/causeurs/rules/arc.py` (only `ArcSettings` in this task)
- Modify: `src/causeurs/modes/preset.py`, `modes/babylon.py`, `modes/free_floor.py`, `modes/montaigne.py`, `modes/chair_led.py`, `src/causeurs/catalog/records.py`, `catalog/specs.py`, `catalog/values.py`, `src/causeurs/texts/settings.py`, `src/causeurs/engine/salon_engine.py` (`EngineOptions`)
- Test: `tests/test_arc.py` (new), `tests/test_floor.py`, `tests/test_catalog.py`, `tests/test_settings_service.py`, `tests/test_engine.py`, `tests/test_simulate.py`, `tests/test_floor_golden.py` (the `Director:` lines)

**Interfaces:**
- `rules/arc.py`: frozen `ArcSettings`, fields and defaults in this order: `window: int = 6`, `sides_min: float = 0.5`, `disagreement_high: float = 0.4`, `agreement_high: float = 0.75`, `opening_max: int = 6`, `heat_decay: float = 0.8`, `heat_sharp: float = 0.1`, `heat_personal: float = 0.3`, `heat_humiliating: float = 0.5`, `heat_threatening: float = 0.8`, `servile_min: int = 2`, `repeats_high: float = 0.4`, `scatter_high: float = 0.5`, `remark_cooldown: int = 4`. Docstring: `How the salon is measured: the same in every mode.`
- `modes/preset.py`:
  - `DirectorSettings.early_agreement_factor: float = 2.0`, the last field.
  - Frozen `ModeArc`, docstring `What a mode does with the arc: its Glasl ceiling, its patience, and what it acts on.`, fields in this order: `glasl_ceiling: int = 2`, `patience: int = 3`, `heat_challenge: float = 0.05`, `acts_on_early_agreement: bool = True`, `acts_on_circling: bool = True`, `acts_on_scattering: bool = True`, `acts_on_ceiling: bool = True`, `midpoint_remark: bool = True`.
  - `ModePreset.arc: ModeArc = field(default_factory=ModeArc)`, the last field.
- The modes:
  - Babylon: `early_agreement_factor=1.0` in its Director settings; `ModeArc(glasl_ceiling=5, heat_challenge=0.1, acts_on_early_agreement=False, acts_on_circling=False, acts_on_scattering=False, midpoint_remark=False)`.
  - Free floor: `ModeArc(glasl_ceiling=4, acts_on_scattering=False, midpoint_remark=False)`.
  - Town hall: the default `ModeArc()` (no argument).
  - Montaigne: `ModeArc(heat_challenge=0.02)`.
  - Chair-led: `ModeArc(heat_challenge=0.02)`.
- `Tuning.arc: ArcSettings` (default factory), the last field. `EngineOptions.arc: ArcSettings` (default factory), the last field; `from_tuning` passes it.
- The catalogue, as *New settings* says: `_LIMITS` gains the 23 text keys; `CATALOG` gains `*_record_specs("arc", ArcSettings())` after `guard`; `_mode_specs` adds, after the Director fields, one spec per `ModeArc` field, `f"{prefix}.{name}"` with the preset's value. 193 settings.
- `catalog/values.py`, `_apply`: a mode key whose field is a `ModeArc` field changes `preset.arc`; any other mode field changes `preset.director`, as now. Every `arc.*` key is read-only, so `valid_overrides` never passes one to `_apply`: add no branch for them.
- `texts/settings.py`: the 23 entries from *New settings*, label and explanation exact.
- The golden `Director:` lines, and the one in `test_format_report`, end `, early-agreement-factor 2.0` (Babylon's: `, early-agreement-factor 1.0`). `simulate` prints every Director field already, so `simulate.py` does not change.

- [ ] **Step 1: Write the tests.**
  - `tests/test_arc.py`: `test_the_arc_settings`: `ArcSettings() == ArcSettings(6, 0.5, 0.4, 0.75, 6, 0.8, 0.1, 0.3, 0.5, 0.8, 2, 0.4, 0.5, 4)`.
  - `tests/test_floor.py`: `test_the_modes_arcs`: the five presets' `arc` values above; `ModeArc() == ModeArc(2, 3, 0.05, True, True, True, True, True)`.
  - `tests/test_catalog.py`: `test_the_arc_settings_are_in_the_catalogue`: `spec_for("arc.window")` is `INT`, default 6, (1, 50), read-only; `spec_for("mode.babylon.glasl_ceiling")` is `INT`, default 5, (1, 6), editable; `spec_for("mode.free_floor.acts_on_scattering")` is `SWITCH`, default `False`, read-only; `setting_label("mode.montaigne.patience") == "Montaigne: Patience"`. `test_an_arc_override_reaches_the_preset`: `tuning_from({"mode.montaigne.glasl_ceiling": 3, "arc.window": 8})` has `presets[Mode.MONTAIGNE].arc.glasl_ceiling == 3` and `presets[Mode.MONTAIGNE].director == PRESETS[Mode.MONTAIGNE].director`; `arc.window` stays 6 (read-only, so the stored override is ignored).
  - `tests/test_settings_service.py`: `test_the_ceiling_can_be_changed`: `save("mode.free_floor.glasl_ceiling", "5") == OrderResult(True, "Free floor: Glasl ceiling is now 5.")`; `save("mode.free_floor.glasl_ceiling", "7") == OrderResult(False, "Free floor: Glasl ceiling must be from 1 to 6.")`.
  - `tests/test_engine.py`: `test_the_options_carry_the_arc`: `EngineOptions.from_tuning(replace(Tuning(), arc=ArcSettings(window=8))).arc.window == 8`.
  - Changed (named): `tests/test_floor.py`, `test_default_settings`: the `DirectorSettings()` literal gains `early_agreement_factor=2.0`; the three `ModePreset(...)` literals gain their arcs (Free floor `ModeArc(glasl_ceiling=4, acts_on_scattering=False, midpoint_remark=False)`, Town hall `ModeArc()`, Chair-led `ModeArc(heat_challenge=0.02)`). `test_babylon_and_montaigne_presets`: Babylon's Director literal gains `early_agreement_factor=1.0` and its preset its `ModeArc`; Montaigne's preset gains `ModeArc(heat_challenge=0.02)`. `tests/test_catalog.py`: `test_the_catalogue_follows_the_records` adds `arc.<field>` for `fields(ArcSettings)` after `guard`, and per mode the `ModeArc` fields after the Director fields, and `len(CATALOG) == 193`; `test_what_is_editable` adds `mode.glasl_ceiling` and `mode.patience`. The `Director:` lines in `tests/test_floor_golden.py` (all five cases) and in `test_format_report`, as above.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; in the golden test only the `Director:` lines changed.
- [ ] **Step 5: Commit** `git commit -m "Add the arc's settings and each mode's arc"`.

---

### Task 4: The arc's rules

Pure functions; nothing calls them yet.

**Files:**
- Modify: `src/causeurs/rules/arc.py`, `src/causeurs/facts/enums.py`, `src/causeurs/facts/records.py`
- Test: `tests/test_arc.py`, `tests/test_facts.py`

**Interfaces:**
- `facts/enums.py`: `Phase(StrEnum)`: `OPENING = "opening"`, `EXPLORING = "exploring"`, `DEBATE = "debate"`, `CONVERGING = "converging"`. `Problem(StrEnum)`: `EARLY_AGREEMENT = "early_agreement"`, `CIRCLING = "circling"`, `SCATTERING = "scattering"`, `OVER_CEILING = "over_ceiling"`. In these orders.
- `facts/records.py`, frozen:
  - `EpisodeFacts(problem: Problem, start_seq: int, held: int)`: a problem that holds; the message it began at; for how many messages it has held (1 on the first).
  - `SalonStateFacts(message_seq: int, phase: Phase, taking_sides: float, disagreement: float, heat: float, stage: int, moved_since_debate: bool, answers: float, forks: float, repeats: float, ignores: float, servile: int, episodes: tuple[EpisodeFacts, ...])`: the salon's state after one message.
- `rules/arc.py`:
  - `TONE_STAGES: Mapping[Tone, int]`: calm 1, sharp 2, personal 4, humiliating 5, threatening 6.
  - Frozen `Heard(message_seq: int, own: tuple[ReportFacts, ...], window: tuple[ReportFacts, ...], opening_over: bool)`: what the state after one message is measured from. `own` is the reports on that message; `window` the reports on the last `window` measured messages, that one included.
  - Frozen `RemarkCheck(state: SalonStateFacts, crossed: int | None, remarked: frozenset[tuple[Problem, int]], since_last_remark: int | None, midpoint_due: bool)`: `crossed` is the message at which the first new over-the-ceiling episode began, if any; `remarked` the episodes (problem, start) already remarked on; `since_last_remark` the measured messages since the last remark (None: no remark yet).
  - Frozen `Remark(problem: Problem | None, episode_start: int | None)`: a remark that is due; both None for the midpoint remark.
  - Frozen `ArcChange(phase: Phase | None, began: tuple[Problem, ...], ended: tuple[Problem, ...])`: what is new in a state.
  - `opening_over(measured: int, silent: int, settings: ArcSettings) -> bool`: `silent == 0 or measured >= settings.opening_max`.
  - `stage(reports: Sequence[ReportFacts]) -> int`: 0 for no report; else the reports' stages sorted, element `(len - 1) // 2` (the median, the milder of the two middles).
  - `measure(previous: SalonStateFacts | None, heard: Heard, settings: ArcSettings, mode: ModeArc) -> SalonStateFacts` and `due_remark(check: RemarkCheck, settings: ArcSettings, mode: ModeArc) -> Remark | None`, with `acts_on(problem: Problem, mode: ModeArc) -> bool` and the private `_share` and `_heat`. The spike's code, which produced every figure in this plan (use it as it is; the names may follow your style):

```python
def _share(count: int, total: int) -> float:
    return count / total if total else 0.0


def _heat(
    previous: float, own: Sequence[ReportFacts], settings: ArcSettings, mode: ModeArc
) -> float:
    weights = {
        Tone.SHARP: settings.heat_sharp,
        Tone.PERSONAL: settings.heat_personal,
        Tone.HUMILIATING: settings.heat_humiliating,
        Tone.THREATENING: settings.heat_threatening,
    }
    heat = previous * settings.heat_decay
    for tone, weight in weights.items():
        heat += weight * _share(sum(1 for r in own if r.tone is tone), len(own))
    heat += mode.heat_challenge * _share(sum(1 for r in own if r.challenged), len(own))
    return min(1.0, max(0.0, heat))


def measure(
    previous: SalonStateFacts | None, heard: Heard, settings: ArcSettings, mode: ModeArc
) -> SalonStateFacts:
    """The salon's state after one message, from its reports and the window's."""
    window = heard.window
    agree = sum(1 for r in window if r.stance is Stance.AGREE)
    disagree = sum(1 for r in window if r.stance is Stance.DISAGREE)
    taking_sides = _share(agree + disagree, len(window))
    disagreement = _share(disagree, agree + disagree)
    threads = {
        thread: _share(sum(1 for r in window if r.thread is thread), len(window))
        for thread in Thread
    }
    servile = sum(1 for r in window if r.stance is Stance.AGREE and r.challenged and not r.moved)
    in_opening = (previous is None or previous.phase is Phase.OPENING) and not heard.opening_over
    if in_opening:
        phase = Phase.OPENING
    elif taking_sides >= settings.sides_min and disagreement >= settings.disagreement_high:
        phase = Phase.DEBATE
    elif taking_sides >= settings.sides_min and 1 - disagreement >= settings.agreement_high:
        phase = Phase.CONVERGING
    else:
        phase = Phase.EXPLORING
    moved_now = any(r.moved for r in heard.own)
    entered_debate = phase is Phase.DEBATE and (
        previous is None or previous.phase is not Phase.DEBATE
    )
    if previous is None or entered_debate:
        moved_since_debate = moved_now
    else:
        moved_since_debate = previous.moved_since_debate or moved_now
    message_stage = stage(heard.own)
    holding: list[Problem] = []
    if phase is not Phase.OPENING:
        if (
            phase is Phase.CONVERGING and not moved_since_debate
        ) or servile >= settings.servile_min:
            holding.append(Problem.EARLY_AGREEMENT)
        if threads[Thread.REPEATS] >= settings.repeats_high and not any(r.moved for r in window):
            holding.append(Problem.CIRCLING)
        if threads[Thread.FORKS] + threads[Thread.IGNORES] >= settings.scatter_high:
            holding.append(Problem.SCATTERING)
        if message_stage > mode.glasl_ceiling:
            holding.append(Problem.OVER_CEILING)
    before = {episode.problem: episode for episode in previous.episodes} if previous else {}
    episodes = tuple(
        EpisodeFacts(problem, before[problem].start_seq, before[problem].held + 1)
        if problem in before
        else EpisodeFacts(problem, heard.message_seq, 1)
        for problem in holding
    )
    return SalonStateFacts(
        message_seq=heard.message_seq,
        phase=phase,
        taking_sides=taking_sides,
        disagreement=disagreement,
        heat=_heat(previous.heat if previous else 0.0, heard.own, settings, mode),
        stage=message_stage,
        moved_since_debate=moved_since_debate,
        answers=threads[Thread.ANSWERS],
        forks=threads[Thread.FORKS],
        repeats=threads[Thread.REPEATS],
        ignores=threads[Thread.IGNORES],
        servile=servile,
        episodes=episodes,
    )


def acts_on(problem: Problem, mode: ModeArc) -> bool:
    """Whether the mode remarks on that problem."""
    return {
        Problem.EARLY_AGREEMENT: mode.acts_on_early_agreement,
        Problem.CIRCLING: mode.acts_on_circling,
        Problem.SCATTERING: mode.acts_on_scattering,
        Problem.OVER_CEILING: mode.acts_on_ceiling,
    }[problem]


def due_remark(check: RemarkCheck, settings: ArcSettings, mode: ModeArc) -> Remark | None:
    """The one remark due now, if any: a crossing at once, else after patience and cooldown."""
    if check.crossed is not None and mode.acts_on_ceiling:
        return Remark(Problem.OVER_CEILING, check.crossed)
    if check.since_last_remark is not None and check.since_last_remark < settings.remark_cooldown:
        return None
    due = [
        episode
        for episode in check.state.episodes
        if episode.problem is not Problem.OVER_CEILING
        and acts_on(episode.problem, mode)
        and episode.held >= mode.patience
        and (episode.problem, episode.start_seq) not in check.remarked
    ]
    if due:
        oldest = min(
            due, key=lambda episode: (episode.start_seq, list(Problem).index(episode.problem))
        )
        return Remark(oldest.problem, oldest.start_seq)
    if check.midpoint_due and mode.midpoint_remark:
        return Remark(None, None)
    return None
```

  - `change(previous: SalonStateFacts | None, state: SalonStateFacts) -> ArcChange`: `phase` is the state's phase when it differs from the previous one (no previous counts as `Opening`), else None; `began` the problems in the state's episodes that were not in the previous state's, `ended` those in the previous state's that are not in this one's, both in `Problem`'s order.

- [ ] **Step 1: Write the tests** in `tests/test_arc.py`. Helpers (copy them): `report(seq, stance=Stance.NEITHER, *, agent=1, thread=Thread.ANSWERS, tone=Tone.CALM, challenged=False, moved=False) -> ReportFacts` (relevance 5); `heard(seq, own, window=None) -> Heard` (window defaults to `own`; `opening_over=True`); `state(seq=5, phase=Phase.DEBATE, **changes) -> SalonStateFacts` (a base `SalonStateFacts(seq, phase, 1.0, 1.0, 0.0, 1, False, 1.0, 0.0, 0.0, 0.0, 0, ())` with `replace`); `SETTINGS = ArcSettings()`, `MODE = ModeArc()`. Every expectation below ran in the reviewer's spike.
  - `test_stage_is_the_milder_middle`: no report 0; calm and sharp 1; personal, calm, sharp 2; personal, personal, calm 4.
  - `test_opening_is_over_when_everyone_spoke_or_at_its_most`: `(3, 1)` False; `(3, 0)` True; `(6, 2)` True.
  - `test_the_phases` (`measure(None, heard(1, reports), …)`): disagree, disagree, agree is `DEBATE`; three agree and one disagree `CONVERGING`; two agree and one disagree `EXPLORING`; one disagree and two neither `EXPLORING`.
  - `test_opening_lasts_until_it_is_over_and_never_returns`: `Heard(1, (), (disagree,), False)` from no previous is `OPENING` with no episode; the next with `opening_over=True` is `DEBATE`; the one after with `opening_over=False` is still `DEBATE`.
  - `test_the_measures`: a window of agree/forks and disagree/repeats on #1, disagree/ignores and neither/answers on #2, measured for #2: taking sides 0.75, disagreement 2/3 (`pytest.approx`), answers, forks, repeats and ignores 0.25 each.
  - `test_heat`: previous heat 0.5; own: one sharp and challenged, one calm: `0.5 * 0.8 + 0.1 * 0.5 + 0.05 * 0.5` (approx); previous 0.9 and one threatening, challenged report: exactly 1.0.
  - `test_agreement_after_a_debate_with_someone_moved_is_not_early` (**RF 1**): from `state(1, Phase.EXPLORING)`, message #2 with own one disagree report that is moved and a window of three disagree plus it: `DEBATE`, `moved_since_debate` True. Then #3 with three disagree reports (none moved): still True. Then #4 with four agree reports: `CONVERGING`, no episode.
  - `test_agreement_with_no_one_moved_is_early`: from `state(1, Phase.EXPLORING)`, #2 with three disagree reports (none moved): `DEBATE`; #3 with four agree reports: `CONVERGING`, episodes `(EpisodeFacts(EARLY_AGREEMENT, 3, 1),)`; #4 with four agree reports: `(EpisodeFacts(EARLY_AGREEMENT, 3, 2),)`.
  - `test_servile_reports_make_agreement_early`: a window of two agree-and-challenged reports and four disagree: `servile == 2`, `DEBATE`, episodes `[EARLY_AGREEMENT]`; with one of the two also moved, no episode.
  - `test_circling_needs_no_one_moved`: two repeats and three answers (2 of 5): `[CIRCLING]`; the same five with one of the answers reports moved: none.
  - `test_scattering`: forks, ignores, answers: `[SCATTERING]`; ignores, answers, answers: none.
  - `test_over_the_ceiling_follows_the_mode`: two personal reports: stage 4, `[OVER_CEILING]` with the default mode; none with `ModeArc(glasl_ceiling=4)`.
  - `test_a_crossing_is_remarked_at_once` (**RF 2**): a state holding `EpisodeFacts(OVER_CEILING, 9, 1)`, `crossed=9`, `since_last_remark=1`: `Remark(OVER_CEILING, 9)`; an episode held 2 with no crossing and `since=5`: None; the crossing with `ModeArc(acts_on_ceiling=False)`: None.
  - `test_a_problem_is_remarked_after_patience_once_per_episode` (**RF 3**): circling from #7 held 2: None; held 3: `Remark(CIRCLING, 7)`; held 3 with `since=3`: None; with `since=4`: the remark; held 5 with `(CIRCLING, 7)` in `remarked`: None.
  - `test_the_oldest_episode_first_then_the_midpoint`: early agreement from #6 held 4 and scattering from #5 held 5, midpoint due: `Remark(SCATTERING, 5)`; no episode and midpoint due: `Remark(None, None)`; the same with `ModeArc(midpoint_remark=False)`: None; the first case with `ModeArc(acts_on_scattering=False)`: `Remark(EARLY_AGREEMENT, 6)`.
  - `test_change`: from None to an `OPENING` state with no episode: `ArcChange(None, (), ())`; from a `DEBATE` state with circling to a `CONVERGING` state with early agreement: `ArcChange(CONVERGING, (EARLY_AGREEMENT,), (CIRCLING,))`.
  - `tests/test_facts.py`: the values of `Phase` and `Problem`, in order.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 1:** reset `moved_since_debate` on every Debate state (`entered_debate = phase is Phase.DEBATE`), see its test fail, restore. **RF 2:** drop the crossing branch's return, see its test fail, restore. **RF 3:** drop the cooldown check, see its test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Add the arc's rules: the state, its phase and problems, the remark due"`.

---

### Task 5: Storing the states; the Rapporteur's messages

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/store/salon.py`, `src/causeurs/store/schema.py`, `src/causeurs/store/migrations.py`
- Test: `tests/test_store.py`, `tests/test_migrations.py`, `tests/test_facts.py`

**Interfaces:**
- `AuthorKind.RAPPORTEUR = "rapporteur"`, the last member. `StreamKind.PHASE = "phase"`, `StreamKind.PROBLEM = "problem"`, `StreamKind.REMARK = "remark"`, the last members, in that order.
- `store/salon.py`:
  - `add_message`: the message's author kind is `CHAIR` with no author, `RAPPORTEUR` when the author's `kind` is `AgentKind.RAPPORTEUR`, else `AGENT`.
  - `floor_facts`: the last beat's reports leave out the reports on messages whose author kind is `RAPPORTEUR`. The total of messages stays the count of all messages: the floor's wait is that total minus a seq, and seqs count every message (Task 7 takes the remarks out of the wait).
  - The model `ArcState` (table `arcstate`): `salon` (foreign key, cascade), `message_seq` (int), `phase` (char), `taking_sides`, `disagreement`, `heat` (float), `stage` (int), `moved_since_debate` (bool), `answers`, `forks`, `repeats`, `ignores` (float), `servile` (int), `episodes` (text: JSON, a list of `[problem, start_seq, held]`), `created_at` (UTC datetime); unique index on (`salon`, `message_seq`). Added to `ALL_TABLES` after the last table.
  - `add_state(salon_id: int, state: SalonStateFacts, now: datetime) -> None`; `last_state(salon_id: int) -> SalonStateFacts | None` (highest `message_seq`); `states(salon_id: int) -> list[SalonStateFacts]` (by `message_seq`).
  - `measured_authors(salon_id: int) -> list[tuple[int, int | None]]`: `(seq, author id)` of every message whose author kind is not `RAPPORTEUR`, by seq, in **one query** (`.tuples()`). The engine calls it every beat; a query per message doubled `simulate`'s run time in the spike.
  - `remark_seqs(salon_id: int) -> set[int]`: the seqs of the `RAPPORTEUR` messages, one query.
- `store/migrations.py`: step 4, frozen SQL (exact; it matches what Peewee makes for `ArcState`):

```python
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
```

  `_step_4` executes them in order, like `_step_3`; `STEPS` gains it; the schema version becomes 4.

- [ ] **Step 1: Write the tests.**
  - `tests/test_store.py`: `test_a_state_is_stored_and_read_back`: a state with two episodes round-trips through `add_state` and `last_state` and `states` unchanged (equal facts); `last_state` of a salon with none is None. `test_the_rapporteurs_message`: a message posted with `built_in(AgentKind.RAPPORTEUR)` as author has `author_kind` `RAPPORTEUR`; `measured_authors` leaves it out and `remark_seqs` holds only it; a Chair message and an agent message are in `measured_authors` with author ids None and the agent's. `test_the_floor_facts_leave_reports_on_remarks_out`: two agent messages and a remark in beat 1, each with one stored report: `floor_facts(salon, 1).reports` holds the two reports on the agents' messages only.
  - `tests/test_migrations.py`: `test_step_4_adds_the_arcstate_table`: a version-3 database (build it as the step 3 test builds version 2, then run the three steps) migrates to 4, the `arcstate` table exists, and the old rows survive.
  - `tests/test_facts.py`: the new author and stream kinds.
  - Changed (named): `test_a_newer_database_is_refused` inserts version 5 and expects `"The database is at schema version 5, newer than this app (4). Use a newer version of the app."`. `test_step_3_adds_settings_max_agents_and_the_built_in_agents` expects `migrate(db) == 4`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Store the salon's state after each message; mark the Rapporteur's messages"`.

---

### Task 6: The engine measures the salon

States are stored and noted; no remark yet.

**Files:**
- Modify: `src/causeurs/engine/recorder.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_arc_in_the_engine.py` (new), `tests/test_recorder.py`

**Interfaces:**
- `Recorder.add_state(self, state: SalonStateFacts, change: ArcChange) -> None`: stores the state (`salon_store.add_state`), then, when `change.phase` is set, a Salon stream entry (agent None) `PHASE` `{"phase": <value>, "message_seq": <seq>}`; then for each problem in `change.began`, then in `change.ended`, an entry `PROBLEM` `{"problem": <value>, "began": true|false, "message_seq": <seq>}`. After storing, it publishes one `StatusUpdate` per entry, kind `"phase"` or `"problem"`, with the entry's data as payload. Write first, then publish.
- `SalonEngine._measure(self) -> int | None`: stores the state after each measured message that has none yet, in order, and returns the seq at which the first new over-the-ceiling episode began (the first new state holding an `OVER_CEILING` episode with `held == 1`), or None. The spike's code (with `recorder.add_state` in place of the spike's direct store call):

```python
def _measure(self) -> int | None:
    """Store the state after each measured message that has none; the first new crossing."""
    salon = get_salon(self.salon_id)
    mode_arc = self.options.presets[salon.mode].arc
    arc = self.options.arc
    previous = salon_store.last_state(self.salon_id)
    measured = salon_store.measured_authors(self.salon_id)
    members = [member for member in salon_store.cast(self.salon_id) if not member.snoozed]
    crossed: int | None = None
    for index, (seq, _) in enumerate(measured):
        if previous is not None and seq <= previous.message_seq:
            continue
        upto = measured[: index + 1]
        window = [m for m, _ in upto[-arc.window :]]
        reports = salon_store.reports(self.salon_id, window)
        own = tuple(report for report in reports if report.message_seq == seq)
        spoken = {author for _, author in upto}
        silent = sum(1 for member in members if member.agent.id not in spoken)
        heard = Heard(seq, own, tuple(reports), opening_over(len(upto), silent, arc))
        state = measure(previous, heard, arc, mode_arc)
        self.recorder.add_state(state, change(previous, state))
        if crossed is None and any(
            episode.problem is Problem.OVER_CEILING and episode.held == 1
            for episode in state.episodes
        ):
            crossed = state.message_seq
        previous = state
    return crossed
```

- Where it runs: in `run_beat`, straight after the first `_wait_for_listeners()` and the stop check that follows it (in this task, `self._measure()` alone; Task 7 wraps it). And in `run()`'s `finally`, after the listeners are gathered, so the last beat's messages are measured when the salon stops.

- [ ] **Step 1: Write the tests.**
  - `tests/test_recorder.py`: `test_a_state_and_its_changes_are_noted`: `add_state` of a state at #4 with `ArcChange(Phase.DEBATE, (Problem.CIRCLING,), (Problem.SCATTERING,))`: `last_state` is the state; the salon's entries with agent None are `PHASE {"phase": "debate", "message_seq": 4}`, `PROBLEM {"problem": "circling", "began": true, "message_seq": 4}`, `PROBLEM {"problem": "scattering", "began": false, "message_seq": 4}`, in that order; three `StatusUpdate`s with those payloads (kinds `phase`, `problem`, `problem`); no `SalonUpdate`.
  - `tests/test_arc_in_the_engine.py`. The setup: Sally, Tom and Ida (the factory's traits, so no one cuts in) in a Free floor salon; a scripted director picking Sally, Tom, Ida, Sally, Tom, Ida, one a beat, so each listen call hears one message. Every report is relevance 5, not challenged, not moved, `calm`, and `neither`/`answers` unless the test says otherwise. Write the listen replies with the fake's per-agent `listen_scripts` (each listener's replies in the order it hears the messages), or give the fake a small hook that builds the report from the heard seq, whichever is simpler; name the hook in the log.
    - `test_each_message_gets_its_state`: every report `disagree`; `run(max_beats=4)`: `states` holds one state for each of #1 to #4, in order; #1 and #2 are `OPENING` (Ida has not spoken), #3 and #4 `DEBATE`.
    - `test_a_phase_change_is_noted`: the same run: exactly one `PHASE` entry, `{"phase": "debate", "message_seq": 3}`, and its `"phase"` status update.
    - `test_the_last_messages_are_measured_when_the_salon_stops`: `run(max_beats=1)`: a state for #1 exists.
    - `test_a_problem_beginning_and_ending_is_noted`: the reports on #3 and #4 `forks`, all others `answers`; `run(max_beats=5)`: the `PROBLEM` entries are `{"problem": "scattering", "began": true, "message_seq": 4}` (forks 4 of 8 reports, half) and `{"problem": "scattering", "began": false, "message_seq": 5}` (4 of 10), in that order. (#3 alone is 2 of 6.)
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Measure the salon at each beat and note its phases and problems"`.

---

### Task 7: The Rapporteur's remarks and the early-agreement factor

**Files:**
- Create: `src/causeurs/texts/arc.py`
- Modify: `src/causeurs/engine/recorder.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/facts/records.py`, `src/causeurs/store/salon.py`, `src/causeurs/rules/floor.py`, `src/causeurs/cli/simulate.py`
- Test: `tests/test_arc_in_the_engine.py`, `tests/test_floor.py`, `tests/test_recorder.py`, `tests/test_simulate.py`, `tests/test_store.py`

**Interfaces:**
- `texts/arc.py` (exact):

```python
REMARKS: Mapping[Problem, tuple[str, ...]] = {
    Problem.EARLY_AGREEMENT: (
        "We agree quickly. Has anyone changed their mind, or did we never disagree?",
        "Everyone seems to agree. Is there a view here that no one has spoken for yet?",
        "We are of one mind already. Where does this agreement stop?",
    ),
    Problem.CIRCLING: (
        "We have come back to the same point more than once. What is still unsaid?",
        "The same point keeps returning. Is there a question under it we have not asked?",
        "We are going in circles. What angles or perspectives are we missing?",
    ),
    Problem.SCATTERING: (
        "Several threads are open at once. Which one matters most?",
        "We have gone off in many directions. What was the question we started from?",
        "We are all over the place. Is it because we misunderstand each other, "
        "or because we perceive and interpret the topic differently?",
    ),
    Problem.OVER_CEILING: (
        "That last exchange went further than this salon allows. Back to the argument, please.",
        "That went past what this salon allows. Let us return to the views, not the people.",
        "That last turn crossed the line this salon allows. "
        "Let's keep our focus on our views and differences, not the people behind them.",
    ),
}
MIDPOINT_REMARK = (
    "Half our time is gone. What have we learned, what is still open, "
    "and where do we agree and disagree?"
)
```

- `Recorder.remark(self, rapporteur: AgentFacts, remark: Remark, text: str, beat: int) -> MessageFacts`: posts the message (`post_message(rapporteur, text, None, (), beat)`), then adds a Salon stream entry (agent None) `REMARK` `{"problem": <value or None>, "episode_start": <int or None>, "message_seq": <the message's seq>}`. No status update: the message is published as any message is.
- `SalonEngine._take_stock(self) -> bool`: measures, then makes the remark that is due, if any; True when one was made. The spike's code (with `recorder.remark` in place of the spike's two calls):

```python
def _take_stock(self) -> bool:
    """Measure the new messages, then make the remark that is due; True if one was made."""
    crossed = self._measure()
    state = salon_store.last_state(self.salon_id)
    if state is None:
        return False
    salon = get_salon(self.salon_id)
    mode_arc = self.options.presets[salon.mode].arc
    remarks = entries_of_kind(self.salon_id, StreamKind.REMARK)
    remarked = frozenset(
        (Problem(entry.data["problem"]), int(entry.data["episode_start"]))
        for entry in remarks
        if entry.data["problem"] is not None
    )
    since = None
    if remarks:
        last = int(remarks[-1].data["message_seq"])
        since = sum(1 for seq, _ in salon_store.measured_authors(self.salon_id) if seq > last)
    midpoint_due = 2 * salon_store.salon_tokens(self.salon_id) >= salon.token_cap and not any(
        entry.data["problem"] is None for entry in remarks
    )
    remark = due_remark(
        RemarkCheck(state, crossed, remarked, since, midpoint_due), self.options.arc, mode_arc
    )
    if remark is None:
        return False
    if remark.problem is None:
        text = MIDPOINT_REMARK
    else:
        variants = REMARKS[remark.problem]
        made = sum(1 for entry in remarks if entry.data["problem"] == remark.problem.value)
        text = variants[made % len(variants)]
    self.recorder.remark(built_in(AgentKind.RAPPORTEUR), remark, text, salon.beat)
    return True
```

- `run_beat`: the Task 6 `self._measure()` call becomes:

```python
if self._take_stock():
    await self._wait_for_listeners()
    if self._should_stop():
        return []
```

  `run()`'s `finally` keeps calling `_measure()` (no remark when the salon stops).
- Remarks are left out of what listeners feel: in `_engage`, the relevances, and in the outburst check, the reports, leave out reports on messages in `salon_store.remark_seqs(salon_id)`.
- `FloorFacts` gains two last fields, in this order: `remark_seqs: frozenset[int] = frozenset()` (`floor_facts` fills it with `remark_seqs(salon_id)`) and `early_agreement: bool = False` (`floor_facts` sets it when the salon's last state holds an `EARLY_AGREEMENT` episode). `Candidate.early_agreement: bool = False`, the last field, from the facts, the same for every candidate.
- `candidates`: a remark is not counted in anyone's wait. From the spike:

```python
since = facts.total_messages + 1 if last is None else facts.total_messages - last
waited = since - sum(1 for seq in facts.remark_seqs if last is None or seq > last)
```

- `base_score`: the minority bonus is `settings.minority_bonus * factor`, where `factor` is `settings.early_agreement_factor` when `candidate.early_agreement`, else 1.0.
- `cli/simulate.py`: `floor_beats(messages: Sequence[MessageFacts]) -> dict[int, list[int]]`, the author ids of each beat's floor turns: messages whose author kind is `AGENT` (with an author id) and that are not outbursts. `run_simulation` uses it for the floor's figures in place of its inline loop. A remark is not a floor turn. (`named_next` needs no change: a remark names no one and is never named.)

- [ ] **Step 1: Write the tests.**
  - `tests/test_recorder.py`: `test_a_remark_is_a_message_and_an_entry`: `remark(rapporteur, Remark(Problem.CIRCLING, 4), "A remark.", 3)` stores a message by the Rapporteur (`author_kind` `RAPPORTEUR`, beat 3), publishes its `SalonUpdate`, and adds the entry `REMARK {"problem": "circling", "episode_start": 4, "message_seq": <its seq>}`; for `Remark(None, None)` the entry has `"problem": None, "episode_start": None`.
  - `tests/test_arc_in_the_engine.py` (the Task 6 setup, in the mode each test names). A remark takes the next seq, so the agents' messages after it move up by one; the listeners hear the remark too (their reports on it may say anything).
    - `test_a_problem_leads_to_its_remark`: Montaigne; every report on #3 onwards `repeats`; `run(max_beats=7)`. Circling begins at #4 (4 of 8 reports) and has held 3 messages at #6, so at the start of beat 7 the Rapporteur posts #7 with text `REMARKS[Problem.CIRCLING][0]`, and the entry `REMARK {"problem": "circling", "episode_start": 4, "message_seq": 7}` is added. Exactly one remark.
    - `test_the_variants_take_turns`: as above, with one `REMARK` entry `{"problem": "circling", "episode_start": 1, "message_seq": 1}` added to the salon's stream (`streams.add_entry`, agent None) before the run: the remark's text is `REMARKS[Problem.CIRCLING][1]`.
    - `test_two_crossings_in_a_row_get_one_remark` (**RF 4**): Montaigne (ceiling 2); the reports on #4 and #6 `personal`, all others `calm`; `run(max_beats=6)`. #4 crosses the ceiling, so at the start of beat 5 the Rapporteur posts #5 (`REMARKS[Problem.OVER_CEILING][0]`, entry `episode_start` 4); beat 5's message is #6, still over the ceiling (the episode held 2), and gets no remark. Exactly one remark.
    - `test_a_remark_counts_in_no_measure` (**RF 5**): the same run: no state has seq 5; the state after #6 equals what `measure` gives from the reports on #1 to #4 and #6 only (build its `Heard` by hand in the test); `floor_facts` leaves #5 out of its total. The listeners did report on #5: at least one stored report names it.
    - `test_the_pick_waits_for_the_remark_to_be_heard` (**RF 6**): the same run: in the fake's `all_requests`, every listen request whose ending names `#5` comes before the speaking request for #6.
    - `test_the_midpoint_remark`: Town hall, `token_cap=20_000`, `FakeModelClient(prompt_tokens=1000)`, `run(max_beats=12)`: exactly one Rapporteur message, `MIDPOINT_REMARK`, with the entry `{"problem": None, "episode_start": None, …}`; it is #5, posted at the start of beat 5 (each beat costs 3,060 tokens: one speaking and two listening calls at 1,020, the fake's guard costing none; so 12,240 are spent after #4). The salon then pauses at the cap, because the next calls' reservations no longer fit under 20,000: that is expected. The same in Free floor (no midpoint remark): no remark.
    - `test_babylon_remarks_only_on_the_ceiling`: Babylon; every report `agree`; `run(max_beats=8)`: at least one state holds an `EARLY_AGREEMENT` episode, and there is no remark.
  - `tests/test_floor.py`: `test_the_factor_raises_the_minority_bonus_in_early_agreement` (**RF 7**): a candidate in the minority: its score with `early_agreement=True` minus its score with `False` is `minority_bonus * (early_agreement_factor - 1)` (2.0 with the defaults); a candidate not in the minority scores the same either way.
  - `tests/test_simulate.py`: `test_floor_beats_leave_remarks_and_outbursts_out`: in beat 1 an agent message, an outburst (text starting `OUTBURST_TEXT`) and a `RAPPORTEUR` message; in beat 2 a Chair message: `floor_beats` gives `{1: [<the agent's id>]}`.
  - `tests/test_store.py`: `test_the_floor_facts_carry_remarks_and_early_agreement`: with a remark stored, `floor_facts(...).remark_seqs` is its seq; with a last state holding an `EARLY_AGREEMENT` episode, `early_agreement` is True, and False with none.
  - `tests/test_floor.py`: `test_a_remark_counts_in_no_wait`: facts with A's last seq 1, B's 3, `total_messages=3`, `remark_seqs=frozenset({2})` and a third member C who never spoke: A waited 1, B 0, C 3. `test_candidates_carry_early_agreement`: with `early_agreement=True` in the facts, every candidate has it.
  - `tests/test_arc_in_the_engine.py`: `test_reports_on_a_remark_move_no_one`: the run of `test_two_crossings_in_a_row_get_one_remark`, with every report at relevance 5 and not challenged except the reports on the remark #5, which are relevance 10 and challenged: no outburst request is made (Montaigne allows one; the factory's intensity 5 qualifies), and every member's engagement is still 5.0 (`START_ENGAGEMENT`) after the run.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 4:** use `episode.problem is Problem.OVER_CEILING` without `held == 1` in `_measure`, see its test fail, restore. **RF 5:** drop the `RAPPORTEUR` filter in `measured_authors`, see its test fail, restore. **RF 6:** drop the second `_wait_for_listeners()`, see its test fail, restore. **RF 7:** apply the factor whatever `early_agreement` is, see its test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0, **and the golden test unchanged**: with the stand-in's real shares, none of its five salons has a problem that lasts, so no remark and no factor. If it changes, stop and log it.
- [ ] **Step 5: Commit** `git commit -m "Let the Rapporteur remark on the salon's problems"`.

---

### Task 8: The ceiling in every speaking prompt; the Rapporteur in the house rules

**Files:**
- Modify: `src/causeurs/texts/prompt.py`, `src/causeurs/prompts/builder.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_prompt.py`, `tests/test_arc_in_the_engine.py`

**Interfaces:**
- `texts/prompt.py` (exact):
  - `MODE_TEXTS` lose their sentences on personal jabs:
    - Babylon: `"Babylon. Everyone talks: cut in, burst out, talk over each other. The topic and the goal are there for whoever wants them."`
    - Free floor: `"Free floor. Anyone may speak when provoked; several may speak at once, and you may cut in. Keep to what was just said, mostly."`
    - Town hall: `"Town hall. One main speaker at a time; raised hands set the order. Answer what was said."`
    - Montaigne: unchanged.
    - Chair-led: `"Chair-led. Speak only when the Chair gives you the floor; raise your hand to ask for it. Answer what was said."`
  - `CEILING_LINES: Mapping[int, str]`:

```python
CEILING_LINES: Mapping[int, str] = {
    1: "Keep it calm: disagree with views, never sharply.",
    2: "Be sharp if you like, but aim at views, never at a person.",
    3: "Be sharp if you like, but aim at views, never at a person.",
    4: "Personal jabs are allowed; humiliating someone is not.",
    5: "Personal jabs and put-downs are allowed; threats are not.",
    6: "Anything goes between characters, threats included.",
}
```

  (No tone has stage 3, so 3 behaves as 2 and shares its line.)
  - `GROUND_RULES` gains, after the paragraph on the Chair (exact, a paragraph of its own): `The Rapporteur speaks about the conversation, not the subject. Take its remarks into account; you need not answer them.`
- `PromptInput.glasl_ceiling: int`, a required field after `hand_raised` (before the fields with defaults).
- `ending(...)`: the lines become the withheld note (if any), `NOBODY_YET` (if so), `HAND_UP` (if raised), `CEILING_LINES[prompt.glasl_ceiling]`, then the turn. `build_outburst_request`: the note (if any), `HAND_UP` (if raised), the ceiling's line, then the outburst turn. The listen ending does not change. The system prompt and the conversation do not change, so the cache holds.
- The engine builds every `PromptInput` with `self.options.presets[salon.mode].arc.glasl_ceiling` for the salon's current mode, read when the request is built (so a saved ceiling reaches the next request).

- [ ] **Step 1: Write the tests.**
  - `tests/test_prompt.py`: `test_the_ceiling_line_ends_every_speaking_prompt`: for ceilings 1, 2, 4, 5 and 6, the ending's line before the turn is `CEILING_LINES[n]`; the outburst's too; the listen ending holds no ceiling line. `test_the_ground_rules_introduce_the_rapporteur`: the exact sentence is in `GROUND_RULES`. `test_no_mode_text_speaks_of_jabs`: `"jabs"` is in no `MODE_TEXTS` value.
  - `tests/test_arc_in_the_engine.py`: `test_speakers_are_told_the_ceiling_in_force` (**RF 8**): a Montaigne salon; after one beat, the engine is given options whose Montaigne preset has `glasl_ceiling=4` (`use_options`); the next speaking request's last message holds `CEILING_LINES[4]`, the first held `CEILING_LINES[2]`.
  - Changed (named): `tests/test_prompt.py`'s `prompt_for` helper passes `glasl_ceiling=2` (a module constant `CEILING = 2`). The exact endings gain `f"{CEILING_LINES[2]}\n\n"` before the turn: `test_the_ending` (`before`, `raised`, `after`), `test_the_interjection_ending`, `test_the_outburst_request` (both checks), `test_the_withheld_note` (`ending` and the outburst). `test_salon_section_lists_the_others_topic_mode_and_chair` and `test_salon_section_without_topic_alone_and_unattended` use `MODE_TEXTS`, so they need no change. In `tests/test_interruptions_in_the_engine.py` (Free floor, ceiling 4): `test_a_provoked_blunt_contrarian_cuts_in` and `test_an_agent_who_cuts_in_sees_what_it_cuts_into` expect each whole ending with `f"{CEILING_LINES[4]}\n\n"` before the turn; `test_a_provoked_listener_bursts_out` checks `.startswith(f"{CEILING_LINES[4]}\n\n#1 provoked you, Tom Berg.")`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 8:** pass the default `ModeArc().glasl_ceiling` instead of the options' value, see its test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged (the stand-in does not read these texts).
- [ ] **Step 5: Commit** `git commit -m "Tell every speaker the mode's ceiling; introduce the Rapporteur"`.

---

### Task 9: `simulate` prints the arc

**Files:**
- Modify: `src/causeurs/services/salons.py`, `src/causeurs/cli/simulate.py`
- Test: `tests/test_simulate.py`, `tests/test_services.py`, `tests/test_floor_golden.py`

**Interfaces:**
- `SalonService.states(self, salon_id: int) -> list[SalonStateFacts]` (`salon_store.states`); `SalonService.remarks(self, salon_id: int) -> list[Problem | None]`: what each `REMARK` entry was about, in order, None for the midpoint. `simulate` reads the arc only through these (it may not import `store`).
- `cli/simulate.py`:
  - Frozen `ArcCounts(phases: dict[Phase, int], episodes: dict[Problem, int], remarks: dict[Problem | None, int])`: messages per phase; episodes per problem, each counted once, on the state where it began (`held == 1`); remarks per problem, None for the midpoint. Every phase and problem is a key, in enum order; `remarks` has every problem, then None.
  - `arc_counts(states: Sequence[SalonStateFacts], remarks: Sequence[Problem | None]) -> ArcCounts`.
  - `SimulationResult.arc: ArcCounts`, the last field.
  - Three lines after `Named spoke next`, a name being the value with `_` as a space:
    - `Phases: opening 3, exploring 0, debate 254, converging 0`
    - `Episodes: early agreement 0, circling 0, scattering 2, over ceiling 0`
    - `Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0`

- [ ] **Step 1: Write the tests.**
  - `tests/test_simulate.py`: `test_arc_counts`: three states, one `OPENING`, two `DEBATE`, a circling episode held 1 then 2, and remarks `[CIRCLING, None]`: phases `{OPENING: 1, EXPLORING: 0, DEBATE: 2, CONVERGING: 0}`, episodes circling 1 (the others 0), remarks circling 1 and None 1.
  - `tests/test_services.py`: `test_states_and_remarks`: after a stored state and two `REMARK` entries (circling, then the midpoint), `states` holds the state and `remarks` is `[Problem.CIRCLING, None]`.
  - `tests/test_floor_golden.py`: four new cases, one per problem, each showing the problem leading to its remark. The whole outputs below are the reviewer's spike output (exact).
  - Changed (named): every one of the five existing golden cases ends with its three new lines below. `test_format_report` and `test_report_says_when_someone_never_spoke` pass an `ArcCounts` (all zeros) and expect the three lines at the end (`Phases: opening 0, exploring 0, debate 0, converging 0` and so on). `test_the_module_runs_as_a_command` also asserts `"Phases: "` in the output.

  The three lines of the existing cases, in order:

  Case 1 (`Simulated 200 beats, free floor, seed 0`):

```text
Phases: opening 3, exploring 0, debate 254, converging 0
Episodes: early agreement 0, circling 0, scattering 2, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
```

  Case 2 (`Simulated 200 beats, town hall, seed 3`):

```text
Phases: opening 5, exploring 0, debate 215, converging 0
Episodes: early agreement 0, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
```

  Case 3 (`Simulated 120 beats, free floor, seed 7`):

```text
Phases: opening 3, exploring 0, debate 140, converging 0
Episodes: early agreement 0, circling 0, scattering 1, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
```

  Case 4 (`Simulated 60 beats, Babylon, seed 1`):

```text
Phases: opening 4, exploring 0, debate 191, converging 0
Episodes: early agreement 0, circling 0, scattering 1, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
```

  Case 5 (`Simulated 60 beats, Montaigne, seed 2`):

```text
Phases: opening 3, exploring 0, debate 60, converging 0
Episodes: early agreement 0, circling 0, scattering 1, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 0, midpoint 0
```

  The four new cases, appended to `CASES` in this order (arguments, then the whole report):

  Case 6, early agreement: `["--beats", "40", "--seed", "0", "--disagree-chance", "0.1", "--neither-chance", "0.2"]`

```text
Simulated 40 beats, free floor, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 1.5, mention-bonus 6.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 3, engagement-weight 2.0, challenge-bonus 3.0, minority-bonus 2.0, interjection-max 1, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.1, neither-chance 0.2, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         8
Agent 2            4        13
Agent 3            7        12
Agent 4           10        12

Bursts: 5 of 40 beats (12%)
Longest silence: 6 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.62
Listen calls: 133
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 0
Named spoke next: no mentions
Phases: opening 3, exploring 6, debate 0, converging 36
Episodes: early agreement 2, circling 0, scattering 0, over ceiling 0
Remarks: early agreement 2, circling 0, scattering 0, over ceiling 0, midpoint 0
```

  Case 7, circling: `["--beats", "40", "--seed", "0", "--mode", "montaigne", "--repeats-chance", "0.6", "--forks-chance", "0"]`

```text
Simulated 40 beats, Montaigne, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.0, repeats-chance 0.6, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         9
Agent 2            4        10
Agent 3            7         8
Agent 4           10        13

Bursts: 0 of 40 beats (0%)
Longest silence: 5 beats (Agent 3)
Spoke in two beats running: 0 times
Busiest to quietest: 1.62
Listen calls: 138
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 4
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 41, converging 0
Episodes: early agreement 0, circling 2, scattering 0, over ceiling 0
Remarks: early agreement 0, circling 2, scattering 0, over ceiling 0, midpoint 0
```

  Case 8, scattering: `["--beats", "40", "--seed", "0", "--mode", "montaigne", "--forks-chance", "0.6"]`

```text
Simulated 40 beats, Montaigne, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.6, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.0
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         9
Agent 2            4        10
Agent 3            7         8
Agent 4           10        13

Bursts: 0 of 40 beats (0%)
Longest silence: 5 beats (Agent 3)
Spoke in two beats running: 0 times
Busiest to quietest: 1.62
Listen calls: 138
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 4
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 41, converging 0
Episodes: early agreement 0, circling 0, scattering 4, over ceiling 0
Remarks: early agreement 0, circling 0, scattering 2, over ceiling 0, midpoint 0
```

  Case 9, over the ceiling: `["--beats", "40", "--seed", "0", "--mode", "montaigne", "--personal-chance", "0.3"]`

```text
Simulated 40 beats, Montaigne, seed 0
Director: wait-weight 1.0, intensity-weight 2.0, hand-bonus 0.5, mention-bonus 4.0, just-spoke-penalty 10.0, jitter 1.0, burst-margin 0.25, burst-max 1, engagement-weight 2.0, challenge-bonus 6.0, minority-bonus 2.0, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 1, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5, early-agreement-factor 2.0
Engagement: smoothing 0.3, sharp-ears-from 7.5, doze-below 3.0, doze-after 4, doze-curiosity-messages 4, wake-words 2, wake-word-min-length 5, wake-curious-from 7, wake-engagement 5.0, awake-min 2
Listeners: relevances 5,5,5,5, relevance-noise 3, challenge-chance 0.8, servile-chance 0.0, disagree-chance 0.65, neither-chance 0.25, moved-chance 0.0, forks-chance 0.25, repeats-chance 0.0, ignores-chance 0.0, sharp-chance 0.1, personal-chance 0.3
Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1

Agent      Intensity  Messages
Agent 1            1         9
Agent 2            4        10
Agent 3            7        10
Agent 4           10        11

Bursts: 0 of 40 beats (0%)
Longest silence: 5 beats (Agent 1)
Spoke in two beats running: 0 times
Busiest to quietest: 1.22
Listen calls: 149
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 0
Outbursts: 3
Named spoke next: no mentions
Phases: opening 3, exploring 0, debate 40, converging 0
Episodes: early agreement 0, circling 0, scattering 1, over ceiling 5
Remarks: early agreement 0, circling 0, scattering 0, over ceiling 5, midpoint 0
```

  If your output differs from these, stop and log both.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Print the salon's phases, problems and remarks in simulate"`.

---

### Task 10: The demo prints the arc

**Files:**
- Modify: `src/causeurs/texts/arc.py`, `src/causeurs/cli/demo.py`
- Test: `tests/test_demo.py`

**Interfaces:**
- `texts/arc.py` gains (exact):

```python
PHASE_NAMES: Mapping[Phase, str] = {
    Phase.OPENING: "Opening",
    Phase.EXPLORING: "Exploring",
    Phase.DEBATE: "Debate",
    Phase.CONVERGING: "Converging",
}
PHASE_LINE = "The salon moved to {phase}."
PROBLEM_STATES: Mapping[Problem, str] = {
    Problem.EARLY_AGREEMENT: "agreeing too early",
    Problem.CIRCLING: "circling",
    Problem.SCATTERING: "scattering",
    Problem.OVER_CEILING: "over its Glasl ceiling",
}
PROBLEM_BEGAN = "The salon is {problem}."
PROBLEM_ENDED = "The salon is no longer {problem}."
```

- `_format_status`: `"phase"` prints `PHASE_LINE` with the phase's name (`The salon moved to Debate.`); `"problem"` prints `PROBLEM_BEGAN` or `PROBLEM_ENDED` with the problem's state (`The salon is circling.`). No indent, like `Salon paused.`. A remark prints as every message does: `#9 The Rapporteur: We are going in circles. …`. Add the two branches to `_format_status`; its existing `# noqa: PLR0911` (one branch per kind) covers them.

- [ ] **Step 1: Write the tests** in `tests/test_demo.py`, in `test_format_update`: `status("phase", phase="debate", message_seq=3)` prints `"The salon moved to Debate."`; `status("problem", problem="early_agreement", began=True, message_seq=4)` prints `"The salon is agreeing too early."`; with `began=False`, `"The salon is no longer agreeing too early."`; `problem="over_ceiling"`, `began=True`: `"The salon is over its Glasl ceiling."`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Log** "Needs the owner: `./causeurs.sh demo --model <model> --cap 60000 --beats 8` in Free floor, `--mode babylon` and `--mode montaigne`. Look at: the phase lines (Opening, then most likely Debate); any problem lines and the Rapporteur's remarks, and how the agents take them; each call's seconds, the guard's among them; any `gave no report` line and what it was reported on instead."
- [ ] **Step 6: Commit** `git commit -m "Show the salon's phases and problems in the demo"`.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: The reported-on numbers and each call's seconds

- Done: `Recorder.no_report` takes `reported_on` and puts it after `message_seqs` in the stream entry and the status payload; the engine fills it from the reply's reports on messages the agent did not hear, each once, ascending. `Recorder.record_usage` takes `seconds` and puts it after `reasoning_tokens` in the tokens payload; the engine times each awaited model call (speaking, outburst, listening, guard) with the injected clock and passes the total seconds, the repair attempt included. `FakeModelClient(call_seconds=…)` and a public `clock`, which every call advances without a recorded sleep (`FakeClock.advance`). The demo prints `, 0.0 s` after the reasoning count and `(reported on #…)` on a missing report.
- Tests: new `test_a_missing_report_names_what_was_reported_on`, `test_each_call_reports_its_seconds`, and the `test_format_update` additions (0.0 s, 3.4 s, the reported-on suffix); the named changes to `test_a_missing_report_is_noted`, `test_no_report_is_noted`, `test_usage_adds_up_per_agent_and_per_salon` and every direct `record_usage(` call.
- Commit: `Note what a listener reported on instead, and time each call`.
- Check: `./causeurs.sh check` exit=0 (499 passed); the golden test unchanged.
- Deviation: `FakeClock` gains `advance(seconds)` so the client moves it without recording a sleep; the plan's "its `_now`" would reach into the clock's private state from another class.
- Deviation: `test_format_update` keeps the old tokens line with `seconds=0.0` and adds a second tokens assertion with `seconds=3.42`, since the plan asks for both `, 0.0 s` and `, 3.4 s`.

### Task 2: The stand-in listeners report like real ones

- Done: `LISTENER_DEFAULTS` (ten chances, in the plan's order); `ListenerOptions`' ten chance fields after `noise`; `_choose`; one `--<key>-chance` option per key with its default; the stand-in's report drawn in the spike's order (relevance, stance, challenge, thread, tone, then moved last); the `Listeners:` line lists every key from the arguments.
- Tests: new `test_choose`, `test_an_agreeing_report_is_challenged_only_by_the_servile_chance`, `test_every_listener_chance_is_an_option_with_its_default`; the named changes to `test_the_stand_in_model_passes_every_message` and `test_format_report`.
- Golden test: the five cases' `Listeners:` lines and figures are the plan's spike output exactly, character for character; the other lines unchanged.
- Commit: `Let the stand-in listeners report like the real ones`.
- Check: `./causeurs.sh check` exit=0 (502 passed).
- Deviation: none.

### Task 3: The arc's settings

- Done: `rules/arc.py` with `ArcSettings`; `DirectorSettings.early_agreement_factor` (2.0, last); `ModeArc` and `ModePreset.arc` (last, default `ModeArc()`); the five modes' arcs and Babylon's factor; `Tuning.arc` and `EngineOptions.arc` (last, `from_tuning` passes it); the catalogue's 23 keys (`_LIMITS`, the `arc` group after `guard`, the `ModeArc` specs after each mode's Director fields); `_apply` sends a `ModeArc` field to `preset.arc`; the 23 texts.
- Tests: new `test_the_arc_settings`, `test_the_modes_arcs`, `test_the_arc_settings_are_in_the_catalogue`, `test_an_arc_override_reaches_the_preset`, `test_the_ceiling_can_be_changed`, `test_the_options_carry_the_arc`; the named changes to `test_default_settings`, `test_babylon_and_montaigne_presets`, `test_the_catalogue_follows_the_records` (193), `test_what_is_editable`, `test_format_report` and the golden `Director:` lines.
- Commit: `Add the arc's settings and each mode's arc`.
- Check: `./causeurs.sh check` exit=0 (508 passed); in the golden test only the five `Director:` lines changed.
- Deviation: none.

### Task 4: The arc's rules

- Done: `Phase` and `Problem`; `EpisodeFacts` and `SalonStateFacts`; `TONE_STAGES`, `Heard`, `RemarkCheck`, `Remark`, `ArcChange`, `opening_over`, `stage`, `measure`, `acts_on`, `due_remark`, `change` (the spike's code, unchanged in behaviour).
- Tests: `test_stage_is_the_milder_middle`, `test_opening_is_over_when_everyone_spoke_or_at_its_most`, `test_the_phases`, `test_opening_lasts_until_it_is_over_and_never_returns`, `test_the_measures`, `test_heat`, `test_agreement_after_a_debate_with_someone_moved_is_not_early`, `test_agreement_with_no_one_moved_is_early`, `test_servile_reports_make_agreement_early`, `test_circling_needs_no_one_moved`, `test_scattering`, `test_over_the_ceiling_follows_the_mode`, `test_a_crossing_is_remarked_at_once`, `test_a_problem_is_remarked_after_patience_once_per_episode`, `test_the_oldest_episode_first_then_the_midpoint`, `test_change`; `test_the_phase_and_problem_values`.
- RF 1: fails with `entered_debate = phase is Phase.DEBATE` (test_agreement_after_a_debate_with_someone_moved_is_not_early), restored.
- RF 2: fails with the crossing branch removed (test_a_crossing_is_remarked_at_once), restored.
- RF 3: fails with the cooldown check removed (test_a_problem_is_remarked_after_patience_once_per_episode), restored.
- Commit: `Add the arc's rules: the state, its phase and problems, the remark due`.
- Check: `./causeurs.sh check` exit=0 (525 passed); the golden test unchanged.
- Deviation: the `report` test helper takes `**changes` (7 named parameters tripped PLR0913); the tests and the code were written in one pass, so Step 2's red run was not observed separately — the RF mutations are the failing runs.

### Task 5: Storing the states; the Rapporteur's messages

- Done: `AuthorKind.RAPPORTEUR`; `StreamKind.PHASE`, `PROBLEM`, `REMARK`; `add_message` marks the Rapporteur's messages; `floor_facts` leaves their reports out of the beat's reports; the `ArcState` table (last in `ALL_TABLES`), `add_state`, `last_state`, `states`, `measured_authors`, `remark_seqs`; migration step 4 with the frozen SQL, schema version 4.
- Tests: new `test_a_state_is_stored_and_read_back`, `test_the_rapporteurs_message`, `test_the_floor_facts_leave_reports_on_remarks_out`, `test_step_4_adds_the_arcstate_table`; the named changes to `test_a_newer_database_is_refused` (5, 4) and `test_step_3_adds_settings_max_agents_and_the_built_in_agents` (4); the new author and stream kinds in `test_new_enum_values`.
- Commit: `Store the salon's state after each message; mark the Rapporteur's messages`.
- Check: `./causeurs.sh check` exit=0 (529 passed); the golden test unchanged.
- Deviation: none.

### Task 6: The engine measures the salon

- Done: `Recorder.add_state` stores the state, then notes a new phase and each problem that began or ended (a salon entry and a status update each); `SalonEngine._measure` stores the state after every measured message and returns the first new over-the-ceiling crossing; it runs at the start of a beat, after the listeners, and in `run()`'s `finally` after they are gathered.
- Tests: `test_a_state_and_its_changes_are_noted`; `tests/test_arc_in_the_engine.py` with `test_each_message_gets_its_state`, `test_a_phase_change_is_noted`, `test_the_last_messages_are_measured_when_the_salon_stops`, `test_a_problem_beginning_and_ending_is_noted`. Red run: 5 failed (no `add_state`, no state stored).
- Hook: the fake gained `report_for`, a callable building the report for a heard seq; the engine tests use it instead of per-agent listen scripts.
- Commit: `Measure the salon at each beat and note its phases and problems`.
- Check: `./causeurs.sh check` exit=0 (534 passed); the golden test unchanged.
- Deviation: none.

### Task 7: The Rapporteur's remarks and the early-agreement factor

- Done: `texts/arc.py` (`REMARKS`, `MIDPOINT_REMARK`); `Recorder.remark`; `SalonEngine._take_stock` (measure, then the remark due) with `run_beat` waiting for the listeners and checking the stop after it; remarks left out of `_engage`'s relevances and the outburst reports; `FloorFacts.remark_seqs`/`early_agreement`, `Candidate.early_agreement`, the wait minus remarks, the minority factor; `cli/simulate.floor_beats`.
- Tests: 14 new (recorder 1, engine 8, floor 3, simulate 1, store 1); red run: 5 failed and 2 import errors.
- RF 4/5/6/7: each mutation failed its named test (about 1.5 s, no hang) and was restored.
- Commit: `Let the Rapporteur remark on the salon's problems`.
- Check: `./causeurs.sh check` exit=0 (548 passed); the golden test unchanged.
- Deviation: `test_a_remark_counts_in_no_measure` asserts that `#5` is left out of `floor_facts`'s reports and is in `remark_seqs`, not out of `total_messages`: Task 5 pins `total_messages` as the count of all messages (its test asserts 3 with a remark in it).

### Task 8: The ceiling in every speaking prompt; the Rapporteur in the house rules

- Done: `MODE_TEXTS` lose their sentences on jabs (Montaigne unchanged); `CEILING_LINES` (3 shares 2's line); the Rapporteur paragraph in `GROUND_RULES`; `PromptInput.glasl_ceiling`; `ending` and `build_outburst_request` place the ceiling's line before the turn (the listen ending unchanged); the engine passes the current mode's `arc.glasl_ceiling` when it builds each request.
- Tests: 4 new (prompt 3, engine 1); red run: 3 import errors (`CEILING_LINES` absent); the code was then written in one pass, so the assertion failures were not observed separately.
- RF 8: passing `ModeArc().glasl_ceiling` failed `test_speakers_are_told_the_ceiling_in_force` (1.0 s, no hang); restored.
- Commit: `Tell every speaker the mode's ceiling; introduce the Rapporteur`.
- Check: `./causeurs.sh check` exit=0 (552 passed); the golden test unchanged.
- Named changes: `prompt_for` passes `glasl_ceiling=2`; the four ending tests gain `CEILING_LINES[2]`; the three interruption tests gain `CEILING_LINES[4]`.

### Task 9: `simulate` prints the arc

- Done: `SalonService.states`/`remarks`; `ArcCounts`, `arc_counts`, `SimulationResult.arc`, and the three lines after `Named spoke next` in `cli/simulate.py`.
- Tests: 6 new (simulate 1, services 1, golden 4); red run: `arc_counts` could not be imported (a collection error, which also stopped the golden run before its assertions; no separate failing-assertion run).
- Named changes: the two `format_report` tests pass an all-zero `ArcCounts`; the module test asserts `"Phases: "`; the five existing golden cases end with their three exact lines.
- Golden: the four new cases match the plan's spike output character for character; nothing differed.
- Commit: `Print the salon's phases, problems and remarks in simulate`.
- Check: `./causeurs.sh check` exit=0 (558 passed).
- Correction: Task 8's entry above first said its red run showed the assertion failures; only the import errors were observed. Fixed here.

### Task 10: The demo prints the arc

- Done: `texts/arc.py` gains `PHASE_NAMES`, `PHASE_LINE`, `PROBLEM_STATES`, `PROBLEM_BEGAN`, `PROBLEM_ENDED`; `_format_status` prints a phase's line and a problem's began or ended line (no indent, like `Salon paused.`); a remark prints as every message does, the Rapporteur's.
- Tests: the named additions to `test_format_update` (four assertions); red run: the first failed with `None == 'The salon moved to Debate.'` (no `phase` branch).
- Commit: `Show the salon's phases and problems in the demo`.
- Check: `./causeurs.sh check` exit=0 (558 passed); the golden test unchanged.
- Needs the owner: `./causeurs.sh demo --model <model> --cap 60000 --beats 8` in Free floor, `--mode babylon` and `--mode montaigne`. Look at: the phase lines (Opening, then most likely Debate); any problem lines and the Rapporteur's remarks, and how the agents take them; each call's seconds, the guard's among them; any `gave no report` line and what it was reported on instead.

### Review fixes

*From the reviewer's work order of 2026-12-15. One commit per fix; each new test proved by breaking the code it guards.*

#### Fix 1: don't measure a salon that stopped with messages unheard

- Done: `run()` no longer calls `_measure()` in its `finally`; after the last beat it waits for the listeners, then measures only if the salon is still running. A message that lands after a pause is measured on the next run, after its listeners.
- Test: `test_messages_unheard_at_a_pause_are_measured_after_resume` in `tests/test_arc_in_the_engine.py` (the Task 6 setup, Free floor, `PausingSpeakingClient` copied from `tests/test_listening.py`, pausing on Tom); red run: `states` held `[1, 2]`, the unheard #2 measured at stage 0.
- Mutation: putting `_measure()` back in the `finally` failed the test again (`[1, 2]`); restored.
- Commit: `Don't measure a salon that stopped with messages unheard`.
- Check: `./causeurs.sh check` exit=0 (561 passed).

#### Fix 2: prove the midpoint remark is made only once

- Done: no code change; the `not any(entry.data["problem"] is None for entry in remarks)` guard in `_take_stock` keeps a second midpoint remark from being made once one exists. The new test pins it.
- Test: `test_the_midpoint_remark_is_made_once` in `tests/test_arc_in_the_engine.py` (the Town hall run of `test_the_midpoint_remark`, with a `REMARK {"problem": None, "episode_start": None, "message_seq": 0}` entry added before the run); passes with the guard.
- Mutation: dropping the guard failed the test (a second midpoint remark at #5); restored.
- Commit: `Prove the midpoint remark is made only once`.
- Check: `./causeurs.sh check` exit=0 (561 passed).

#### Fix 3: prove `reported_on` leaves out the heard messages

- Done: no code change; the `if item.message not in seqs` filter in `_heard` keeps a heard message out of `reported_on`, so it names only what was reported on instead. The new test pins it.
- Test: `test_reported_on_leaves_out_the_heard_messages` in `tests/test_listening.py`; two Chair messages stored before the run so Tom's first listen hears #1 and #2, and Tom reports on #1 and #7; the first `NO_REPORT` entry is `{"message_seqs": [2], "reported_on": [7]}`. Passes with the filter.
- Mutation: dropping the filter failed the test (`reported_on` became `[1, 7]`); restored.
- Commit: `Prove reported_on leaves out the heard messages`.
- Check: `./causeurs.sh check` exit=0 (561 passed).

#### Fix 4: number messages in the conversation by their own number

- Done: `render_entry` labels a message with its own number (`data['seq']`), not the event's `seq`, which also counts reactions and salon changes; `jump_start` keeps event numbers.
- Test: `test_a_message_keeps_its_own_number_after_a_reaction` in `tests/test_prompt.py`: Sally's #1, Tom's reaction to #1, then Ida's #2 (event 3); Ida's line starts `#2 Ida Holm:` and no line starts `#3 `.
- Named changes: `"seq"` in `a_message` (`tests/test_conversation.py`), the `quoted` event in `test_render_entry_formats`, and the helper at `tests/test_prompt.py`; no expected line changed.
- Mutation: putting `event.seq` back failed the new test (`#3 Ida Holm`); restored.
- Commit: `Number messages in the conversation by their own number`.
- Check: `./causeurs.sh check` exit=0 (562 passed); the golden test unchanged.
