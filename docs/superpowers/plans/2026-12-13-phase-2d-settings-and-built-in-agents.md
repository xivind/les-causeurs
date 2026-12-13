# Phase 2d: Settings in the Database and the Built-in Agents — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-2d-settings` from `main` (`git switch -c phase-2d-settings`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** Every number that shapes the app is a setting with its limits, default and one-line explanation; the ones the user may change are stored in the database as overrides, checked on save, and reach new agents, new salons and the running engine; every salon has a cap and a largest cast; the Rapporteur and the auto Chair exist as agents; the demo's cast can cut in.

**Architecture:** A new domain package, `catalog/`, describes every setting (its key, kind, limits, default, whether it is editable) and turns a set of stored overrides into one frozen record of effective values, `Tuning`. Only overrides are stored (`store/settings.py`, one table): the code's presets and defaults stay the defaults, so a later retune in code reaches every installation except where the user changed that value. A new `SettingsService` saves and resets overrides; the agent and salon services read the defaults from it when they create; the salon service builds the engine's options from it at every start, and hands a running engine new options when a setting is saved (decision 17: applied synchronously, between awaits). Migration step 3 adds the table, the salon's `max_agents` and the two built-in agents.

**Tech Stack:** Python 3.11, Peewee 4, `openai`, Pydantic 2, pytest with pytest-asyncio (auto mode). No new dependency. One migration step (3).

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Settings*, *The agent builder*, *The Rapporteur*), `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*Settings*: floor settings editable, arc settings read-only), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 10, 15, 16, 17), `docs/roadmap.md` (*Phase 2d*), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-13-phase-2c-interruptions-and-two-modes.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. Exactly one new migration step, step 3 (Task 4).
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly. Datetimes are timezone-aware UTC.
- The layers (decision 15) as `tests/test_layers.py` enforces them, with the new package `catalog` in the domain layer. Only `causeurs.store` imports `peewee`. Imports inside `causeurs` are absolute.
- **The golden test** (`tests/test_floor_golden.py`) and `tests/test_simulations.py` pass unchanged in every task. If either fails, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (labels, explanations, toasts, keys, names) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it. A test that guards a loop must fail, not hang, when the loop breaks.
- **A command is tested as it is run** (`CLAUDE.md`): the existing `python -m` tests of `demo` and `simulate` keep passing.

## Settled with the owner (2026-12-13)

- **Only overrides are stored.** The database holds the values the user changed; the effective value is the override, or else the code's default (the mode presets in `modes/`, the records in `catalog/records.py`). *Reset to default* deletes the override. A retune in code needs no migration.
- **Editable:** the call ceiling, the listen length, the reasoning allowance; the four defaults for new agents (max length, temperature, reasoning effort, token cap); the two salon defaults (token cap, most agents); each mode's floor settings. **Read-only** (shown with limits, default and explanation, never stored): the engagement numbers, the conversation window and kept part, the quote length, the outburst length, the messages per listen call, the rest between beats, the model timeout, and each mode's structure (floor rule, whether a mention raises a hand).
- **A saved setting reaches a running salon from its next beat:** the service hands the running engine new options. The call ceiling keeps its size until the next start or resume.
- **The built-in agents are created by migration step 3,** named `The Rapporteur` and `The auto Chair`, with no model (empty) until the user sets one, and the default Tech for new agents. Nothing calls their models before phases 5 and 7.
- **Salon defaults:** most agents 6 (limits 2 to 20); salon token cap 500,000 (10,000 to 10,000,000), never off; agent token cap 100,000 (1,000 to 10,000,000). A salon whose cast is larger than its maximum is refused.

**Calls the reviewer made inside those** (the owner may veto in review):

1. `minority_bonus` is read-only, though it sits in `DirectorSettings`: the dynamics spec counts it among the arc settings. The other 17 `DirectorSettings` fields are editable.
2. A stored override that no longer fits (its key gone, the setting now read-only, its value outside the limits) is ignored, never deleted: the database keeps what the user wrote.
3. Values the commands pass directly (the demo's `--cap`, simulate's unlimited cap, a cast size per command) are not checked against the limits: limits guard what the user saves.
4. Saving a value equal to the default still stores an override; only *reset* removes one.
5. A salon stores its own `max_agents`, copied at creation like its token cap, so phase 3 can override it per salon.
6. Migration step 3 stamps the built-in agents with the real time of the migration (the store is not engine code).
7. The demo keeps three agents (the 30,000-token cap lasts 5 or 6 messages); the software architect becomes the blunt contrarian, with a position the other two dispute.
8. The model timeout is read once, when the app builds its model client (read-only anyway).
9. `catalog/` is a new package in the domain layer; decision 15's package list gains it (the reviewer edits the architecture with this plan).
10. A saved number goes through Python's own parsing: `int()` also takes `"1_000"` and `"+5"`, and a float shows with six significant digits (`1.2345678` as `1.23457`). Harmless; kept.

## The settings

Keys: `run.<field>`, `prompt.<field>`, `engagement.<field>`, `agent.<field>`, `salon.<field>`, and per mode `mode.<mode value>.<field>` (for example `mode.babylon.burst_max`). The *text key* drops the mode: `mode.burst_max`. Labels and explanations are per text key; the defaults per key. In the table, *E* marks the editable ones; kinds follow the default's type (bool: switch; int: int; float: float; str or enum: choice).

| Text key | Min | Max | E | Label | Explanation |
|---|---|---|---|---|---|
| `run.call_ceiling` | 1 | 20 | E | Calls at once | The most model calls in flight at one time, for all agents together: a roof, not a target. |
| `run.beat_rest_seconds` | 0.0 | 60.0 | | Rest between beats | Seconds the salon rests after a beat before the next pick. |
| `run.model_timeout_seconds` | 10.0 | 600.0 | | Model timeout | Seconds a model call may take before it fails; a timeout is retried once. |
| `prompt.quote_max_chars` | 20 | 500 | | Quote length | How many characters of a message a quote or a reaction shows. |
| `prompt.conversation_max_tokens` | 1000 | 100000 | | Conversation window | Past this many tokens, the older part of the conversation leaves every prompt in one step. |
| `prompt.conversation_keep_tokens` | 500 | 50000 | | Conversation kept | How many tokens of the conversation stay after the older part leaves. |
| `prompt.reasoning_allowance_tokens` | 0 | 32000 | E | Reasoning allowance | Tokens added to every call's limit for hidden reasoning, so a short limit never leaves an agent speechless. |
| `prompt.listen_max_tokens` | 100 | 4000 | E | Listen length | The most tokens a listen reply may write, on top of the reasoning allowance. |
| `prompt.listen_max_messages` | 1 | 20 | | Messages per listen call | The most new messages one listen call reports on; the newest are kept. |
| `prompt.outburst_max_tokens` | 20 | 500 | | Outburst length | The most tokens an outburst may write, on top of the reasoning allowance. |
| `engagement.smoothing` | 0.0 | 1.0 | | Smoothing | How far one report moves an agent's engagement toward its relevance: 0 not at all, 1 all the way. |
| `engagement.sharp_ears_from` | 0.0 | 10.0 | | Sharpening ears from | An agent whose engagement reaches this level is sharpening its ears. |
| `engagement.doze_below` | 0.0 | 10.0 | | Low engagement below | Engagement below this counts as low, toward dozing off. |
| `engagement.doze_after` | 1 | 20 | | Dozing after | How many low reports in a row an incurious agent needs before it dozes off. |
| `engagement.doze_curiosity_messages` | 0 | 20 | | Curiosity keeps awake | Extra low reports a fully curious agent needs before it dozes off, fewer for less curious ones. |
| `engagement.wake_words` | 1 | 10 | | Waking words | How many words a message must share with a dozing agent's role, positions, motivation or assumptions to wake it. |
| `engagement.wake_word_min_length` | 1 | 20 | | Waking word length | The shortest word that counts toward waking an agent. |
| `engagement.wake_curious_from` | 0 | 10 | | Curious from | An agent this curious or more wakes on one shared word fewer. |
| `engagement.wake_engagement` | 0.0 | 10.0 | | Engagement on waking | The engagement an agent wakes up with. |
| `engagement.awake_min` | 0 | 20 | | Awake at least | An agent dozes off only while at least this many others stay awake. |
| `agent.max_tokens` | 20 | 4000 | E | Max length | The longest message a new agent may write, in tokens; a longer one is a skipped turn. |
| `agent.temperature` | 0.0 | 2.0 | E | Temperature | How freely a new agent's model picks its words: low is steady, high is surprising. |
| `agent.reasoning_effort` | | | E | Reasoning effort | How hard a new agent's model thinks before it writes; model default sends nothing. |
| `agent.token_cap` | 1000 | 10000000 | E | Token cap | The most tokens a new agent may spend, listening and speaking together. |
| `salon.token_cap` | 10000 | 10000000 | E | Salon token cap | The most tokens a new salon may spend; every salon has one. |
| `salon.max_agents` | 2 | 20 | E | Most agents | The largest cast a new salon takes; each agent adds a listen call to every message. |
| `mode.floor_rule` | | | | Floor rule | How the floor is given: by score, by the queue of hands, or by the Chair. |
| `mode.mention_raises_hand` | | | | Mention raises a hand | Whether naming an agent with @ raises its hand instead of weighing on the pick. |
| `mode.wait_weight` | 0.0 | 10.0 | E | Waiting | How much each beat of waiting adds to an agent's claim on the floor. |
| `mode.intensity_weight` | 0.0 | 10.0 | E | Intensity | How much an agent's intensity adds to its claim on the floor. |
| `mode.hand_bonus` | 0.0 | 20.0 | E | Raised hand | What a raised hand adds to an agent's claim on the floor. |
| `mode.mention_bonus` | 0.0 | 50.0 | E | Mention | What being named with @ in the last beat adds, shared among everyone a message names. |
| `mode.just_spoke_penalty` | 0.0 | 50.0 | E | Just spoke | What an agent loses for having spoken in the last beat; keep it above what intensity, a hand and chance can add. |
| `mode.jitter` | 0.0 | 10.0 | E | Chance | The most a random draw adds, so equal claims do not always go the same way. |
| `mode.burst_margin` | 0.0 | 10.0 | E | Burst margin | Agents scoring within this of the best speak together in a burst. |
| `mode.burst_max` | 1 | 10 | E | Most in a burst | The most agents who speak in one beat. |
| `mode.engagement_weight` | 0.0 | 10.0 | E | Engagement | How much an agent's engagement adds to its claim on the floor. |
| `mode.challenge_bonus` | 0.0 | 20.0 | E | Right of reply | What an agent gains when the last beat challenged its positions, more if it is contrary. |
| `mode.minority_bonus` | 0.0 | 20.0 | | Minority | What an agent gains when it disagreed and fewer than half the listeners did. |
| `mode.interjection_max` | 0 | 5 | E | Most interjections | How many agents may cut in on a beat; 0 means none. |
| `mode.interject_politeness_max` | 0 | 10 | E | Cuts in up to politeness | Only an agent this polite or less cuts in. |
| `mode.interject_contrarianism_min` | 0 | 10 | E | Cuts in from contrarianism | Only an agent this contrary or more cuts in. |
| `mode.outburst_max` | 0 | 10 | E | Most outbursts | How many outbursts a beat may have; 0 means none. |
| `mode.outburst_relevance_min` | 0 | 10 | E | Outburst relevance | An outburst needs a challenge reported at this relevance or more. |
| `mode.outburst_intensity_min` | 0 | 10 | E | Outburst intensity | Only an agent this intense or more bursts out. |
| `mode.outburst_cooldown` | 0 | 50 | E | Outburst cooldown | How many messages must pass before the same agent bursts out again. |

Choices: `agent.reasoning_effort` the `ReasoningEffort` values in their order (`model_default, off, low, medium, high`); `mode.floor_rule` `score, queue, chair`; every other setting `()`. A switch and a choice have no limits (`None`). Limits of an int setting are ints, of a float setting floats.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/catalog/records.py` | domain | `RunSettings`, `AgentTech`, `SalonSettings`, `Tuning`; the default constants (moved from `settings.py`) |
| `src/causeurs/catalog/specs.py` | domain | `SettingKind`, `SettingSpec`, `SettingEntry`, `CATALOG`, `spec_for`, `text_key`, `setting_label` |
| `src/causeurs/catalog/values.py` | domain | `SettingRefused`, `check_value`, `format_value`, `valid_overrides`, `tuning_from` |
| `src/causeurs/texts/settings.py`, `texts/toasts.py` | domain | Labels and explanations; the new toasts |
| `src/causeurs/store/settings.py`, `store/migrations.py`, `store/agents.py`, `store/salon.py` | infrastructure | The overrides table; step 3; built-ins; `max_agents` |
| `src/causeurs/services/tuning.py` | application | `current_tuning()`: the effective settings, for every service |
| `src/causeurs/services/settings.py`, `services/agents.py`, `services/salons.py` | application | Saving settings; copying defaults; the cast limit; options at start and on save |
| `src/causeurs/engine/salon_engine.py` | application | `EngineOptions.from_tuning`, `SalonEngine.use_options` |
| `src/causeurs/wiring.py`, `cli/demo.py`, `cli/simulate.py` | root, presentation | `Parts.settings`; the demo cast; the new `create_salon` call |

