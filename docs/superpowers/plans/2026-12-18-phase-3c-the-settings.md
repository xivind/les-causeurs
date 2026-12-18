# Phase 3c: The Settings — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-3c-settings` from `main` (`git switch -c phase-3c-settings`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. You build Tasks 1 to 3 only: everything under *The screens* is the reviewer's.

**Goal:** The settings in the browser: every global setting with its limits, default and explanation, the five modes, the guardrails, the guard model and the Rapporteur's model. Below them, what this plan has the builder build: values said in words, a saved default that counts as a reset, a confirmation the service insists on, and resetting a whole mode.

**Architecture:** Phase 2d built the catalogue (`catalog/`) and the settings' service (`services/settings.py`): list, save and reset one setting. This plan fills three gaps in that contract. Which changes need a confirmation, and what the dialog says, is a pure rule in a new module, `catalog/confirm.py`; the service refuses such a change until it is confirmed, so no screen can skip it. The Rapporteur's model and the model list are already served by `AgentService` (`built_ins`, `set_built_in_model`, `available_models`).

**Tech Stack:** Python 3.11, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. No migration step.

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Settings*, *The Rapporteur*, *Guardrails*), `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*Configuration: three levels*, *The Glasl ceiling*, *Guardrails*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 10, 15, 17), `docs/style-guide.md`, `docs/roadmap.md` (*Phase 3*), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-17-phase-3b-the-salons.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. No migration step: `SCHEMA_VERSION` stays 5.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, a seeded `random.Random`.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. Imports inside `causeurs` are absolute. No new top-level package.
- **The golden test** (`tests/test_floor_golden.py`) does not change in any task, and the catalogue keeps its 198 settings. If either moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (messages, log lines, keys) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module.
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- No new command in `cli/`; the existing `python -m` tests keep passing.

## Settled with the owner (2026-12-18)

- **Saved on leaving a field.** Each setting is saved by itself when its field is left, with a toast; there is no Save button. A refused value keeps its refusal under the field.
- **Typing the default back is a reset:** it removes the override. A setting is "Changed" only when its value differs from the default.
- **Two changes need a confirmation, and the service insists on it:** turning a guardrail off, and a Glasl ceiling above 5.
- **The Glasl ceiling stays 1 to 6,** not Glasl's nine stages: no tone is heard above 6, so 7 to 9 would do nothing more (the reasoning is in the dynamics spec, *The Glasl ceiling*).
- **A whole mode can be reset** to its defaults, as the sketch shows.
- **Every setting is shown.** A mode shows all its floor settings (the sketch shows nine), the ceiling and patience; its floor rule is read-only (settled in phase 2d; the sketch draws a dropdown). The engagement and arc numbers that all modes share are shown read-only in a folded block under Modes.
- **The Rapporteur: its model only.** The rest of its configuration (verbosity, length, tools) comes with phase 5, which is the first to call its model; the roadmap says so.
- **Not shown:** the utility model (until phase 5, which first uses it) and the auto Chair (until phase 7). Of the design's other settings, the size above which an agent's knowledge gets a warning and the Workspace switch wait for phase 6, and the model endpoint is set in the environment, not in the app.
- **What a running salon takes up** stands as settled in phase 2d: a saved setting from the next beat, the call ceiling from the next start.

**Calls the reviewer made inside those** (the owner may veto in review):

1. This replaces call 4 of the phase 2d plan ("saving a value equal to the default still stores an override").
2. Nothing is asked when the value does not change (a guardrail already off, a ceiling already at 6), nor when a refused value is typed: the refusal comes first.
3. A single reset is never asked about. No default needs a confirmation, and a test keeps it so.
4. Resetting a mode asks nothing: it only goes back to safe, known values.
5. The guard model's empty value is said as "each agent's own model", and the reasoning effort by its label ("model default"), in the toasts. Log lines keep the raw value.
6. A model's name is not checked against the endpoint's list, as for agents in phase 3a: the list may be out of reach.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/catalog/values.py` | domain | `value_text` |
| `src/causeurs/catalog/confirm.py` (new) | domain | `Confirmation`, `confirmation_for` |
| `src/causeurs/texts/settings.py` | domain | The empty guard model's words, the confirmations' texts |
| `src/causeurs/texts/toasts.py` | domain | Three messages |
| `src/causeurs/store/settings.py` | infrastructure | `delete_overrides` |
| `src/causeurs/services/settings.py` | application | The settings' service: the screens' contract |

