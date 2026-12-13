# Phase 2c: Interruptions and Two New Modes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-2c-interruptions` from `main` (`git switch -c phase-2c-interruptions`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** Agents can cut in (interjections) and burst out (outbursts), each mode deciding how much; Babylon and Montaigne join as modes; the modes' prompt texts follow the dynamics spec; sharpening ears and `mention_bonus` are retuned with `simulate`; every command is tested as it is run.

**Architecture:** An interjection is decided at the pick by a pure rule (`rules/interruptions.py`): after the mode's floor rule picks, provoked, blunt, contrary members join the beat and compose alongside the speaker, with an ending that says they cut in. An outburst is decided as a listen reply lands, by a pure rule on that agent's reports: a short speaking call made inside the agent's listen loop, so the next pick waits for it. Both are numbers in `DirectorSettings`, per mode; a count of 0 means the mode has none. The outburst's history (each agent's cooldown, how many in the current beat) is read from the agents' streams, so it survives a restart.

**Tech Stack:** Python 3.11, Peewee 4, `openai`, Pydantic 2, pytest with pytest-asyncio (auto mode). No new dependency, no migration.

**Spec:** `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*The modes*, *Montaigne mode*), `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Who speaks*, *Modes*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 6, 8, 9, 15), `docs/roadmap.md` (*Phase 2c*), `CLAUDE.md`. The template and conventions: `docs/superpowers/plans/2026-12-12-phase-2b-listening-and-engagement.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. No migration step.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly. Datetimes are timezone-aware UTC.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. Imports inside `causeurs` are absolute.
- Write first, then publish. Interjections and outbursts are stream entries and `StatusUpdate`s; their messages are ordinary messages. Nothing new enters the salon events table.
- **The golden test** (`tests/test_floor_golden.py`) passes unchanged in every task except: Task 3, which adds the seven new fields to each case's `Director:` line and changes nothing else in it (and the same line in `tests/test_simulate.py::test_format_report`); and Task 7, which re-records it as that task says.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004). New settings live in `DirectorSettings` (per mode, `modes/preset.py`) or `PromptSettings` (`prompts/settings.py`), with the defaults given here.
- Exact texts (prompt text, toasts, logs, payload keys, enum values, report lines) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a text, a default or a behaviour that an existing test asserts, the task names the test and its new assertion. Any other change to an existing assertion: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- **A command is tested as it is run** (`CLAUDE.md`): a test that runs `python -m causeurs.cli.<name>` in a subprocess.

## Settled with the owner (2026-12-13)

- **Listening stays one call per message as it lands,** so an agent can react to the first message of a burst while the second is still being written. The extra listen calls come only in bursts, and only in modes that have them.
- **Interjections are decided at the pick** (by the rules, not the engine's timing): after the floor rule picks, up to `interjection_max` members join the beat (Free floor 1, Babylon 3, the other modes 0): those provoked by the last beat (they reported *challenged* or *disagree*) with politeness at most 3 and contrarianism at least 7, best score first. They compose alongside the speaker (a full message, not seeing its line), told in their ending that they cut in.
- **Outbursts are decided as a listen reply lands:** a report that says *challenged*, with relevance at least 8, from an agent of intensity at least 5, grants a short speaking call right after the listen call: at most 60 tokens, at the listen reasoning level (so on gpt-oss it shares the listen calls' cache). At most once per 5 messages per agent; at most `outburst_max` outbursts **per beat** (between two picks), first come first served (Babylon 3; Free floor, Town hall and Montaigne 1; Chair-led 0). No dice: the rule is deterministic. The agent may stay silent. An outburst may answer an outburst, within the beat's cap. (First settled as a cap per message; the plan check found that five or more provoked agents could then chain outbursts without end, each one a new message, so the next pick never came. The owner chose the cap per beat, 2026-12-13.) It is not a pick, so no penalty for having just spoken, but its message resets the agent's waiting.
- **Sharpening ears takes several high reports:** `smoothing` 0.3 and `sharp_ears_from` 7.5 (were 0.5 and 7.0). Three reports of 9 in a row (two of 10, six of 8). Dozing takes one report more: five reports of 0 at curiosity 0, not four.
- **`mention_bonus` per mode:** Free floor 6 (was 20), Montaigne 4, Babylon 1; Town hall and Chair-led keep 20 (there a mention is a rule, not a weight). The ground rules' `@` line asks for `@` only for someone addressed in particular.
- **All five modes' prompt texts** follow the dynamics table (below, Task 2).
- **A failed listen call is not retried** (unchanged from 2b).
- **Speaking and listening calls cache apart on gpt-oss-120b,** which writes the reasoning level at the start of its prompt; kept, since one cache would cost more reasoning tokens.
- **Every command is tested as it is run:** demo with `--help`, simulate with a few beats.

**The simulate runs behind the numbers** (the stand-in model; the commands are in the session's notes, the figures here):

| Question | Runs | Result |
|---|---|---|
| Sharpening ears | 60 beats, 4 agents, reports fixed at 9, at 8/9, or noisy around 5–8 | 0.5/7.0 (today): sharpens after 1–2 reports. **0.3/7.5:** after 3 reports of 9, 6 of 8; an agent around 7±2 sharpens 26% of the time, around 8±2 90%, around 6±3 almost never; 1–6 state changes in 60 beats. 0.5/8.5: 3 reports of 9, but 8s never, and 7–9 changes with noise. |
| `mention_bonus`, Free floor | 80 beats, a mention in 90% of messages | The named agent speaks next: 100% at 20, 98% at 10, **91% at 6**, 88% at 4, 73% at 2. Bursts stay rare at any weight when one agent is named. |
| Babylon | 100 beats, 5 agents, intensities 1,3,5,7,10, mentions 50%, hands 20% | burst margin 1.0: 49% bursts; **2.0: 73%**; 3.0: 88%. Penalty 10 or 3: no one speaks twice running; **1.0: 13 times**, busiest to quietest 1.21; 0: 34 times. |
| Montaigne | 100 beats, 4 agents, one voice, challenges 30% | `challenge_bonus` 4, **6**, 8: busiest to quietest 1.43, **1.27**, 1.22; no bursts. |

**Calls the reviewer made inside those** (the owner may veto in review):

1. Interjectors are ranked by `base_score`, the floor score without its random draw, so ranking them draws nothing from the random source and the golden figures stay put until Task 7.
2. No one cuts in when the Chair has given the floor, or when the floor rule picked nobody.
3. An interjector is marked picked (it spoke a full message in the beat), so it gets the penalty for having just spoken.
4. An outburst message carries the salon's beat as stored when it lands (the beat whose messages were being heard), so its mentions and the reports on it count for the next pick, like any message of that beat.
5. The new `DirectorSettings` fields default to *none* (`interjection_max` 0, `outburst_max` 0); each preset switches them on. Until Task 7 no preset does, so the mechanics land without changing how the floor is shared.
6. Outburst failures get their own toasts, naming the outburst, not a "skipped turn".
7. `simulate` leaves outburst messages out of its floor figures (they are not turns) and counts them apart.
8. `tests/test_listening.py` keeps 2b's engagement values (0.5 and 7.0) explicitly: its tests are about the mechanics, and new tests pin the new defaults.
9. The demo gets `--mode`, so the owner can try Babylon and Montaigne against a real model.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/modes/babylon.py`, `modes/montaigne.py` | domain | The two new presets |
| `src/causeurs/modes/preset.py` | domain | The seven new `DirectorSettings` fields |
| `src/causeurs/rules/floor.py` | domain | `base_score`; `Candidate.politeness`, `.disagreed` |
| `src/causeurs/rules/interruptions.py` | domain | `interjectors`, `outburst_target`, `OutburstHistory` |
| `src/causeurs/texts/prompt.py`, `texts/toasts.py` | domain | Mode texts, the two endings, the outburst toasts |
| `src/causeurs/prompts/builder.py`, `prompts/settings.py` | domain | The turn ending as a parameter; the outburst request |
| `src/causeurs/store/streams.py` | infrastructure | `entries_of_kind` |
| `src/causeurs/engine/recorder.py`, `engine/salon_engine.py` | application | Interjections at the pick; outbursts in the listen loop |
| `src/causeurs/cli/simulate.py`, `cli/demo.py` | presentation | New modes, options and figures; the demo's new lines |