## Review Focus

1. **A stale override is ignored.** Unknown, read-only or out-of-limits overrides leave every value at its default. Test in Task 3. Guards: the editable and `check_value` filter in `valid_overrides`.
2. **A refused value stores nothing.** Test in Task 5. Guards: `check_value` before `set_override` in `SettingsService.save`.
3. **A new agent copies the defaults; changing a default changes no agent.** Tests in Task 6. Guards: the `AgentTech` from the stored settings in `AgentService.create`.
4. **A cast too large is refused before anything is stored.** Test in Task 7. Guards: the count check before `salon_store.create_salon`.
5. **A saved setting reaches the next start.** Test in Task 8. Guards: the options read from the stored settings in `SalonService.start`.
6. **A saved setting reaches a running salon.** Test in Task 8. Guards: the `self._salons.retune()` call in `SettingsService.save`.
7. **The built-in agents exist exactly once.** Test in Task 4. Guards: the two inserts in migration step 3.

---

### Task 1: A demo cast that can cut in

**Files:**
- Modify: `src/causeurs/cli/demo.py`
- Test: `tests/test_demo.py`

**Interfaces:** the second entry of `PERSONAS` becomes (exact; the `knowledge` text unchanged):

```text
{
    "role": "software architect",
    "politeness": 2, "intensity": 6, "verbosity": 4, "curiosity": 5, "contrarianism": 8,
    "positions": "A word means what the team agrees it means. The triangle of meaning "
    "is a philosopher's toy that changes nothing in practice.",
    "motivation": "To show that agreed definitions beat theories of meaning.",
    "assumptions": "A word can be pinned down by agreement, and should be.",
    "knowledge": "Domain-driven design: a ubiquitous language agreed within each bounded "
    "context.",
},
```