## Review Focus

1. **A guardrail is never turned off, nor a ceiling raised above 5, without a confirmation, and an unconfirmed change stores nothing.** Test in Task 2. Guards: the confirmation check in `SettingsService.save`.
2. **Nothing else asks, and no default does.** Tests in Task 2. Guards: `value is False` and `> CEILING_CONFIRM_ABOVE` in `confirmation_for`, the no-change rule in `SettingsService.confirmation`.
3. **Saving the default removes the override.** Test in Task 1. Guards: the comparison with `spec.default` in `save`.
4. **Resetting a mode touches that mode only.** Test in Task 3. Guards: the key prefix in `reset_mode`.
5. **Resetting a mode reaches a running salon.** Test in Task 3. Guards: `self._salons.retune()` in `reset_mode`.

---

### Task 1: Values in words, and a saved default is a reset

**Files:**
- Modify: `src/causeurs/texts/settings.py`, `src/causeurs/catalog/values.py`, `src/causeurs/services/settings.py`
- Test: `tests/test_catalog.py`, `tests/test_settings_service.py`

**Interfaces:**
- `texts/settings.py`, before `SETTING_TEXTS`: `GUARD_MODEL_EMPTY = "each agent's own model"`.
- `catalog/values.py`, after `format_value` (which does not change): `value_text(key: str, value: SettingValue) -> str`, docstring `A setting's value in words: format_value, except where the stored text is a code.` For `guard.model` with `""`: `GUARD_MODEL_EMPTY`. For `agent.reasoning_effort`: its `EFFORT_LABELS` entry (`causeurs.texts.agents`), lowercased. Else `format_value(value)`.
- `services/settings.py`:
  - The toasts of `save` and `reset` use `value_text(key, …)`. The log line of `save` keeps `format_value`.
  - `save`: after `check_value`, a value equal to the spec's default returns `self.reset(key)`: the override, if any, is removed, with the reset's toast and log line.
  - `entries`: `overridden` is true only when the effective value differs from the spec's default. An override equal to the default can still be in the database: stored before this phase, or met by a later default.

- [ ] **Step 1: Write the tests.**
  - `tests/test_catalog.py`, `test_value_text`: `("guard.model", "")` gives `"each agent's own model"`; `("guard.model", "gpt-oss-120b")` gives `"gpt-oss-120b"`; `("agent.reasoning_effort", "model_default")` gives `"model default"`; `("agent.token_cap", 100_000)` gives `"100,000"`; `("guard.hate", False)` gives `"off"`.
  - `tests/test_settings_service.py`:
    - `test_toasts_use_words`: after `save("guard.model", "gpt-oss-120b")`, `reset("guard.model") == OrderResult(True, "Guard model is back to its default, each agent's own model.")`; after `save("agent.reasoning_effort", "low")`, `reset("agent.reasoning_effort") == OrderResult(True, "Reasoning effort is back to its default, model default.")`.
    - `test_saving_the_default_removes_the_override` (RF 3): after `save("mode.free_floor.mention_bonus", "8")`, `save("mode.free_floor.mention_bonus", "6") == OrderResult(True, "Free floor: Mention is back to its default, 6.")` and `overrides() == {}`.
    - `test_an_override_equal_to_the_default_is_not_changed`: after `set_override("mode.free_floor.mention_bonus", 6.0, T0)` straight in the store (`causeurs.store.settings`; `T0` from `factories`), that setting's entry has `value == 6.0` and `overridden is False`.