## Review Focus

1. **A provoked, blunt, contrary agent cuts in.** It composes alongside the picked speaker, both requests made before either message lands, its ending says it cuts in, and it is marked picked. Test in Task 5. Guards: the `interjectors(...)` call in `run_beat`.
2. **Two listeners provoked in one beat in Free floor.** Exactly one bursts out; five always-provoked agents never chain outbursts past the beat's cap. Tests in Task 6. Guards: `this_beat` counted from the stream entries (pass 0 instead and two burst out).
3. **The next pick waits for an outburst.** The outburst has landed before the next pick. Test in Task 6. Guards: `await self._burst_out(...)` inside the listen loop (start it as a separate task instead and the pick comes first).
4. **A pause while an outburst waits for the ceiling.** The outburst call never starts; the run ends with no listener left. Test in Task 6. Guards: the `_should_stop()` check inside `_burst_out`'s slot.
5. **The ceiling holds with interjections and outbursts.** Never more calls in flight than the ceiling. Test in Task 6. Guards: the `SPEAKING` slot in `_burst_out`.
6. **Sharpening ears takes three reports of 9 by default.** Test in Task 7. Guards: the new defaults of `smoothing` and `sharp_ears_from`.
7. **Demo and simulate run as commands.** Tests in Task 1 (and Task 2 for a new mode). Guards: each module's `if __name__ == "__main__":` block.

---

### Task 1: Demo and simulate tested as they are run

**Files:**
- Test: `tests/test_demo.py`, `tests/test_simulate.py`

**Interfaces:** none new. Both modules already end with `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 1: Add the tests** (as `tests/test_backup.py` runs its command: `subprocess.run([sys.executable, "-m", …], capture_output=True, text=True, check=False)`):
  - `test_demo.py::test_the_module_runs_as_a_command`: `python -m causeurs.cli.demo --help`: return code 0; `"usage: causeurs.sh demo"` in stdout. (`--help` needs no model and no `.env`.)
  - `test_simulate.py::test_the_module_runs_as_a_command`: `python -m causeurs.cli.simulate --beats 3`: return code 0; the first line of stdout is `Simulated 3 beats, free floor, seed 0`.
- [ ] **Step 2: Run** `uv run pytest tests/test_demo.py tests/test_simulate.py -v`. Expected: both pass at once (the code is there). **RF 7:** remove each module's `if __name__ == "__main__":` block in turn, see its test fail, restore.
- [ ] **Step 3: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 4: Commit** `git commit -m "Test demo and simulate as they are run"`.

---

### Task 2: Babylon and Montaigne, and the modes' texts

**Files:**
- Create: `src/causeurs/modes/babylon.py`, `src/causeurs/modes/montaigne.py`
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/modes/__init__.py`, `src/causeurs/texts/prompt.py`, `src/causeurs/cli/simulate.py`, `src/causeurs/cli/demo.py`
- Test: `tests/test_prompt.py`, `tests/test_floor.py`, `tests/test_simulate.py`, `tests/test_demo.py`

**Interfaces:**
- `Mode` (values exact), members in this order, from chaos to order: `BABYLON = "babylon"`, `FREE_FLOOR = "free_floor"`, `TOWN_HALL = "town_hall"`, `MONTAIGNE = "montaigne"`, `CHAIR_LED = "chair_led"`. The `mode` columns are text: no migration.
- `modes/babylon.py`: `BABYLON = ModePreset(Mode.BABYLON, "score", False, DirectorSettings(hand_bonus=0.3, mention_bonus=1.0, just_spoke_penalty=1.0, burst_margin=2.0, burst_max=4, challenge_bonus=0.0))`. Its docstring says the penalty is below what `DirectorSettings`' docstring asks, on purpose: Babylon lets an agent speak two beats running.
- `modes/montaigne.py`: `MONTAIGNE = ModePreset(Mode.MONTAIGNE, "score", False, DirectorSettings(hand_bonus=0.5, mention_bonus=4.0, burst_max=1, challenge_bonus=6.0))`.
- `PRESETS` holds all five, in `Mode`'s order.
- `causeurs.texts.prompt` (exact):

```python
MODE_TEXTS = {
    Mode.BABYLON: (
        "Babylon. Everyone talks: cut in, burst out, talk over each other. The topic and the "
        "goal are there for whoever wants them. Personal jabs are allowed."
    ),
    Mode.FREE_FLOOR: (
        "Free floor. Anyone may speak when provoked; several may speak at once, and you may "
        "cut in. Keep to what was just said, mostly. Personal jabs are rare here."
    ),
    Mode.TOWN_HALL: (
        "Town hall. One main speaker at a time; raised hands set the order. Answer what was "
        "said. No personal jabs."
    ),
    Mode.MONTAIGNE: (
        "Montaigne. No one hands out the floor; the salon governs itself, one voice at a time. "
        "Say what you think, plainly, and contradict when you disagree. Answer what was said. "
        "Give reasons, not rank, and ask why and how. When you are persuaded, say so: "
        "conceding is honourable. Losing a point is no grudge. Speak to each other, not to an "
        "audience. The aim is a good hunt, not a verdict."
    ),
    Mode.CHAIR_LED: (
        "Chair-led. Speak only when the Chair gives you the floor; raise your hand to ask for "
        "it. Answer what was said. No personal jabs."
    ),
}
```

  `MODE_NAMES` gains `Mode.BABYLON: "Babylon"` and `Mode.MONTAIGNE: "Montaigne"`. In `GROUND_RULES` the sentence `Address someone directly with @ and their name.` becomes `Address someone directly with @ and their name, only when you speak to them in particular.`