(Intensity 6, not 7: at 7 the architect ties the semiotician and both speak in beat 1, which breaks `test_the_demo_shows_listening`.)

- [ ] **Step 1: Write the test** `test_the_cast_has_one_blunt_contrarian`: with `d = DirectorSettings()` and each trait read as `int(persona[...])` (the dict's values are `str | int`), exactly one persona has `politeness <= d.interject_politeness_max` and `contrarianism >= d.interject_contrarianism_min`; it is the software architect; its intensity is at least `d.outburst_intensity_min` (5).
- [ ] **Step 2: Run** `uv run pytest tests/test_demo.py -v`. Expected: the new test fails (no persona qualifies).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Log** "Needs the owner: `./causeurs.sh demo --model <model> --beats 6` (Free floor) and `--mode babylon`: look for `cuts in` and `is provoked by` lines, the outbursts' length and tokens, and whether an agent stays silent when offered an outburst."
- [ ] **Step 6: Commit** `git commit -m "Give the demo a blunt, contrary architect"`.

---

### Task 2: The catalogue

Records and descriptions only; nothing reads them yet except the moved constants.

**Files:**
- Create: `src/causeurs/catalog/__init__.py` (docstring only), `catalog/records.py`, `catalog/specs.py`, `src/causeurs/texts/settings.py`
- Modify: `src/causeurs/settings.py` (the seven constants leave; its docstring becomes `"""Settings from the environment."""`), `store/agents.py`, `store/salon.py`, `engine/salon_engine.py`, `llm/client.py` (import the constants from `causeurs.catalog.records`)
- Test: `tests/test_catalog.py` (new), `tests/test_layers.py` (`"catalog": "domain"` in `LAYERS`)

**Interfaces:**
- `catalog/records.py`: the constants `CALL_CEILING = 3`, `BEAT_REST_SECONDS = 2.0`, `MODEL_TIMEOUT_SECONDS = 90.0`, `AGENT_MAX_TOKENS = 300`, `AGENT_TEMPERATURE = 0.8`, `AGENT_TOKEN_CAP = 100_000`, `SALON_TOKEN_CAP = 500_000`, `SALON_MAX_AGENTS = 6`; frozen dataclasses, fields in this order:
  - `RunSettings(call_ceiling: int = CALL_CEILING, beat_rest_seconds: float = BEAT_REST_SECONDS, model_timeout_seconds: float = MODEL_TIMEOUT_SECONDS)`
  - `AgentTech(max_tokens: int = AGENT_MAX_TOKENS, temperature: float = AGENT_TEMPERATURE, reasoning_effort: ReasoningEffort = ReasoningEffort.MODEL_DEFAULT, token_cap: int = AGENT_TOKEN_CAP)` — the defaults for new agents, and what a new agent gets.
  - `SalonSettings(token_cap: int = SALON_TOKEN_CAP, max_agents: int = SALON_MAX_AGENTS)` — the defaults for new salons, and what a new salon gets.
  - `Tuning(run: RunSettings, prompt: PromptSettings, engagement: EngagementSettings, presets: Mapping[Mode, ModePreset], agent: AgentTech, salon: SalonSettings)` — every field with a default factory, so `Tuning()` holds the code's defaults (`presets` a `dict(PRESETS)`).
- `catalog/specs.py`:
  - `SettingKind(StrEnum)`: `INT = "int"`, `FLOAT = "float"`, `CHOICE = "choice"`, `SWITCH = "switch"`.
  - `SettingValue = int | float | str | bool`.
  - `SettingSpec(key: str, kind: SettingKind, default: SettingValue, minimum: int | float | None, maximum: int | float | None, choices: tuple[str, ...], editable: bool)` (frozen). A choice's default is its `str` value (`"model_default"`, `"chair"`).
  - `CATALOG: tuple[SettingSpec, ...]` — 126 specs, in this order: `run` (the `RunSettings` fields in order), `prompt` (the `PromptSettings` fields), `engagement` (the `EngagementSettings` fields), `agent` (the `AgentTech` fields), `salon` (the `SalonSettings` fields); then for each mode in `Mode`'s order, `floor_rule`, `mention_raises_hand`, then the `DirectorSettings` fields in order. Built from the records' fields and the table's limits and editable marks, not written out one by one. Defaults from `Tuning()`'s records and from `PRESETS[mode]`.
  - `spec_for(key: str) -> SettingSpec | None`.
  - `text_key(key: str) -> str` — `"mode.babylon.burst_max"` → `"mode.burst_max"`; any other key unchanged.
  - `setting_label(key: str) -> str` — the label of `text_key(key)`; for a mode key, prefixed with the mode's name from `MODE_NAMES`: `"Babylon: Most in a burst"`.
  - `SettingEntry(spec: SettingSpec, label: str, explanation: str, value: SettingValue, overridden: bool)` (frozen) — one line of phase 3's settings screen (filled in Task 5).
- `texts/settings.py`: `SettingText(label: str, explanation: str)` (frozen); `SETTING_TEXTS: Mapping[str, SettingText]`, keyed by text key, every label and explanation from the table, exact.

- [ ] **Step 1: Write `tests/test_catalog.py`:**
  - `test_the_records_hold_the_codes_defaults`: `RunSettings() == RunSettings(3, 2.0, 90.0)`; `AgentTech() == AgentTech(300, 0.8, ReasoningEffort.MODEL_DEFAULT, 100_000)`; `SalonSettings() == SalonSettings(500_000, 6)`; `Tuning().presets == PRESETS`; `Tuning().prompt == PromptSettings()`; `Tuning().engagement == EngagementSettings()`.
  - `test_the_catalogue_follows_the_records`: `[spec.key for spec in CATALOG]` equals the list built in the test from `fields(...)` of each record in the order above, then per mode; `len(CATALOG) == 126`.
  - `test_every_setting_has_its_texts`: `{text_key(s.key) for s in CATALOG} == set(SETTING_TEXTS)`; `SETTING_TEXTS["mode.mention_bonus"] == SettingText("Mention", "What being named with @ in the last beat adds, shared among everyone a message names.")`.
  - `test_kinds_and_defaults`: `spec_for("mode.babylon.burst_max")` kind `INT`, default 4; `"mode.free_floor.mention_bonus"` `FLOAT`, 6.0; `"agent.reasoning_effort"` `CHOICE`, `"model_default"`, choices `("model_default", "off", "low", "medium", "high")`; `"mode.chair_led.floor_rule"` `CHOICE`, `"chair"`, choices `("score", "queue", "chair")`; `"mode.chair_led.mention_raises_hand"` `SWITCH`, `True`; `spec_for("nonsense") is None`.
  - `test_limits`: `"salon.token_cap"` (10_000, 10_000_000); `"salon.max_agents"` (2, 20); `"agent.temperature"` (0.0, 2.0); `"mode.montaigne.burst_max"` (1, 10); a switch and a choice: (`None`, `None`).
  - `test_every_default_lies_within_its_limits` (every spec with limits).
  - `test_what_is_editable`: `{text_key(s.key) for s in CATALOG if s.editable}` equals the table's *E* rows, listed in the test; `spec_for("mode.babylon.minority_bonus").editable is False`.
  - `test_labels`: `setting_label("mode.free_floor.mention_bonus") == "Free floor: Mention"`; `setting_label("run.call_ceiling") == "Calls at once"`.
- [ ] **Step 2: Run** them. Expected: FAIL (no `causeurs.catalog`).
- [ ] **Step 3: Write the code;** move the constants and change their imports. `tests/test_settings.py` needs no change.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Describe every setting: limits, defaults and explanations"`.

---

### Task 3: Checking a value, and the effective settings

**Files:**
- Create: `src/causeurs/catalog/values.py`
- Modify: `src/causeurs/texts/toasts.py`
- Test: `tests/test_catalog.py`

**Interfaces:**
- `causeurs.texts.toasts` (exact; `CAST_TOO_LARGE` and the last two are used in Tasks 6 and 7):

```python
SETTING_UNKNOWN = "There is no setting called {key}."
SETTING_READ_ONLY = "{label} is read-only."
SETTING_NOT_WHOLE = "{label} must be a whole number."
SETTING_NOT_NUMBER = "{label} must be a number."
SETTING_OUT_OF_RANGE = "{label} must be from {minimum} to {maximum}."
SETTING_NOT_A_CHOICE = "{label} must be one of: {choices}."
SETTING_SAVED = "{label} is now {value}."
SETTING_RESET = "{label} is back to its default, {value}."
CAST_TOO_LARGE = "A salon takes at most {max_agents} agents; this cast has {count}."
MODEL_MISSING = "Pick a model first."
BUILT_IN_MODEL_SET = "{name} now uses {model}."
```

- `causeurs.catalog.values`:
  - `SettingRefused(Exception)` — its message is the text the user sees.
  - `format_value(value: SettingValue) -> str` — a bool `"on"` or `"off"`; a float `f"{value:g}"`; an int with thousands separators (`"500,000"`); a str as it is.
  - `check_value(key: str, text: str) -> SettingValue` — raises `SettingRefused` with, in this order: `SETTING_UNKNOWN` (no spec); `SETTING_READ_ONLY` (not editable); for an int, `SETTING_NOT_WHOLE` unless `int(text.strip())` parses; for a float, `SETTING_NOT_NUMBER` unless `float(text.strip())` parses and is finite; `SETTING_OUT_OF_RANGE` outside the limits (inclusive; limits through `format_value`); for a choice, `SETTING_NOT_A_CHOICE` unless `text.strip()` is one of the choices (joined with `", "`). `{label}` is `setting_label(key)`. Returns an `int`, a `float` or a `str`.
  - `valid_overrides(overrides: Mapping[str, SettingValue]) -> dict[str, SettingValue]` — the overrides that `check_value(key, str(value))` accepts, as it returns them; the others are left out.
  - `tuning_from(overrides: Mapping[str, SettingValue]) -> Tuning` — `Tuning()` with every valid override applied (`dataclasses.replace` on its record; a mode key replaces that preset's `director`; `agent.reasoning_effort` as `ReasoningEffort(value)`).

- [ ] **Step 1: Add to `tests/test_catalog.py`:**
  - `test_a_whole_number_is_checked`: `check_value("mode.free_floor.burst_max", " 4 ") == 4`; `"4.5"` refused with `"Free floor: Most in a burst must be a whole number."`; `"11"` with `"Free floor: Most in a burst must be from 1 to 10."`; `check_value("salon.token_cap", "20000000")` with `"Salon token cap must be from 10,000 to 10,000,000."`.
  - `test_a_number_is_checked`: `check_value("mode.babylon.mention_bonus", "2.5") == 2.5`; `"lots"` and `"nan"` refused with `"Babylon: Mention must be a number."`; `"51"` with `"Babylon: Mention must be from 0 to 50."`.
  - `test_a_choice_is_checked`: `check_value("agent.reasoning_effort", "low") == "low"`; `"max"` refused with `"Reasoning effort must be one of: model_default, off, low, medium, high."`.
  - `test_read_only_and_unknown_settings_are_refused`: `"engagement.smoothing"` with `"Smoothing is read-only."`; `"mode.babylon.minority_bonus"` with `"Babylon: Minority is read-only."`; `"nonsense"` with `"There is no setting called nonsense."`.
  - `test_format_value`: `6.0` → `"6"`, `0.3` → `"0.3"`, `500_000` → `"500,000"`, `True` → `"on"`, `"low"` → `"low"`.
  - `test_no_overrides_give_the_codes_defaults`: `tuning_from({}) == Tuning()`.
  - `test_an_override_changes_only_its_value`: `tuning_from({"mode.babylon.burst_max": 5})`: Babylon's director `== replace(BABYLON.director, burst_max=5)`; every other preset `== PRESETS[mode]`; `run`, `prompt`, `engagement`, `agent`, `salon` equal `Tuning()`'s.
  - `test_overrides_reach_every_group`: `run.call_ceiling` 5, `prompt.listen_max_tokens` 600, `agent.reasoning_effort` `"low"` (→ `ReasoningEffort.LOW`), `agent.temperature` 1.2, `salon.max_agents` 4: each lands in its record.
  - `test_stale_overrides_are_ignored` (**RF 1**): `{"mode.babylon.gone": 1, "engagement.smoothing": 0.9, "salon.max_agents": 50, "run.call_ceiling": "x"}` gives `Tuning()`; `valid_overrides` of it is `{}`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 1:** make `valid_overrides` return the overrides unchecked, see the test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Check setting values and apply the overrides"`.

---

### Task 4: Migration step 3, the overrides table and the built-in agents

**Files:**
- Create: `src/causeurs/store/settings.py`
- Modify: `src/causeurs/store/migrations.py`, `store/schema.py`, `store/salon.py`, `store/agents.py`, `src/causeurs/facts/records.py`
- Test: `tests/test_migrations.py`, `tests/test_store.py`, `tests/test_demo.py`, `tests/test_backup.py` (named changes)

**Interfaces:**
- `store/settings.py`: table `Setting(key = CharField(unique=True), value = TextField(), updated_at = UtcDateTimeField())`, its value JSON text. Functions: `overrides() -> dict[str, SettingValue]` (every row, values decoded); `set_override(key: str, value: SettingValue, now: datetime) -> None` (insert, or update the row of that key); `delete_override(key: str) -> bool` (whether a row was deleted). `ALL_TABLES` gains `Setting`, last.
- `Salon` + `max_agents = IntegerField(default=SALON_MAX_AGENTS)`, last. `SalonFacts` + `max_agents: int`, right after `token_cap` (no default; only `salon_facts` builds it).
- `store/agents.py`: `built_in(kind: AgentKind) -> AgentFacts` — the one agent of that kind; `ValueError` for `AgentKind.MEMBER`. `set_model(agent_id: int, model: str) -> AgentFacts`.
- Step 3 (`_step_3`, `STEPS` gains it, `SCHEMA_VERSION` 3), in order:
  1. `STEP_3_SQL`: the `setting` table and its unique index, frozen as text from what Peewee creates for `Setting` (as step 2 froze `report`); the empty-database test proves the match.
  2. `migrator.add_column("salon", "max_agents", IntegerField(default=STEP_3_MAX_AGENTS))`, with `STEP_3_MAX_AGENTS = 6` (frozen: never the catalogue's constant).
  3. Two inserts, as frozen SQL with parameters for name, kind and `created_at`, run with `db.execute_sql(sql, params)` (with the same `# type: ignore[no-untyped-call]` reason `_execute` carries); list every column, since columns added by `add_column` have no SQL default: every `agent` column, values `role` `''`, `company` `''`, the five traits 5, `knowledge` `''`, `positions` `''`, `model` `''`, `temperature` 0.8, `max_tokens` 300, `reasoning_effort` `'model_default'`, `token_cap` 100000, `motivation` `''`, `assumptions` `''`; name `The Rapporteur` with kind `rapporteur`, then `The auto Chair` with kind `chair`; `created_at` the migration's time, `datetime.now(UTC)` written as `UtcDateTimeField` writes it.

- [ ] **Step 1: Write the tests:**
  - `test_migrations.py`: `test_step_3_adds_settings_max_agents_and_the_built_in_agents` (**RF 7**): a database at version 2 (as `_a_version_1_database` makes version 1, with `STEPS[:2]` and `SCHEMA_VERSION` 2) holding one salon and one member, inserted with every column (`goal`, `stretch_goal`, `motivation` and `assumptions` included: they are `NOT NULL` with no SQL default); after `migrate`: version 3; the salon's `max_agents` 6; `setting` empty; `SELECT name, kind, model, temperature, max_tokens, reasoning_effort, token_cap FROM agent WHERE kind != 'member' ORDER BY id` gives `[("The Rapporteur", "rapporteur", "", 0.8, 300, "model_default", 100000), ("The auto Chair", "chair", "", 0.8, 300, "model_default", 100000)]`; the member is still there. `test_running_the_migrations_again_changes_nothing` also asserts the agent count stays 2. Changed (named): `test_a_newer_database_is_refused` stores version 4 and expects `"The database is at schema version 4, newer than this app (3). "…`; `test_step_2_keeps_every_row` runs its `migrate` inside `pytest.MonkeyPatch.context()` with `STEPS[:2]` and `SCHEMA_VERSION` 2, so it tests step 2 alone (its assertions unchanged).
  - `test_backup.py` (named change): `test_the_copy_holds_what_was_written_and_passes_the_integrity_check` reads `SELECT name FROM agent WHERE kind = 'member'`.
  - `test_store.py`: `test_overrides_round_trip` (`set_override` an int, a float and a str; `overrides()` gives them back with their types; setting a key again replaces it; `delete_override` gives `True`, then `False`); `test_the_built_in_agents` (`built_in(AgentKind.RAPPORTEUR).name == "The Rapporteur"`, `built_in(AgentKind.CHAIR).name == "The auto Chair"`, `built_in(AgentKind.MEMBER)` raises `ValueError`; `set_model` stores the model). Changed (named): `test_new_records_get_the_planned_defaults` also asserts `fresh.max_agents == 6`.
  - `test_demo.py` (named changes): in `test_run_demo_prints_the_salon` and `test_the_demo_shows_listening`, `names` reads only members (`.where(Agent.kind == AgentKind.MEMBER.value)`), since the built-in agents now exist in every database.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 7:** remove the two inserts, see the step 3 test fail, restore. If any test not named here fails because of the two new agent rows, stop and log it.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Add migration step 3: settings, a salon's cast limit, the built-in agents"`.

---

### Task 5: The settings service

**Files:**
- Create: `src/causeurs/services/tuning.py`, `src/causeurs/services/settings.py`
- Modify: `src/causeurs/wiring.py`
- Test: `tests/test_settings_service.py` (new), `tests/test_wiring.py`

**Interfaces:**
- `causeurs.services.tuning.current_tuning() -> Tuning` — `tuning_from(settings_store.overrides())`. Every service reads the effective settings through it, from this module: `services/settings.py` imports `SalonService` and `services/salons.py` needs `current_tuning`, so `current_tuning` cannot live in either without an import cycle.
- `causeurs.services.settings`:
  - `SettingsService(clock: Clock, salons: SalonService)`:
    - `tuning(self) -> Tuning` — `current_tuning()`.
    - `entries(self) -> list[SettingEntry]` — one per spec, in `CATALOG`'s order: `label` from `setting_label`, `explanation` from `SETTING_TEXTS`, `value` the valid override or else the spec's default, `overridden` whether a valid override exists.
    - `save(self, key: str, text: str) -> OrderResult` — `check_value`; refused: `OrderResult(False, <its text>)`, nothing stored; else `set_override(key, value, clock.now())`, log INFO `Setting saved: {key} = {value}` (the value through `format_value`), `OrderResult(True, SETTING_SAVED)` with `label` and `value` (through `format_value`).
    - `reset(self, key: str) -> OrderResult` — `SETTING_UNKNOWN` or `SETTING_READ_ONLY` as `check_value` words them (`False`); else `delete_override(key)`, log INFO `Setting reset: {key}`, `OrderResult(True, SETTING_RESET)` with the default through `format_value`.
- `Parts` + `settings: SettingsService`, last. `build` and `build_in_memory` make it with their clock and `salons`.

- [ ] **Step 1: Write `tests/test_settings_service.py`** (parts from `build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))`; no `db` fixture):
  - `test_save_stores_an_override`: `save("mode.free_floor.mention_bonus", "8") == OrderResult(True, "Free floor: Mention is now 8.")`; `tuning().presets[Mode.FREE_FLOOR].director.mention_bonus == 8.0`; `overrides() == {"mode.free_floor.mention_bonus": 8.0}`.
  - `test_a_refused_value_stores_nothing` (**RF 2**): `save("mode.free_floor.mention_bonus", "51") == OrderResult(False, "Free floor: Mention must be from 0 to 50.")`; `overrides() == {}`.
  - `test_read_only_is_refused`: `save` and `reset` of `"engagement.smoothing"` both give `OrderResult(False, "Smoothing is read-only.")`.
  - `test_reset_goes_back_to_the_default`: after a save, `reset("mode.free_floor.mention_bonus") == OrderResult(True, "Free floor: Mention is back to its default, 6.")`; `overrides() == {}`.
  - `test_entries`: as many as `CATALOG`, in its order; after `save("mode.babylon.burst_max", "5")`, its entry has value 5, `overridden` true, label `"Babylon: Most in a burst"`, explanation `"The most agents who speak in one beat."`; `"engagement.smoothing"`'s entry: not editable, value 0.3, not overridden.
- [ ] **Step 2: Add to `tests/test_wiring.py`:** `test_the_parts_hold_the_settings` (`build_in_memory(...)`: `parts.settings.tuning() == Tuning()`).
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Write the code.** **RF 2:** store before checking (call `set_override` with the raw text first), see the test fail, restore.
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 6: Commit** `git commit -m "Add the settings service: save, reset and list every setting"`.

---

### Task 6: New agents copy the defaults; the built-in agents' models

**Files:**
- Modify: `src/causeurs/store/agents.py`, `src/causeurs/services/agents.py`
- Test: `tests/test_agent_service.py` (new), `tests/test_store.py`, `tests/test_backup.py` (named changes)

**Interfaces:**
- `store.agents.create_agent(name: str, model: str, profile: AgentProfile, tech: AgentTech, now: datetime) -> AgentFacts` — stores the four values from `tech` (replaces the `token_cap` parameter).
- `AgentService.create(self, name: str, model: str, profile: AgentProfile | None = None, token_cap: int | None = None) -> AgentFacts` — signature unchanged; `tech` is `current_tuning().agent`, with `token_cap` replaced when given.
- `AgentService.built_ins(self) -> list[AgentFacts]` — the Rapporteur, then the auto Chair.
- `AgentService.set_built_in_model(self, kind: AgentKind, model: str) -> OrderResult` — `model.strip()` empty: `OrderResult(False, MODEL_MISSING)`, nothing stored; else stores the stripped model, `OrderResult(True, BUILT_IN_MODEL_SET)` with the agent's name and the model. A member kind raises `ValueError` (from `built_in`).

- [ ] **Step 1: Write `tests/test_agent_service.py`** (parts from `build_in_memory`, as in Task 5):
  - `test_a_new_agent_copies_the_defaults` (**RF 3**): save `agent.max_tokens` `"500"`, `agent.temperature` `"1.2"`, `agent.reasoning_effort` `"low"`, `agent.token_cap` `"50000"`; a new agent has 500, 1.2, `ReasoningEffort.LOW`, 50_000.
  - `test_changing_a_default_changes_no_agent` (**RF 3**): create an agent, then save `agent.temperature` `"0.2"`: `get_agent(id).temperature == 0.8`.
  - `test_a_given_cap_wins`: `create(..., token_cap=2000).token_cap == 2000`, the other three the defaults.
  - `test_the_built_in_agents`: names `["The Rapporteur", "The auto Chair"]`, kinds `RAPPORTEUR`, `CHAIR`, models `""`.
  - `test_set_a_built_in_model`: `set_built_in_model(AgentKind.RAPPORTEUR, " gpt-oss-120b ") == OrderResult(True, "The Rapporteur now uses gpt-oss-120b.")`, stored stripped; `"  "` gives `OrderResult(False, "Pick a model first.")`, model unchanged; `set_built_in_model(AgentKind.MEMBER, "m")` raises `ValueError`.
- [ ] **Step 2: Changed (named) in `tests/test_store.py` and `tests/test_backup.py`:** every `create_agent(..., T0)` call passes `AgentTech()` before `T0`.
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Write the code.** **RF 3:** pass `AgentTech()` in place of the stored defaults in `AgentService.create`, see the first test fail, restore.
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 6: Commit** `git commit -m "Copy the stored defaults into new agents; set the built-in agents' models"`.

---

### Task 7: Salons take their defaults and their cast limit

**Files:**
- Modify: `src/causeurs/store/salon.py`, `src/causeurs/services/salons.py`, `src/causeurs/cli/demo.py`, `src/causeurs/cli/simulate.py`
- Test: `tests/test_services.py`, `tests/test_store.py` (named changes)

**Interfaces:**
- `store.salon.create_salon(topic: str, mode: Mode, state: SalonState, settings: SalonSettings, now: datetime) -> SalonFacts` — stores `token_cap` and `max_agents` from `settings` (replaces `token_cap: int | None`).
- `services.salons.SalonRefused(Exception)` — its message is the text the user sees.
- `SalonService.create_salon(self, topic: str, mode: Mode, agent_ids: Sequence[int], goal: str = "", settings: SalonSettings | None = None) -> SalonFacts` — `None` means `current_tuning().salon`. Raises `SalonRefused(CAST_TOO_LARGE)` (`max_agents`, `count`) when `len(agent_ids) > settings.max_agents`, before anything is stored.
- `cli/demo.py`: `create_salon(args.topic, Mode(args.mode), [agent.id for agent in members], settings=SalonSettings(token_cap=args.cap, max_agents=len(members)))`. `cli/simulate.py`: `settings=SalonSettings(token_cap=UNLIMITED, max_agents=len(agents))`.

- [ ] **Step 1: Write the tests** in `tests/test_services.py` (each saves through `SettingsService(FakeClock(), salons)`):
  - `test_a_new_salon_takes_the_stored_defaults`: save `salon.token_cap` `"200000"` and `salon.max_agents` `"3"`; a new salon has `token_cap` 200_000 and `max_agents` 3, as stored (`get_salon`).
  - `test_a_cast_too_large_is_refused` (**RF 4**): save `salon.max_agents` `"2"`; three agents: `SalonRefused` with `"A salon takes at most 2 agents; this cast has 3."`; `Salon.select().count() == 0`.
  - `test_given_salon_settings_win`: `settings=SalonSettings(30_000, 3)`: the salon has 30_000 and 3.
  Changed (named) in `tests/test_store.py`: `create_salon(..., None, T0)` passes `SalonSettings()`; `create_salon(..., 1000, T0)` passes `SalonSettings(token_cap=1000)`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 4:** move the count check after `salon_store.create_salon`, see the test fail on the count, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0, the demo and simulate tests and the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Give new salons the stored defaults and refuse a cast too large"`.

---

### Task 8: The engine runs on the stored settings

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`, `src/causeurs/services/salons.py`, `src/causeurs/services/settings.py`
- Test: `tests/test_settings_service.py`, `tests/test_engine.py`

**Interfaces:**
- `EngineOptions.from_tuning(cls, tuning: Tuning) -> EngineOptions` (classmethod) — `ceiling` from `run.call_ceiling`, `rest_seconds` from `run.beat_rest_seconds`, and `presets`, `prompt`, `engagement`.
- `SalonEngine.use_options(self, options: EngineOptions) -> None` — the engine uses `options` from now on (the next beat; listen calls already waiting use them when they are built), keeping its own ceiling: `self.options` becomes `options` with `ceiling` the engine's current one. Synchronous.
- `SalonService`: `options` given to the constructor are fixed (tests, `simulate`); `None` (the app, the demo) means the stored settings, read again with `EngineOptions.from_tuning(current_tuning())` at every `start` and every `send` without an engine.
- `SalonService.retune(self) -> None` — when an engine runs and the options are not fixed, `engine.use_options(EngineOptions.from_tuning(current_tuning()))`; otherwise nothing.
- `SettingsService.save` and `.reset` call `self._salons.retune()` after storing (not when refused).

- [ ] **Step 1: Write the tests:**
  - `tests/test_engine.py`: `test_new_options_keep_the_ceiling` (an engine built with `EngineOptions(ceiling=3)`; `use_options(EngineOptions(ceiling=1, rest_seconds=5.0))`: `options.ceiling == 3`, `options.rest_seconds == 5.0`).
  - `tests/test_settings_service.py` (two agents created through `parts.agents`, a salon through `parts.salons`, `start(..., max_beats=2)` then `wait()`):
    - `test_a_saved_setting_reaches_the_next_start` (**RF 5**): save `prompt.listen_max_tokens` `"600"` before the start: every listen request's `max_tokens` is 2600 (600 + the allowance 2000), and there is at least one.
    - `test_a_saved_setting_reaches_a_running_salon` (**RF 6**): a `FakeModelClient` subclass that, at its first speaking call, saves `prompt.listen_max_tokens` `"600"` through `parts.settings` (as `PausingClient` in `test_services.py` pauses): every listen request's `max_tokens` is 2600, and there is at least one.
    - `test_fixed_options_stay_fixed`: parts built with `options=EngineOptions()`; the same save before the start: listen requests' `max_tokens` 2400.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 5:** have `start` use `EngineOptions()` instead of the stored settings, see the first test fail, restore. **RF 6:** remove the `retune()` call in `save`, see the second fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test and `test_simulations.py` unchanged.
- [ ] **Step 5: Commit** `git commit -m "Run the engine on the stored settings, and retune it on save"`.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: A demo cast that can cut in

- Done: the second persona is now the blunt contrarian (politeness 2, intensity 6, verbosity 4, curiosity 5, contrarianism 8) with the plan's positions, motivation and assumptions; knowledge unchanged. New test `test_the_cast_has_one_blunt_contrarian`, RED first (0 qualifying personas).
- Commit: `Give the demo a blunt, contrary architect`.
- Check: `./causeurs.sh check` exit=0 (413 passed).
- Needs the owner: `./causeurs.sh demo --model <model> --beats 6` (Free floor) and `--mode babylon`: look for `cuts in` and `is provoked by` lines, the outbursts' length and tokens, and whether an agent stays silent when offered an outburst.

### Task 2: The catalogue

- Done: new domain package `catalog` (`records.py`, `specs.py`), `texts/settings.py` (46 labels and explanations); the seven constants moved from `settings.py` to `catalog/records.py` and their imports updated; `catalog` added to `LAYERS`; `tests/test_catalog.py` with the eight planned tests.
- Commit: `Describe every setting: limits, defaults and explanations`.
- Check: `./causeurs.sh check` exit=0 (421 passed).
- Deviation: none.

### Task 3: Checking a value, and the effective settings

- Done: `catalog/values.py` (`SettingRefused`, `format_value`, `check_value`, `valid_overrides`, `tuning_from`); the new toast constants; nine new tests in `tests/test_catalog.py`.
- RF 1: fails with the editable and `check_value` filter in `valid_overrides` removed (`test_stale_overrides_are_ignored`: `TypeError: DirectorSettings.__init__() got an unexpected keyword argument 'gone'`), restored.
- Commit: `Check setting values and apply the overrides`.
- Check: `./causeurs.sh check` exit=0 (430 passed).
- Deviation: none.

### Task 4: Migration step 3, the overrides table and the built-in agents

- Done: `store/settings.py` (`Setting`, `overrides`, `set_override`, `delete_override`) added last to `ALL_TABLES`; `Salon.max_agents` and `SalonFacts.max_agents`; `built_in` and `set_model` in `store/agents.py`; `_step_3` (setting table, `max_agents` column at 6, the Rapporteur and the auto Chair) with `SCHEMA_VERSION` 3; the named test changes in migrations, store, demo and backup.
- RF 7: fails with the two inserts removed (`test_step_3_adds_settings_max_agents_and_the_built_in_agents`: the agent query has two fewer rows), restored.
- Commit: `Add migration step 3: settings, a salon's cast limit, the built-in agents`.
- Check: `./causeurs.sh check` exit=0 (433 passed; the golden test unchanged).
- Deviation: none.

### Task 5: The settings service

- Done: `services/tuning.py` (`current_tuning`); `services/settings.py` (`SettingsService` with `tuning`, `entries`, `save`, `reset`); `Parts.settings` built by `build` and `build_in_memory`; new `tests/test_settings_service.py` and `test_the_parts_hold_the_settings`.
- RF 2: fails with `set_override` called on the raw text before `check_value` (`test_a_refused_value_stores_nothing`: `{'mode.free_floor.mention_bonus': '51'}` left stored), restored.
- Commit: `Add the settings service: save, reset and list every setting`.
- Check: `./causeurs.sh check` exit=0 (439 passed).
- Deviation: none.

### Task 6: New agents copy the defaults; the built-in agents' models

- Done: `store.agents.create_agent` takes `AgentTech`; `AgentService.create` uses `current_tuning().agent`; `built_ins` and `set_built_in_model`; new `tests/test_agent_service.py`; the named `create_agent` call changes in `test_store.py` and `test_backup.py`.
- RF 3: fails with `AgentTech()` in place of the stored defaults (`test_a_new_agent_copies_the_defaults`: `300 != 500`), restored.
- Commit: `Copy the stored defaults into new agents; set the built-in agents' models`.
- Check: `./causeurs.sh check` exit=0 (444 passed; the golden test unchanged).
- Deviation: none.

### Task 7: Salons take their defaults and their cast limit

- Done: `store.salon.create_salon` takes `SalonSettings` and stores `token_cap` and `max_agents`; `SalonRefused`; `SalonService.create_salon` reads `current_tuning().salon` when no settings are given and refuses a cast over the limit before storing; the demo and simulate calls pass their own settings; the named `test_store.py` call changes and the three new `test_services.py` tests.
- RF 4: fails with the count check moved after `salon_store.create_salon` (`test_a_cast_too_large_is_refused`: `assert 1 == 0`), restored.
- Commit: `Give new salons the stored defaults and refuse a cast too large`.
- Check: `./causeurs.sh check` exit=0 (447 passed; the golden test unchanged).
- Deviation: none.

### Task 8: The engine runs on the stored settings

- Done: `EngineOptions.from_tuning`; `SalonEngine.use_options` (keeps the engine's ceiling); `SalonService` keeps `options` fixed when given and otherwise reads `EngineOptions.from_tuning(current_tuning())` at every `start` and `send`, with `retune()`; `SettingsService.save` and `.reset` retune after storing; `test_new_options_keep_the_ceiling` and the three settings-service tests.
- RF 5: fails with `start` given `EngineOptions()` instead of the stored settings (`test_a_saved_setting_reaches_the_next_start`: `{2400} != {2600}`), restored.
- RF 6: fails with the `retune()` call removed from `save` (`test_a_saved_setting_reaches_a_running_salon`: `{2400} != {2600}`), restored.
- Commit: `Run the engine on the stored settings, and retune it on save`.
- Check: `./causeurs.sh check` exit=0 (451 passed; the golden test and `test_simulations.py` unchanged).
- Deviation: in `test_a_saved_setting_reaches_a_running_salon`, `SavingClient` saves at its first speaking call via a flag plus `is_listen_request`, because the rules director has both agents speak in the first beat, so `len(self.requests) == 1` never holds (the plan's "as `PausingClient`" could not trigger).
- Needs a browser check: none for this task (no screen changed).


### Review fixes

#### Fix 1: The step 3 test keeps the old rows

- Done: `test_step_3_adds_settings_max_agents_and_the_built_in_agents` now also asserts `SELECT COUNT(*) FROM salon == [(1,)]` and `SELECT COUNT(*) FROM invitation == [(1,)]` after `migrate`.
- RF 7b: the reviewer's mutation (remove `db.pragma("foreign_keys", 0)` in `migrate`) does not fail on this machine: SQLite 3.54.1 makes `add_column` use `ALTER COLUMN ... SET NOT NULL`, so step 3 never rebuilds `salon`. Forcing the legacy rebuild path as well (`migrator.sqlite_version = (3, 40, 0)`) makes the test fail on the invitation count (`[(0,)]`); restored. Deviation: logged for the reviewer.
- Commit: `Check that migration step 3 keeps the old rows`.
- Check: `./causeurs.sh check` exit=0 (451 passed).

#### Fix 2: Drop a branch for settings that cannot be saved

- Done: `_apply` in `catalog/values.py` always replaces the preset's `director`; the branch for `floor_rule` and `mention_raises_hand` is gone (both read-only, so `valid_overrides` never lets them through).
- No test change; the check stays green.
- Commit: `Drop a branch for settings that cannot be saved`.
- Check: `./causeurs.sh check` exit=0 (451 passed).