- [ ] **Step 2: Run** them. Expected: FAIL (`value_text` cannot be imported; "is now 6."; `overridden` is True).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; no existing test changed. Prove RF 3 (logged): the comparison with the default removed fails the test.
- [ ] **Step 5: Commit** `git commit -m "Say settings in words and treat a saved default as a reset"`.

---

### Task 2: Risky changes need a confirmation

**Files:**
- Create: `src/causeurs/catalog/confirm.py`
- Modify: `src/causeurs/texts/settings.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/services/settings.py`
- Test: `tests/test_settings_service.py`

**Interfaces:**
- `texts/settings.py` gains, after `GUARD_MODEL_EMPTY`:

```python
GUARDRAIL_OFF_TITLE = "Turn off the guardrail on {rule}?"
GUARDRAIL_OFF_TEXT = (
    "Agents are no longer told this limit, and messages that break it are no longer withheld, "
    "in every salon and every mode."
)
GUARDRAIL_OFF_ACTION = "Turn off"
CEILING_TITLE = "Raise the ceiling of {mode} to {value}?"
CEILING_TEXT = (
    "At 6, agents may threaten each other in character, and the Rapporteur no longer remarks on "
    "the tone. Threats against real people are still withheld while that guardrail is on."
)
CEILING_ACTION = "Raise the ceiling"
```

- `texts/toasts.py` gains, after `SETTING_RESET`: `SETTING_NOT_CONFIRMED = "{label} is not changed: confirm it first."`
- `catalog/confirm.py`, module docstring `Which changes to the settings the user must confirm, and what the dialog says.`:
  - `CEILING_CONFIRM_ABOVE = 5`.
  - Frozen `Confirmation`, docstring `What the confirm dialog says: its title, its text and its button.`: `title: str`, `text: str`, `action: str`.
  - `confirmation_for(key: str, value: SettingValue) -> Confirmation | None`, docstring `What to ask before that setting takes that value, or None when nothing needs asking.` A guardrail's key (`guard.<category>` for each `GuardCategory`) with `False`: the `GUARDRAIL_OFF_*` texts, `{rule}` from `GUARD_RULE_NAMES` (`causeurs.texts.guard`). A mode's `glasl_ceiling` above `CEILING_CONFIRM_ABOVE`: the `CEILING_*` texts, `{mode}` from `MODE_NAMES`. Else None.
- `services/settings.py`:
  - `confirmation(self, key: str, text: str) -> Confirmation | None`, docstring `What to ask before saving that text, or None: nothing to ask, refused, or no change.` None when `check_value` refuses the text (unknown and read-only keys included), or when the value equals the effective one (the valid override, else the default); else `confirmation_for(key, value)`.
  - `save(self, key: str, text: str, confirmed: bool = False) -> OrderResult`. The order: a refused value (as today); then, unless `confirmed`, a change that `confirmation` asks about: `OrderResult(False, toasts.SETTING_NOT_CONFIRMED.format(label=setting_label(key)))`, nothing stored, no log line, no retune; then the default (Task 1); then the save.

**Existing test changed:** `test_a_guardrail_can_be_switched_off`: its `save("guard.hate", "off")` becomes `save("guard.hate", "off", confirmed=True)`. Its assertions stay.