- `cli/simulate.py`:
  - `--mode` choices: `babylon`, `free_floor`, `town_hall`, `montaigne` (default `free_floor`; Chair-led is left out: nobody would speak).
  - **The Director options default to the chosen mode's preset:** `parse_args` first reads `--mode` alone (a parser with `add_help=False` and `parse_known_args`), then gives each `DirectorSettings` option the default `getattr(PRESETS[Mode(mode)].director, name)`.
  - `run_simulation` replaces the director settings of the chosen mode's preset only.
  - `MODE_NAMES` gains `Mode.BABYLON: "Babylon"`, `Mode.MONTAIGNE: "Montaigne"`.
- `cli/demo.py`: `--mode`, choices the five `Mode` values, default `free_floor`; the salon is created in `Mode(args.mode)`.

- [ ] **Step 1: Write the tests:**
  - `test_prompt.py`: `test_every_mode_has_its_text_and_name` (`set(MODE_TEXTS) == set(Mode) == set(MODE_NAMES)`; `MODE_TEXTS[Mode.MONTAIGNE]` ends with `"The aim is a good hunt, not a verdict."`); `test_the_ground_rules_ask_for_at_only_in_particular`. Changed (named), each old mode text replaced by the new one from `MODE_TEXTS`: `test_prompt.py` (the assertion holding `"Mode: Free floor. Anyone may speak when provoked; several may speak at once."`; the one in the salon-section test holding the Town hall text; `test_salon_section_without_topic_alone_and_unattended`, the Chair-led text) and `test_conversation.py` (the mode change rendered as `"(The Chair changed the mode. " + MODE_TEXTS[Mode.TOWN_HALL] + ")"`).
  - `test_floor.py`: `test_every_mode_has_a_preset` (`list(PRESETS) == list(Mode)`); `test_babylon_and_montaigne_presets` (floor rule `"score"` for both; every value above).
  - `test_simulate.py`: `test_the_director_options_default_to_the_modes_preset` (`settings_from_args(parse_args(["--mode", "montaigne"])) == PRESETS[Mode.MONTAIGNE].director`; with `"--mode", "montaigne", "--burst-max", "2"`: `burst_max` 2); `test_simulate_runs_montaigne_as_a_command` (subprocess, `--mode montaigne --beats 3`: return code 0, first line `Simulated 3 beats, Montaigne, seed 0`). Changed (named): `test_every_director_setting_is_an_option_with_its_default` compares with `PRESETS[Mode.FREE_FLOOR].director`.
  - `test_demo.py`: changed (named) `test_parse_args_defaults` also asserts `args.mode == "free_floor"`; new `test_the_mode_is_an_option` (`parse_args(["--model", "m", "--mode", "babylon"]).mode == "babylon"`; `"--mode", "nonsense"` raises `SystemExit`).
- [ ] **Step 2: Run** them. Expected: FAIL (`Mode` has no `BABYLON`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged (Free floor and Town hall still use `DirectorSettings()`).
- [ ] **Step 5: Commit** `git commit -m "Add Babylon and Montaigne, and rewrite the modes' texts"`.

---

### Task 3: The interruption rules

Pure functions, no engine change.

**Files:**
- Create: `src/causeurs/rules/interruptions.py`
- Modify: `src/causeurs/modes/preset.py`, `src/causeurs/rules/floor.py`
- Test: `tests/test_interruptions.py`, `tests/test_floor.py`, `tests/test_floor_golden.py` (the `Director:` lines only)

**Interfaces:**
- `DirectorSettings` + (at the end, in this order): `interjection_max: int = 0`, `interject_politeness_max: int = 3`, `interject_contrarianism_min: int = 7`, `outburst_max: int = 0`, `outburst_relevance_min: int = 8`, `outburst_intensity_min: int = 5`, `outburst_cooldown: int = 5`.
- `Candidate` + (at the end): `politeness: int = 5`, `disagreed: bool = False`. `candidates()` fills them: `politeness` from the profile; `disagreed` = any of the agent's reports in `facts.reports` says *disagree*.
- `causeurs.rules.floor.base_score(candidate: Candidate, settings: DirectorSettings) -> float` — every term `RulesDirector.score` adds today except the random draw, **in the same order**; `RulesDirector.score` becomes `base_score(...)` plus the draw, last. (Same terms, same order, so the floats and the golden figures do not move.)
- `causeurs.rules.interruptions`:
  - `interjectors(view: FloorView, picked: Sequence[int]) -> list[int]` — `[]` when `view.floor_agent_id` is not None, `picked` is empty, or `interjection_max` is 0. Otherwise the candidates not in `picked` that are provoked (`challenged` or `disagreed`), with `politeness <= interject_politeness_max` and `contrarianism >= interject_contrarianism_min`, ranked by `base_score` (highest first, then agent id), the first `interjection_max` of them.
  - `OutburstHistory(last_seq: int | None, this_beat: int)` (frozen) — the message the agent last burst out at, and how many outbursts the salon's current beat has had (every agent's).
  - `outburst_target(reports: Sequence[ReportFacts], intensity: int, history: OutburstHistory, settings: DirectorSettings) -> int | None` — `None` when `outburst_max` is 0 or `intensity < outburst_intensity_min`. Otherwise the highest `message_seq` among the reports that say *challenged*, have `relevance >= outburst_relevance_min`, and, when `last_seq` is not None, with `seq - last_seq >= outburst_cooldown`; `None` when there is none, or when `this_beat >= outburst_max`.