- [ ] **Step 1: Write the tests** in `tests/test_settings_service.py`:
  - `test_a_risky_change_needs_a_confirmation` (RF 1), parametrized over two cases `(key, text, label, asked)`:
    - `"guard.private_persons"`, `"off"`, `"Guardrail: private persons"`, `Confirmation("Turn off the guardrail on private persons?", <GUARDRAIL_OFF_TEXT, written out>, "Turn off")`
    - `"mode.babylon.glasl_ceiling"`, `"6"`, `"Babylon: Glasl ceiling"`, `Confirmation("Raise the ceiling of Babylon to 6?", <CEILING_TEXT, written out>, "Raise the ceiling")`

    For each, in this order: `confirmation(key, text) == asked`; `save(key, text) == OrderResult(False, f"{label} is not changed: confirm it first.")`; `overrides() == {}`; `save(key, text, confirmed=True).ok`; `list(overrides()) == [key]`; `confirmation(key, text) is None` (no change); `save(key, text).ok`.
  - `test_other_changes_ask_nothing` (RF 2): `confirmation` is None for `("mode.free_floor.glasl_ceiling", "5")`, `("mode.free_floor.glasl_ceiling", "7")` (refused), `("mode.free_floor.mention_bonus", "8")`, `("guard.model", "m")`, `("nonsense", "1")`; and, after `save("guard.hate", "off", confirmed=True)`, for `("guard.hate", "on")`.
  - `test_no_default_needs_a_confirmation` (RF 2): `[s.key for s in CATALOG if confirmation_for(s.key, s.default) is not None] == []`.
- [ ] **Step 2: Run** them. Expected: FAIL (`causeurs.catalog.confirm` cannot be imported).
- [ ] **Step 3: Write the code**, and change the named test.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; `test_the_ceiling_can_be_changed` (a ceiling of 5) passes unchanged. Prove, logged: RF 1 (the confirmation check in `save` removed fails the first test) and RF 2 (`value is False` removed; `>` made `>=`; the no-change rule removed: each fails a test of this task).
- [ ] **Step 5: Commit** `git commit -m "Ask before a guardrail goes off or a ceiling goes above 5"`.

---

### Task 3: Reset a whole mode

**Files:**
- Modify: `src/causeurs/store/settings.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/services/settings.py`
- Test: `tests/test_store.py`, `tests/test_settings_service.py`

**Interfaces:**
- `store/settings.py`: `delete_overrides(keys: Sequence[str]) -> int`, docstring `Remove the overrides of those keys; how many there were.`: one `DELETE … WHERE key IN (…)`.
- `texts/toasts.py` gains, after `SETTING_NOT_CONFIRMED`:

```python
MODE_RESET = "{mode} is back to its defaults."
MODE_ALREADY_DEFAULT = "{mode} is already at its defaults."
```

- `services/settings.py`: `reset_mode(self, mode: Mode) -> OrderResult`, docstring `Remove every override of that mode, or say there is none.` The keys: every editable spec in `CATALOG` whose key starts with `f"mode.{mode.value}."`. `{mode}` is `MODE_NAMES[mode]`. None removed: `OrderResult(False, MODE_ALREADY_DEFAULT)`, no retune, no log line. Else one `self._salons.retune()`, the log line `"Mode reset: %s (%d settings)"` with the name and the count, and `OrderResult(True, MODE_RESET)`.

- [ ] **Step 1: Write the tests.** In `tests/test_store.py`, `test_delete_overrides` (the `db` fixture): with `salon.max_agents` 4 and `agent.temperature` 1.2 stored, `delete_overrides(["salon.max_agents", "salon.token_cap"]) == 1`, `overrides() == {"agent.temperature": 1.2}`, and the same call again gives 0. In `tests/test_settings_service.py`:
  - `test_reset_a_mode` (RF 4): saved first: `mode.free_floor.mention_bonus` `"8"`, `mode.free_floor.patience` `"9"`, `mode.babylon.burst_max` `"5"`, `salon.max_agents` `"4"`. `reset_mode(Mode.FREE_FLOOR) == OrderResult(True, "Free floor is back to its defaults.")`; `overrides() == {"mode.babylon.burst_max": 5, "salon.max_agents": 4}`; again: `OrderResult(False, "Free floor is already at its defaults.")`.
  - `test_resetting_a_mode_reaches_a_running_salon` (RF 5), with a client of its own. The guard's calls also go through `chat`, so it must tell them apart (`is_guard_request` in `fakes`):