- [ ] **Step 1: Write `tests/test_interruptions.py`** (candidates and reports built by hand; settings `replace(DirectorSettings(), interjection_max=1, outburst_max=1)` unless said):
  - `test_an_interjector_is_provoked_blunt_and_contrary` (three candidates not picked, each missing one condition — not provoked, politeness 4, contrarianism 6 — and one with all three: only that one)
  - `test_disagreeing_provokes_like_a_challenge`
  - `test_interjectors_come_best_score_first_up_to_the_max` (two qualifiers: max 1 gives the higher `base_score`; max 3 gives both, higher first)
  - `test_no_one_cuts_in_when_the_floor_was_given_nobody_was_picked_or_the_mode_has_none`
  - `test_a_picked_agent_never_cuts_in`
  - `test_an_outburst_needs_a_challenge_relevance_and_intensity` (challenged at 8, intensity 5: the seq; relevance 7, or not challenged, or intensity 4: `None`)
  - `test_an_outburst_takes_the_newest_message` (qualifying reports on #3 and #4: 4)
  - `test_the_outburst_cooldown` (`last_seq` 3, cooldown 5: a report on #7 gives `None`, on #8 gives 8)
  - `test_outbursts_per_beat` (`this_beat` 1: `None` at max 1, the seq at max 3)
  - `test_a_mode_without_outbursts` (`outburst_max` 0: `None`)
- [ ] **Step 2: Add to `tests/test_floor.py`:** `test_the_score_is_the_base_score_plus_the_draw` (`jitter=0.0`: `RulesDirector(random.Random(0)).score(c, s) == base_score(c, s)`); `test_candidates_carry_politeness_and_disagreement`. Changed (named): `test_default_settings` gains the seven fields; `test_simulate.py::test_format_report` expects the seven fields on its `Director:` line, as the golden test does.
- [ ] **Step 3: Run** them. Expected: FAIL (no `causeurs.rules.interruptions`).
- [ ] **Step 4: Write the code.** In `tests/test_floor_golden.py`, add to each case's `Director:` line, after `minority-bonus 2.0`: `, interjection-max 0, interject-politeness-max 3, interject-contrarianism-min 7, outburst-max 0, outburst-relevance-min 8, outburst-intensity-min 5, outburst-cooldown 5`. Nothing else in that file changes.
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0; every golden figure unchanged.
- [ ] **Step 6: Commit** `git commit -m "Add the interjection and outburst rules"`.

---

### Task 4: The endings, the outburst request and the records

**Files:**
- Modify: `src/causeurs/texts/prompt.py`, `texts/toasts.py`, `src/causeurs/prompts/settings.py`, `prompts/builder.py`, `src/causeurs/facts/enums.py`, `src/causeurs/store/streams.py`, `src/causeurs/engine/recorder.py`, `engine/salon_engine.py` (one call site), `tests/fakes.py`
- Test: `tests/test_prompt.py`, `tests/test_store.py`, `tests/test_recorder.py`, `tests/test_model_client.py`

**Interfaces:**
- `PromptSettings` + `outburst_max_tokens: int = 60`.
- `causeurs.texts.prompt` (exact):

```python
INTERJECT_TURN = (
    "You cut in, {name}: someone else has the floor and is speaking now. "
    "Reply with the JSON object."
)
OUTBURST_TURN = (
    "#{seq} provoked you, {name}. You may burst out of turn with one short line, at most "
    "{max_tokens} tokens, or stay silent with an empty object. Reply with the JSON object."
)
```

- `causeurs.prompts.builder`:
  - `ending(prompt: PromptInput, turn: str = YOUR_TURN) -> str` — as today, with `turn.format(name=…)` in place of `YOUR_TURN`.
  - `build_request(prompt: PromptInput, specs: Sequence[ActionSpec], settings: PromptSettings, turn: str = YOUR_TURN) -> ChatRequest` — passes `turn` to `ending`.
  - `build_outburst_request(prompt: PromptInput, provoked_seq: int, specs: Sequence[ActionSpec], settings: PromptSettings) -> ChatRequest` — messages 1 and 2 as `build_request` makes them; message 3: `HAND_UP` (only when the hand is raised) and `OUTBURST_TURN` (`seq`, `name`, `max_tokens=settings.outburst_max_tokens`), joined with a blank line; `max_tokens = settings.outburst_max_tokens + settings.reasoning_allowance_tokens`; `reasoning_effort = reasoning_effort(listen_effort(agent.reasoning_effort))`; model and temperature as `build_request`.
- `StreamKind` + `INTERJECTED = "interjected"`, `BURST_OUT = "burst_out"`.
- `causeurs.store.streams.entries_of_kind(salon_id: int, kind: StreamKind) -> list[StreamEntryFacts]` — the salon's entries of that kind, every agent's, in order.
- `Recorder.interjected(self, agent: AgentFacts, beat: int) -> None` — stream entry `interjected` {`beat`}; then `StatusUpdate("interjected", {"agent_id", "agent_name", "beat"})`.
- `Recorder.burst_out(self, agent: AgentFacts, message_seq: int, beat: int) -> None` — the outburst is granted: stream entry `burst_out` {`message_seq`, `beat`} (the message it bursts out at, the salon's beat); then `StatusUpdate("burst_out", {"agent_id", "agent_name", "message_seq"})`. It is written when granted, so an outburst the agent then keeps silent (or a pause stops) still counts for the cooldown and the beat's cap.
- `Recorder.message_too_long(self, agent: AgentFacts, text: str, tokens: int, limit: int) -> None` — the entry's `limit` is the `limit` given. `_turn` passes `agent.max_tokens` (no behaviour change).
- `causeurs.texts.toasts` (exact):

```python
OUTBURST_TOO_LONG = (
    "{name}'s outburst was not shown: it was {tokens} tokens, over the outburst length of {limit}."
)
OUTBURST_CUT_OFF = (
    "{name}'s outburst was lost: the reply was cut off at {tokens} tokens, "
    "{reasoning} of them reasoning."
)
OUTBURST_CALL_FAILED = "{name}'s outburst was lost: the model call failed."
OUTBURST_REPLY_INVALID = "{name}'s outburst was lost: the reply was not valid."
```

  and `LandingTexts(too_long: str, cut_off: str, call_failed: str, reply_invalid: str)` (frozen), `TURN_TEXTS = LandingTexts(MESSAGE_TOO_LONG, CUT_OFF, CALL_FAILED, REPLY_INVALID)`, `OUTBURST_TEXTS = LandingTexts(OUTBURST_TOO_LONG, OUTBURST_CUT_OFF, OUTBURST_CALL_FAILED, OUTBURST_REPLY_INVALID)`.
- `tests/fakes.py`: `is_outburst_request(request: ChatRequest) -> bool` — the third message contains `"provoked you, "`. Outburst requests are speaking requests: they go to `requests` and play the speaking script.

- [ ] **Step 1: Write the tests:**
  - `test_prompt.py`: `test_the_interjection_ending` (a prompt with one message in its conversation, so the ending has no `NOBODY_YET`; `build_request(..., turn=INTERJECT_TURN)`: the ending is `"You cut in, Sally Fisher: someone else has the floor and is speaking now. Reply with the JSON object."`; messages 1 and 2 equal `build_request`'s); `test_the_outburst_request` (ending `"#4 provoked you, Sally Fisher. You may burst out of turn with one short line, at most 60 tokens, or stay silent with an empty object. Reply with the JSON object."`, with `HAND_UP` and a blank line before it when the hand is raised; messages 1 and 2 equal `build_request`'s; `max_tokens` 2060; `reasoning_effort` `"low"` for an agent at medium and `"none"` for one at off).
  - `test_store.py`: `test_entries_of_kind` (entries of two kinds from two agents: only the asked kind, in order).
  - `test_recorder.py`: `test_interjections_and_outbursts_go_to_the_stream_and_the_hub_not_the_salon` (entries and status payloads exact; no salon event); `test_message_too_long_keeps_its_limit` (limit 60 in the entry).
  - `test_model_client.py`: `test_fake_client_tells_outburst_requests` (an outburst request is in `requests`, not `listen_requests`, and `is_outburst_request` is true for it, false for a speaking request).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** Nothing calls the new pieces yet.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Add the interjection and outburst endings, requests and records"`.

---

### Task 5: Interjections in the engine

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_interruptions_in_the_engine.py` (new; copy the `Rig`, `rig` and `member` helpers from `tests/test_listening.py`)

**Interfaces:**
- In `run_beat`, after `picked = self.deps.director.pick(view)`: `cutting_in = interjectors(view, picked)`. Every agent in `picked + cutting_in` is marked picked and joins `_busy`; for each one cutting in, `Recorder.interjected(agent, beat)` after `mark_picked`. Its request is `build_request(..., turn=INTERJECT_TURN)`; the picked agents' requests are as before. All compose together, as a burst does. `run_beat` returns `picked + cutting_in`.
- Test helper in the new file: `with_director(mode: Mode = Mode.FREE_FLOOR, **changes: int | float) -> EngineOptions` — `EngineOptions` whose `presets` are `PRESETS` with that mode's director settings replaced by `replace(preset.director, **changes)`.

- [ ] **Step 1: Write the tests** (Sally, Tom, Ida; Tom has politeness 2 and contrarianism 8; `with_director(interjection_max=1)`; `ScriptedDirector([[sally.id], [ida.id]])`; Tom's listen script reports `challenged: true`, relevance 5, on #1; `run(max_beats=2)`):
  - `test_a_provoked_blunt_contrarian_cuts_in` (**RF 1**): beat 2 has two speaking requests, Ida's ending `"You have the floor, Ida Holm. Reply with the JSON object."` and Tom's `"You cut in, Tom Berg: someone else has the floor and is speaking now. Reply with the JSON object."`; neither request's conversation holds the other's beat-2 message; Tom's message and Ida's are both at beat 2; Tom's `last_picked_beat` is 2; Tom's stream holds `interjected` {`beat`: 2}; an `interjected` status update was published; the second `run_beat` returned `[ida.id, tom.id]` (call `run_beat` twice instead of `run` for this assertion).
  - `test_a_polite_agent_does_not_cut_in` (Tom politeness 5: one speaking request in beat 2).
  - `test_no_one_cuts_in_where_the_mode_has_none` (the same with Town hall's preset, `interjection_max` 0 there: one request in beat 2).
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 1:** remove the `interjectors(...)` call (use `[]`), see the first test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged (no preset has interjections yet).
- [ ] **Step 5: Commit** `git commit -m "Let provoked, blunt, contrary agents cut in at the pick"`.

---

### Task 6: Outbursts in the engine

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_interruptions_in_the_engine.py`, `tests/test_simulations.py`, `tests/test_prompt_growth.py`

**Interfaces** (names the plan's, bodies the builder's):
- `_land(self, ctx: ActionContext, outcome: ReplyOutcome, limit: int, texts: LandingTexts) -> None` — what `_turn` does today after `_after_call`, unchanged, with the message length checked against `limit` and the toasts from `texts`: too long (stream entry with `limit`, the INFO log, warning toast `texts.too_long`); a reply applied; cut off (the WARNING log, warning toast `texts.cut_off`); a failed call (WARNING log, error toast `texts.call_failed`); an invalid reply (WARNING log, error toast `texts.reply_invalid`); then the agent's cap check (spent) or its awake state. `_turn` calls `_land(ctx, outcome, agent.max_tokens, TURN_TEXTS)`; nothing a turn does changes.
- `_heard(...)` now returns `int | None`: after everything it does today, when there was a reply and the member is neither *spent* nor *dozing*, the message to burst out at, from `_outburst_target`; else `None`.
- `_outburst_target(self, member: CastMember, seqs: Sequence[int]) -> int | None` — `outburst_target(` the member's reports on `seqs` (from `store.salon.reports`), its intensity, `OutburstHistory(last_seq, this_beat)`, the salon's mode's director settings `)`, where the history comes from `entries_of_kind(salon, StreamKind.BURST_OUT)`: `last_seq` the `message_seq` of this agent's last entry (`None` when it has none), `this_beat` the number of entries (every agent's) whose `beat` is the salon's stored beat.
- `_listen_loop`: after `target = self._heard(agent, seqs, outcome)`, when `target` is not None: `await self._burst_out(agent, target)`; then the loop goes on listening. The agent stays busy throughout.
- `_burst_out(self, agent: AgentFacts, seq: int) -> None`, in order: `Recorder.burst_out(agent, seq, salon.beat)` **before any await**, so a listener whose reply lands next already counts it; state *composing*; take a `SPEAKING` slot; inside it: when `_should_stop()`, set the agent's awake state and return; otherwise build `build_outburst_request` from the salon and the stretch's events as they are now (as `_listen_request` does) and make the call. After the slot: `_after_call(agent, UsageKind.SPEAKING, outcome)`, then `_land(ctx, outcome, self.options.prompt.outburst_max_tokens, OUTBURST_TEXTS)` with `ctx` = `ActionContext(recorder, salon, preset.mention_raises_hand, the members not snoozed, agent, salon.beat)`. Finally (always) `_kick()`, so the others hear it.

- [ ] **Step 1: Add to `tests/test_interruptions_in_the_engine.py`** (`with_director(outburst_max=1)`; Sally speaks #1 at beat 1; a listen reply "provoked" means a report on #1 with `challenged: true`, relevance 9):
  - `test_a_provoked_listener_bursts_out`: Tom provoked: one outburst request (`is_outburst_request`) whose ending starts `"#1 provoked you, Tom Berg."`, `max_tokens` 2060, `reasoning_effort` `"low"`; his line lands as #2, by Tom, at beat 1; Sally and Ida report on #2; Tom's stream holds `burst_out` {`message_seq`: 1}; a `burst_out` status update; his `last_picked_beat` unchanged.
  - `test_one_outburst_per_beat_in_free_floor` (**RF 2**): Tom and Ida both provoked: exactly one `burst_out` entry and one outburst request.
  - `test_provoked_agents_never_chain_outbursts` (**RF 2**): five agents, every listen reply provoked (all reports `challenged: true`, relevance 9), the free floor preset with `outburst_max=3`, `ScriptedDirector([[a1.id], [a1.id]])`, `run(max_beats=2)`: the run returns; at most 3 `burst_out` entries per beat.
  - `test_the_cooldown_holds_off_a_second_outburst`: `ScriptedDirector([[sally.id], [sally.id]])`, Tom provoked by #1 and by Sally's next line (#3): one outburst only (3 − 1 < 5).
  - `test_an_agent_who_stays_silent_says_nothing` (the outburst reply `"{}"`: no message, the usage counted as speaking).
  - `test_the_next_pick_waits_for_an_outburst` (**RF 3**): a `ScriptedDirector` subclass that records, at each `pick`, the messages stored so far: at the second pick, Tom's outburst is among them.
  - `test_a_pause_stops_an_outburst_waiting_for_its_slot` (**RF 4**): ceiling 1; a `FakeModelClient` subclass whose listen call for Ida waits on an `asyncio.Event`; Tom provoked (his listen call comes first and lands; his outburst then waits for the slot Ida holds). Run `engine.run(max_beats=1)` as a task; yield with `await asyncio.sleep(0)` until Tom's `burst_out` entry exists (at most 100 rounds, else fail); then `engine.apply(Pause())`, then set the event: no outburst request is made; `run` returns; the engine has no listener left; Tom is not *composing*.
  - `test_an_overlong_outburst_is_not_shown` (an outburst reply whose message is 300 characters: no message; a `too_long` entry with `limit` 60; the warning toast `"Tom Berg's outburst was not shown: it was {n} tokens, over the outburst length of 60."` with `n = estimate_tokens(text)`).
  - `test_a_failed_outburst_says_so` (`ModelCallError("HTTP 500")`: error toast `"Tom Berg's outburst was lost: the model call failed."`).
  - `test_a_spent_listener_does_not_burst_out` (Tom's cap below one listen call's tokens: provoked, but no outburst request).
- [ ] **Step 2: Add to `tests/test_simulations.py`:** `test_the_ceiling_holds_with_interruptions` (**RF 5**): five agents, two of them politeness 2 and contrarianism 8; ceiling 2; `RulesDirector`; the free floor preset with `interjection_max=1` and `outburst_max=3`; every listen reply provoked (a `FakeModelClient` subclass, all reports `challenged: true`, `stance: "disagree"`, relevance 9); 10 beats: `max_in_flight` ≤ 2; at least one `interjected` and one `burst_out` entry; the run returns.
- [ ] **Step 3: Add to `tests/test_prompt_growth.py`:** `test_an_outburst_shares_the_prefix` (two beats with `with_director`-style presets, `outburst_max=1`, Tom provoked by #1: for Tom's consecutive requests of any kind, message 1 equal and message 2 a prefix of the next).
- [ ] **Step 4: Run** them. Expected: FAIL.
- [ ] **Step 5: Write the code.** Then **RF 2–5:** break each guard named in *Review Focus*, see its test fail, restore; log each.
- [ ] **Step 6: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged (no preset has outbursts yet).
- [ ] **Step 7: Commit** `git commit -m "Let provoked listeners burst out with a short line"`.

---

### Task 7: The presets switch on, simulate shows it, the golden test is re-recorded

The one task that changes how the floor is shared.

**Files:**
- Modify: `src/causeurs/modes/free_floor.py`, `modes/town_hall.py`, `modes/babylon.py`, `modes/montaigne.py`, `src/causeurs/rules/engagement.py`, `src/causeurs/cli/simulate.py`
- Test: `tests/test_engagement.py`, `tests/test_listening.py`, `tests/test_simulate.py`, `tests/test_floor.py`, `tests/test_floor_golden.py`

**Interfaces:**
- Presets: `FREE_FLOOR` director `DirectorSettings(mention_bonus=6.0, interjection_max=1, outburst_max=1)`; `TOWN_HALL` `DirectorSettings(outburst_max=1)`; `BABYLON` gains `interjection_max=3, outburst_max=3`; `MONTAIGNE` gains `outburst_max=1`; `CHAIR_LED` unchanged.
- `EngagementSettings`: `smoothing: float = 0.3`, `sharp_ears_from: float = 7.5`.
- `cli/simulate.py`:
  - Options: `--politeness` and `--contrarianism` (comma-separated, one per agent, a single value for every agent; default `"5"`), given to each agent's profile; `--mention-names` (int, default 1): the stand-in's mention is `rng.sample(names, mention_names)`.
  - `SpeakerOptions(hand_chance: float, mention_chance: float, mention_names: int)` (frozen), next to `ListenerOptions`; `SimulatedModelClient(names, rng, speakers: SpeakerOptions, listeners: ListenerOptions)` (four parameters; `hand_chance` and `mention_chance` move into it).
  - `OUTBURST_TEXT = "Outburst "`. The stand-in answers an outburst request (its third message contains `"provoked you, "`) with `{"message": f"Outburst {n}"}` (`n` counting its outbursts from 1) as `ChatResult(…, 0, 0)`, drawing nothing from its random source.
  - The floor figures leave out messages whose text starts with `OUTBURST_TEXT`.
  - `named_next(messages: Sequence[MessageFacts], beats: int) -> tuple[int, int]` — over beats 1 to `beats − 1`: the beats whose floor messages @-mention someone other than their author, and of those, the beats where one of the named authors a floor message in the next beat (hits, beats). Floor messages: not starting with `OUTBURST_TEXT`.
  - `SimulationResult` + (at the end) `sharpened: int` (`agent_state` status updates to *sharpening_ears*; the store publishes only changes), `interjections: int` (`interjected` status updates), `outbursts: int` (outburst messages: the stand-in's `outbursts` count), `named_spoke_next: tuple[int, int]` (from `named_next`).
  - The report, exact: after the `Listeners:` line, `Agents: politeness 5,5,5,5, contrarianism 5,5,5,5, mention-names 1`; after `Dozed off: …`, `Sharpened ears: {n} times`, `Interjections: {n}`, `Outbursts: {n}`, then `Named spoke next: {hits} of {beats} beats with a mention`, or `Named spoke next: no mentions` when there were none.

- [ ] **Step 1: Write the tests:**
  - `test_engagement.py`: `test_sharpening_takes_three_reports_of_9_by_default` (**RF 6**; `EngagementSettings()`, from 5.0: after `[9]` and `[9, 9]` the state is *listening*, after `[9, 9, 9]` *sharpening_ears*; levels 6.2, 7.04, 7.628 within 1e-9); `test_dozing_takes_five_reports_of_0_by_default` (streaks 0, 1, 2, 3, 4 after one to five 0s; `should_doze` with curiosity 0 and 2 awake others only after the fifth). Changed (named): `SETTINGS = EngagementSettings(smoothing=0.5, sharp_ears_from=7.0)`: those tests pin the arithmetic with 2b's values.
  - `test_listening.py` (named change): every `EngineOptions` the file builds, and the `rig` helper's default, carry `engagement=EngagementSettings(smoothing=0.5, sharp_ears_from=7.0)`, so its dozing and sharpening tests keep their counts.
  - `test_floor.py`: `test_the_presets_switch_interruptions_on` (one assertion per preset: `interjection_max`, `outburst_max`, Free floor's `mention_bonus` 6.0, Town hall's 20.0).
  - `test_simulate.py`: `test_a_blunt_contrary_cast_cuts_in` (`--politeness 2 --contrarianism 8 --challenge-chance 0.5 --beats 30`: `interjections` > 0); `test_outbursts_stay_off_the_floor_figures` (`--relevances 9 --relevance-noise 0 --challenge-chance 0.5 --beats 30`: `outbursts` > 0, and the floor figures' message count, `sum(result.floor.messages.values())`, equals the stored messages not starting with `"Outburst "`, read with `causeurs.store.salon.messages(Salon.select().get().id)` (the simulation's salon is the only one in the `db` fixture's database)); `test_several_names_per_mention` (`--intensities 5,5,5,5 --mention-chance 1 --mention-names 4`: every stored message, read the same way, has three `mention_ids`, none its author's); `test_named_spoke_next` (hand-built `MessageFacts`: beat 1 names Tom, Tom speaks at beat 2; beat 2 names Ida, Ida silent at beat 3; beat 3 names Sally, the last beat of 3: `named_next(messages, 3) == (1, 2)`; no mentions: `(0, 0)`). Changed (named): `test_format_report` expects the `Director:` line of the Free floor preset (`mention-bonus 6.0`, `interjection-max 1`, `outburst-max 1`, the rest as before), the `Engagement:` line with `smoothing 0.3, sharp-ears-from 7.5`, the new `Agents:` line and the four new last lines; `test_report_says_when_someone_never_spoke` expects the report to end with `Dozed off: 0 times\nSharpened ears: 0 times\nInterjections: 0\nOutbursts: 0\nNamed spoke next: no mentions`; every `SimulationResult(...)` built by hand passes the four new fields; `test_floor.py::test_default_settings` asserts Free floor's and Town hall's presets as above (Chair-led's still `DirectorSettings()`).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Re-record the golden test.** Run each existing case through `uv run python -m causeurs.cli.simulate <argv>` and replace its expected text with the output, character for character (keep the `# noqa: E501` placement). Add two cases, recorded the same way: `["--beats", "60", "--seed", "1", "--mode", "babylon", "--intensities", "1,3,5,7,10", "--politeness", "2,5,8,2,5", "--contrarianism", "8,5,3,9,5", "--mention-chance", "0.5", "--hand-chance", "0.2", "--challenge-chance", "0.3"]` and `["--beats", "60", "--seed", "2", "--mode", "montaigne", "--mention-chance", "0.5", "--hand-chance", "0.2", "--challenge-chance", "0.3"]`. In the log, put each existing case's old and new figures side by side, and the new cases' figures. Expected direction: nobody holds the floor (busiest to quietest below 2.0 everywhere); Babylon has bursts in more than half its beats, interjections and outbursts above 0; Montaigne has no bursts and outbursts above 0. The reviewer checks the figures.
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0, with `test_simulations.py` and `test_demo.py` passing unchanged. If any other existing test fails because an interjection or outburst now happens, stop and log it.
- [ ] **Step 6: Commit** `git commit -m "Switch interruptions on per mode, retune sharpening ears and mentions"`.

---

### Task 8: The demo shows the interruptions

**Files:**
- Modify: `src/causeurs/cli/demo.py`, `README.md` (the demo paragraph: `--mode`, and the two new lines)
- Test: `tests/test_demo.py`

**Interfaces:**
- `format_update` (exact lines): `interjected` → `    {agent_name} cuts in`; `burst_out` → `    {agent_name} is provoked by #{message_seq}` (granted; the outburst itself prints as a message, if the agent speaks).

- [ ] **Step 1: Write the test:** `test_format_update` gains one assertion per new line.
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Write the code** and the README lines.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Then `./causeurs.sh simulate --mode babylon --intensities 1,3,5,7,10 --politeness 2 --contrarianism 8 --challenge-chance 0.3 --beats 60` prints `Interjections:` and `Outbursts:` above 0; put the output's last eight lines in the log.
- [ ] **Step 5: Log** "Needs the owner: `./causeurs.sh demo --model <model> --beats 6 --mode montaigne` and `--mode babylon` against the real endpoint: look for `cuts in` and `is provoked by` lines, the outbursts' length and tokens, and whether an agent stays silent when offered an outburst."
- [ ] **Step 6: Commit** `git commit -m "Show interjections and outbursts in the demo"`.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: Demo and simulate tested as they are run — done

Added `test_demo.py::test_the_module_runs_as_a_command` and
`test_simulate.py::test_the_module_runs_as_a_command` (subprocess, `python -m`).
Both passed at once, as expected. RF 7: demo fails (empty stdout) with its
`if __name__ == "__main__":` block removed; simulate fails (IndexError on no
stdout) the same way. Both restored.
`./causeurs.sh check` → exit=0, 363 tests.
Commit: "Test demo and simulate as they are run".

### Task 2: Babylon and Montaigne, and the modes' texts — done

Added `Mode.BABYLON` and `Mode.MONTAIGNE`, their presets and `PRESETS` entries,
the five `MODE_TEXTS` and `MODE_NAMES` (exact), the new `@` sentence in the ground
rules, `--mode` in demo, and simulate's options defaulting to the chosen mode's
preset (`run_simulation` replaces that preset only). Tests added/changed as named.
RED: 7 failures (no `Mode.BABYLON`, no `args.mode`). GREEN: 86 in the five files.
`./causeurs.sh check` → exit=0, 370 tests; the golden test unchanged.
Commit: "Add Babylon and Montaigne, and rewrite the modes' texts".

### Task 3: The interruption rules — done

`DirectorSettings` gained the seven fields; `Candidate` gained `politeness` and
`disagreed`, filled by `candidates()`; `base_score` holds every term but the
draw, and `RulesDirector.score` is it plus the draw, last. Added
`rules/interruptions.py` (`interjectors`, `OutburstHistory`, `outburst_target`)
and `tests/test_interruptions.py` (10 tests). Added
`test_the_score_is_the_base_score_plus_the_draw` and
`test_candidates_carry_politeness_and_disagreement`; `test_default_settings`
gained the seven fields; `test_simulate.py::test_format_report` and the golden
`Director:` lines gained them. Golden figures unchanged (old = new): 44/51/60/67
messages, 20 bursts, ratio 1.52; 48/40/57/55, 0 bursts, 1.43; 25/35/32/34, 6
bursts, 1.40. Only the `Director:` line grew, as planned. No Review Focus test
in this task.
RED: `ModuleNotFoundError`/`ImportError`. GREEN: 61 in the four files.
`./causeurs.sh check` → exit=0, 382 tests.
Commit: "Add the interjection and outburst rules".

### Task 4: The endings, the outburst request and the records — done

`PromptSettings.outburst_max_tokens` (60); `INTERJECT_TURN` and `OUTBURST_TURN`
(exact); `ending(..., turn)`, `build_request(..., turn)` and
`build_outburst_request`; `StreamKind.INTERJECTED`/`BURST_OUT`;
`streams.entries_of_kind` (with a shared `_facts` row helper);
`Recorder.interjected`, `.burst_out`, and `message_too_long(..., limit)` (the
engine passes `agent.max_tokens`); the four outburst toasts and
`LandingTexts`/`TURN_TEXTS`/`OUTBURST_TEXTS`; `fakes.is_outburst_request`. Tests
added in the four named files with exact payloads; nothing calls the new pieces
yet. No Review Focus test in this task.
RED: ImportError (missing names). GREEN: 100 in the four files.
`./causeurs.sh check` → exit=0, 388 tests; golden unchanged.
Commit: "Add the interjection and outburst endings, requests and records".

### Task 5: Interjections in the engine — done

`run_beat` asks `interjectors(view, picked)` after the pick; picked and cutting-in
agents are marked picked and made busy, each interjector gets `interjected(agent, beat)`
after `mark_picked`, its request ends with `INTERJECT_TURN`, and the beat returns
`picked + cutting_in`. New `tests/test_interruptions_in_the_engine.py` (Rig, rig and
member copied from `test_listening.py`, plus `with_director`), three tests.
RED: `[3] != [3, 2]` (no interjection). GREEN: 3 passed.
RF 1: fails with the `interjectors(...)` call removed (`cutting_in = []`).
`./causeurs.sh check` → exit=0, 391 tests; golden unchanged.
Commit: "Let provoked, blunt, contrary agents cut in at the pick".

### Task 6: Outbursts in the engine — done

`_land` factors the landing out of `_turn` (a limit and `LandingTexts`); `_heard`
returns the message to burst out at (`_outburst_target`: the agent's reports,
intensity, `OutburstHistory` from the `burst_out` stream, the mode's settings);
`_listen_loop` awaits `_burst_out`, which records before any await, takes a
`SPEAKING` slot, checks `_should_stop`, builds the request, lands it with
`OUTBURST_TEXTS`, then kicks. Nine tests in
`tests/test_interruptions_in_the_engine.py`,
`test_the_ceiling_holds_with_interruptions` in `test_simulations.py` and
`test_an_outburst_shares_the_prefix` in `test_prompt_growth.py`.
RED: 0 outburst requests. GREEN: 34 in the three files.
RF 2: `this_beat = 0` → two burst out (the chain test then never returns; killed).
RF 3: a separate task → the pick comes first. RF 4: no `_should_stop` → the paused
outburst is made. RF 5: no `SPEAKING` slot → max_in_flight 4. All restored.
`./causeurs.sh check` → exit=0, 403 tests; golden unchanged.
Commit: "Let provoked listeners burst out with a short line".

### Task 7: The presets switch on, simulate shows it, the golden test is re-recorded — done

Presets: Free floor `mention_bonus=6.0, interjection_max=1, outburst_max=1`;
Town hall `outburst_max=1`; Babylon `interjection_max=3, outburst_max=3`;
Montaigne `outburst_max=1`; Chair-led unchanged. `EngagementSettings` defaults
`smoothing=0.3`, `sharp_ears_from=7.5`. `cli/simulate.py`: `--politeness`,
`--contrarianism`, `--mention-names`, `SpeakerOptions`, the 4-parameter stand-in,
outburst replies, floor figures skip `OUTBURST_TEXT`, `named_next`, four new
`SimulationResult` fields and report lines. Tests in the four named files.
RED: ImportError (`named_next`) and the preset/engagement asserts. GREEN: 83 in the four files.
RF 6: fails with the new engagement defaults reverted (`states[0]` sharpening). Restored, diffed.
Golden, old → new (messages; ratio; listen): case 1 44/51/60/67, 1.52, 620 → 45/51/57/67, 1.49, 624;
case 2 48/40/57/55, 1.43, 600 → 46/53/48/53, 1.15, 611; case 3 25/35/32/34, 1.40, 366 →
28/34/32/38, 1.36, 380. New: Babylon 60 seed 1 — bursts 56/60 (93%), interjections 75,
outbursts 18, ratio 1.84; Montaigne 60 seed 2 — bursts 0, outbursts 5, ratio 1.50.
Deviation: `test_several_names_per_mention` checks floor messages (outbursts carry no
mentions by design). `./causeurs.sh check` → exit=0, 412 tests; `test_simulations.py` and
`test_demo.py` unchanged.
Commit: "Switch interruptions on per mode, retune sharpening ears and mentions".

### Task 8: The demo shows the interruptions — done

`format_update` prints `    {agent_name} cuts in` for `interjected` and
`    {agent_name} is provoked by #{message_seq}` for `burst_out`; the README demo
paragraph mentions `--mode` and the two lines. `test_format_update` gained the
two assertions.
RED: both lines returned `None`. GREEN: `test_format_update` passes.
Deviation: `_format_status` grew past ruff's 6-return limit (PLR0911), so its
`def` line carries `# noqa: PLR0911  # one branch per kind`; a flat dispatcher
reads better than splitting it. `./causeurs.sh check` → exit=0, 412 tests.
`./causeurs.sh simulate --mode babylon --intensities 1,3,5,7,10 --politeness 2
--contrarianism 8 --challenge-chance 0.3 --beats 60`, last eight lines:
`Spoke in two beats running: 209 times` / `Busiest to quietest: 1.17` /
`Listen calls: 357` / `Dozed off: 0 times` / `Sharpened ears: 0 times` /
`Interjections: 153` / `Outbursts: 26` / `Named spoke next: no mentions`.
Needs the owner: `./causeurs.sh demo --model <model> --beats 6 --mode montaigne`
and `--mode babylon` against the real endpoint: look for `cuts in` and `is
provoked by` lines, the outbursts' length and tokens, and whether an agent stays
silent when offered an outburst.
Commit: "Show interjections and outbursts in the demo".

### Review fix: the chain test fails instead of hanging — done

`ProvokedListenClient` counts its listen calls and reports challenges only for the
first 40; after that every report is plain (`challenged: false`, relevance 5), so a
broken cap ends the chain instead of spinning. Nothing else in the test changed.
RF 2 (chain): with `this_beat = 0` in `_outburst_target`, the test fails in 1.6s
(`assert 20 <= 3`); restored, it passes. `./causeurs.sh check` → exit=0, 412 tests.
Commit: "Make the outburst chain test fail instead of hang".