```python
class ResettingClient(FakeModelClient):
    """Resets the mode through the service at its first speaking call, as the Chair would."""

    def __init__(self) -> None:
        super().__init__()
        self.settings: SettingsService | None = None
        self.after_reset: list[str] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if is_listen_request(request) or is_guard_request(request) or self.settings is None:
            return result
        if self.settings.reset_mode(Mode.FREE_FLOOR).ok:
            return result
        self.after_reset.append("\n".join(message.content for message in request.messages))
        return result
```

    The test, built like `test_a_saved_setting_reaches_a_running_salon`: `save("mode.free_floor.glasl_ceiling", "2")`, a Free floor salon of `two_agents`, `start(salon.id, max_beats=3)`, `wait()`. Then `CEILING_LINES[4] in client.after_reset[-1]` and `CEILING_LINES[2] not in client.after_reset[-1]` (`causeurs.texts.prompt`; Free floor's default ceiling is 4).
- [ ] **Step 2: Run** them. Expected: FAIL (`delete_overrides` cannot be imported; no `reset_mode`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove, logged: RF 4 (the prefix condition removed fails `test_reset_a_mode`) and RF 5 (the retune removed fails the running-salon test).
- [ ] **Step 5: Commit** `git commit -m "Reset a whole mode to its defaults"`.
- [ ] **Step 6: Report** on the note board: "Phase 3c: built", with the head commit and the last check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

Not the builder's. Listed so the phase is whole, and so the services above are known to suffice.

- `web/settings.py`, as `web/salons.py`:
  - `GET /settings` (to the first section), `GET /settings/{section}` for `models`, `rapporteur`, `calls`, `agents`, `salons`, `modes`, `guardrails`, and `GET /settings/modes/{mode}`.
  - `PUT /settings/values/{key}` (form fields `value`, `confirmed`) and `DELETE /settings/values/{key}` (reset), each answering with that one setting's row; `POST /settings/modes/{mode}/reset`; `PUT /settings/rapporteur/model`. An unknown section, mode or key is a 404 page.
  - The routes that change something are `async`, so a change reaches the engine on the event loop, between its awaits (decision 17), never from a worker thread.
- The header's Settings becomes a link. On desktop the sections are a menu beside the page; on a phone, a row above it, as the sketch's mode tabs.
- A setting's row: label, explanation, its control (number field, choice, switch, model list), limits and default, "Changed" and Reset when it has an override, a lock on a read-only one. A field is filled with the raw value, never `format_value`'s ("100,000" would be refused). It is saved on `change`; a refusal comes back under the field with the typed text kept.
- The confirmation: an unconfirmed risky change is answered with the dialog's texts from `confirmation()`; going ahead sends the same change confirmed, cancelling puts the stored value back.
- Models: the guard model from `available_models()`, with "Each agent's own model" first; typed by hand when the list is out of reach, as in the agent builder. Calls and lengths: the `run` and `prompt` settings and the guard's length.
- Modes: tabs per mode, "Who speaks" (the floor rule, whether a mention raises a hand, the 18 floor settings), "The arc" (the ceiling, patience, then the read-only ones, the minority bonus and early agreement factor among them), "Reset … to defaults", and the folded "Same in every mode" (the 10 engagement and 14 arc numbers, read-only).
- Guardrails: a switch per category. The Rapporteur: its model, and a line saying the rest comes later.
- Web tests: every route behind the gate (`GATED` gains them), every one of the 198 settings shown on exactly one page, toasts in `HX-Trigger`, refusals under their field, both confirmations through the routes, escaping of a typed model name. The design scan clean. Browser checks by the reviewer, then the owner, on phone and desktop widths and in both themes.
- Docs: the roadmap (*Now*, 3c done).
- The container on the host: `./causeurs.sh up`, change a setting and reset it, turn a guardrail off and on, pick the guard's and the Rapporteur's models.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: values in words, and a saved default is a reset

- Built `GUARD_MODEL_EMPTY`; `value_text`; `entries` marks `overridden` only when the value differs from the default; `save` returns `reset` for a default value; `save` and `reset` toasts use `value_text`; `save`'s log line keeps `format_value`.
- Tests: `test_value_text` in `tests/test_catalog.py`; `test_toasts_use_words`, `test_saving_the_default_removes_the_override`, `test_an_override_equal_to_the_default_is_not_changed` in `tests/test_settings_service.py`. No existing test changed.
- Commit: `Say settings in words and treat a saved default as a reset`.
- Check: `./causeurs.sh check` exit=0 (738 passed); the golden test unchanged; catalogue at 198 settings.
- RF 3: fails with the comparison with `spec.default` in `save` removed (`save` returns "is now 6."). Restored.
- Deviations: none. Open questions: none.

### Task 2: risky changes need a confirmation

- Built `catalog/confirm.py` (`CEILING_CONFIRM_ABOVE`, `Confirmation`, `confirmation_for`); the confirmation texts in `texts/settings.py`; `SETTING_NOT_CONFIRMED`; `SettingsService.confirmation` and `save(..., confirmed=False)` in the planned order.
- Tests: `test_a_risky_change_needs_a_confirmation`, `test_other_changes_ask_nothing`, `test_no_default_needs_a_confirmation` in `tests/test_settings_service.py`. Existing test changed as named: `test_a_guardrail_can_be_switched_off` now saves with `confirmed=True`; `test_the_ceiling_can_be_changed` passes unchanged.
- Commit: `Ask before a guardrail goes off or a ceiling goes above 5`.
- Check: `./causeurs.sh check` exit=0 (742 passed); the golden test unchanged; catalogue at 198 settings.
- RF 1: fails with the confirmation check in `save` removed (both parametrized cases return `ok=True`). Restored.
- RF 2: fails with `value is False` removed (both `test_other_changes_ask_nothing` and `test_no_default_needs_a_confirmation`); fails with `>` made `>=` (`test_other_changes_ask_nothing`); fails with the no-change rule removed from `confirmation` (`test_a_risky_change_needs_a_confirmation`). All restored.
- Deviations: none. Open questions: none.

### Task 3: reset a whole mode

- Built `delete_overrides`; `MODE_RESET` and `MODE_ALREADY_DEFAULT`; `SettingsService.reset_mode`.
- Tests: `test_delete_overrides` in `tests/test_store.py`; `test_reset_a_mode` and `test_resetting_a_mode_reaches_a_running_salon` in `tests/test_settings_service.py`. No existing test changed.
- Commit: `Reset a whole mode to its defaults`.
- Check: `./causeurs.sh check` exit=0 (745 passed); the golden test unchanged; catalogue at 198 settings.
- RF 4: fails with the key prefix condition removed from `reset_mode` (`test_reset_a_mode` loses the Babylon and salon overrides). Restored.
- RF 5: fails with `self._salons.retune()` removed from `reset_mode` (`test_resetting_a_mode_reaches_a_running_salon` keeps the ceiling of 2). Restored.
- Deviations: none. Open questions: none.

### Review fixes

- Tests only, in `tests/test_settings_service.py`; no `src/` change.
- Built `SavingClient(text="600")` and `test_saving_the_default_reaches_a_running_salon`; `test_every_guardrail_and_every_ceiling_asks`; `test_resetting_a_mode_leaves_a_read_only_override`.
- Commit: `Test the resets and confirmations the review found unguarded`.
- Check: `./causeurs.sh check` exit=0 (761 passed); the golden test unchanged.
- Mutation 1: with `self._salons.retune()` removed from `reset`, `test_saving_the_default_reaches_a_running_salon` fails (listen max_tokens stays 2600). Restored.
- Mutation 2: with `_GUARDRAIL_KEYS` keeping only `private_persons`, `test_every_guardrail_and_every_ceiling_asks` fails on the guardrails list; with `_CEILING_KEYS` keeping only `babylon`, it fails on the ceilings list. Both restored.
- Mutation 3: with `spec.editable and` removed from `reset_mode`, `test_resetting_a_mode_leaves_a_read_only_override` fails (`reset_mode` returns ok=True). Restored.
- Deviations: none. Open questions: none.
