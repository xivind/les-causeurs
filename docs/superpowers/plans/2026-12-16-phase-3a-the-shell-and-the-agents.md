# Phase 3a: The Shell and the Agents — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-3a-agents` from `main` (`git switch -c phase-3a-agents`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. You build Tasks 1 to 6 only: everything under *The screens* is the reviewer's.

**Goal:** The first screens: a password page in front of the app, and the agents, made, edited, reset, duplicated and deleted in the browser, each change kept in the agent's evolution log. Below them, what this plan has the builder build: the session's gate, the model list, the design scan, the agent's blueprint and colour, the evolution log, and the agents' service. On top, built by the reviewer once the services are reviewed: the landing page, the layout, toasts, the favicon, the agents list, the agent builder and the evolution log screen.

**Architecture:** The gate (`services/gate.py`) checks the password and signs a session token with the secret from the environment, using only the standard library. The model client gains `models()`, the endpoint's `/v1/models`. An agent's **blueprint** (`Blueprint`, every field the user defines) is checked and compared in a new domain module, `catalog/blueprint.py`. The evolution log is a new table, `agentchange`, in `store/evolution.py`, which writes an agent and its log record in one transaction. Migration step 5 adds each agent's colour (`hue`) and gives every existing member its first record. The agents' service (`services/agents.py`) is the screens' contract. The design scan (`python -m causeurs.cli.tokens scan`) reports colour, size, time and easing values outside the tokens.

**Tech Stack:** Python 3.11, FastAPI, Peewee 4, the `openai` library, pytest with pytest-asyncio (auto mode). No new dependency for the builder; the reviewer adds `python-multipart` (web forms) with the screens. One migration step (5).

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Entry and the salon overview*, *Agents*, *How agents evolve*, *The agent builder*, *Names*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (principles 7 and 8; decisions 5, 6, 12, 13, 15, 16), `docs/style-guide.md`, `docs/roadmap.md` (*Phase 3*), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-15-phase-2g-the-interjection-cooldown.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. One migration step, step 5 (Task 5).
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, a seeded `random.Random`.
- Datetimes are timezone-aware UTC. The gate and the services take time from the `Clock` they are given.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. `cli/` never imports `store`. Imports inside `causeurs` are absolute. No new top-level package.
- **The golden test** (`tests/test_floor_golden.py`) does not change in any task. If it moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (messages, labels, log lines, keys, printed lines) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- **A command is tested as it is run** (`CLAUDE.md`): `python -m causeurs.cli.tokens scan` gets a subprocess test (Task 3); the existing `python -m` tests keep passing.
- Never log a password, the session secret or a token.

## Settled with the owner (2026-12-16)

- **Phase 3 is split in three.** 3a (this plan): the gate, the session, the favicon, the fonts, the layout, toasts, the design test, and the agents: list, builder, model dropdown, evolution log, reset, duplicate, delete. 3b: the salon overview with the archive bar, a new salon, closing, archiving, restoring, deleting, and a plain salon page until phase 4. 3c: global settings, the modes, the guardrails, the Rapporteur's configuration. Agents come first: the host's database holds no member yet (the demo runs in memory), so a new-salon screen would have nobody to invite.
- **Five traits stay.** A sixth, *openness* (how readily an agent changes its mind), goes to the roadmap as a later candidate: no listener has yet reported being moved.
- **An agent can be deleted only when it was never in a salon** (no invitation): its messages and token counters hang on it. Otherwise the deletion is refused and names the number of salons.
- **The model dropdown shows every model `/v1/models` returns for the key**, no filter: the gateway decides what the key may call. Architecture decision 6 is changed with this plan (it said non-chat models are left out).
- **The session:** the password and the signing secret from the environment (already in `.env.example`, `docker-compose.yml` and `causeurs.sh`); the app refuses to start without them. A cookie signed with the standard library (HMAC-SHA256), `HttpOnly`, `SameSite=Strict`, not `Secure` (plain HTTP on the user's own network), 30 days from signing in. "Log out" in the header. "Wrong password." under the field; no lockout. Everything behind the gate except the landing page, signing in, static files, the favicon and `/health`. In 3a, signing in lands on the agents page.
- **The favicon:** our own SVG, three overlapping avatar discs in three salon hues, in the profile's colours; a PNG copy for a phone's home screen. The reviewer draws two or three; the owner picks.
- **The design test** (architecture principle 8): our CSS, template styles, JavaScript and SVG; refused: colours written out, `px`/`rem`/`em`/`pt`/`ch`, `ms`/`s`, easing curves; allowed: `var(--…)`, `calc()` with plain numbers, `%`, `fr`, `vh`, `vw`, unitless numbers. No way to switch it off for one line. Breakpoints become tokens, and media queries must use their values. The favicon's colours must equal a token's value. Bootstrap's own stylesheet is not scanned: the reviewer's browser check covers it.

**Calls the reviewer made inside those** (the owner agreed to them on 2026-12-16; listed for review):

1. **Reset undoes the user's edits too.** The first record is the agent as the user created it; every field returns to it, Tech and name included.
2. **The hard reset waits for memory** (phase 5): no checkbox until there is memory to delete. Knowledge notes the agent wrote do not exist yet either, so a reset in 3a returns the fields only.
3. **A duplicate** gets a fresh generated name and the least-used colour, and its own first record.
4. **The colour** (`hue`) is one of the eight salon hues, chosen in Basics. A new agent gets the least-used one among the members (ties: the style guide's order).
5. **Later sections** (memory, documents, capabilities, the Whiteboard and avatar switches) show as greyed out on the builder screen; nothing is stored for them.
6. **The user's edits are logged**, one record per changed field, marked as the user's, with no reason asked.
7. **The model list failing** is not an error: the builder shows the agent's current model and a warning.

**Further calls in this plan** (the owner may veto in review):

8. **The evolution log lives in `store/evolution.py`**, part of the `agents` owner: the table links to the salon (`ON DELETE SET NULL`), and `store/agents.py` cannot import `store/salon.py`, which imports it (a deferred link was spiked: it drops the foreign key from the table). Decision 15 is edited to say so.
9. **A name has at most 60 characters.** The other text fields have no limit in 3a; the knowledge-size warning comes with documents (phase 6).
10. **A trait is a whole number from 0 to 10**, the range the prompt's three bands (0–3, 4–6, 7–10) already assume.
11. **The service takes the form's fields as text**, as the settings service does (`save(key, text)`), and returns every refusal per field, so the screen shows each under its field before anything is saved.
12. **Editing an agent whose salon is running** is not handled in 3a: no salon can run from the web app before phase 4. Phase 4 settles it (noted in the roadmap).
13. **The session secret must be at least 32 characters**; `.env.example` already says to generate 64.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/settings.py` | infrastructure | The password and the session secret from the environment |
| `src/causeurs/services/gate.py` (new) | application | `Gate`: the password check, the session token |
| `src/causeurs/wiring.py` | composition root | `Parts.gate`; `AgentService` gets the client and a random source |
| `src/causeurs/llm/client.py` | infrastructure | `ModelClient.models()` |
| `src/causeurs/static/css/tokens.json`, `tokens.css`, `docs/style-guide.md` | — | The breakpoint tokens |
| `src/causeurs/cli/design.py` (new), `cli/tokens.py` | presentation | The design scan, and its command |
| `src/causeurs/facts/enums.py`, `facts/records.py` | domain | `Hue`, `ChangeKind`, `ChangeAuthor`; `Blueprint`, `FieldChange`, `ChangeFacts`, `AgentSummary`; `AgentFacts.hue` |
| `src/causeurs/catalog/blueprint.py` (new) | domain | The blueprint's fields, their checks, the changes between two blueprints, the least-used hue |
| `src/causeurs/texts/agents.py` (new), `texts/toasts.py` | domain | The fields' labels; the agents' messages |
| `src/causeurs/store/agents.py`, `store/evolution.py` (new), `store/salon.py`, `store/schema.py`, `store/migrations.py` | infrastructure | `Agent.hue`; the `agentchange` table and its functions; invitation counts; step 5 |
| `src/causeurs/services/agents.py` | application | The agents' service: the screens' contract |

## Review Focus

1. **A forged, tampered or expired session token is refused.** Tests in Task 1. Guards: the signature comparison and the expiry comparison in `Gate.valid`.
2. **Only the right password is admitted.** Test in Task 1. Guards: the comparison in `Gate.admits`.
3. **Step 5 gives every member a colour and a first record, and loses no row.** Test in Task 5 (spike-proven). Guards: the hue update and the first-record insert in `_step_5`.
4. **One record per changed field, none for a field that did not change.** Tests in Tasks 4 and 6. Guards: the comparison in `blueprint_changes`.
5. **A refused field saves nothing.** Test in Task 6. Guards: the errors check in `AgentService.save` before `update_agent`.
6. **Reset and duplicate start from the first record, not from the agent as it is now.** Tests in Task 6. Guards: `first_blueprint` in `reset` and in `duplicate` (the current blueprint in its place must fail both).
7. **An agent that is in a salon is never deleted.** Test in Task 6. Guards: the invitation count check in `AgentService.delete`.
8. **The design scan finds each kind of value in each kind of file, and skips `tokens.css` and the vendored files.** Tests in Task 3. Guards: each rule and the two exclusions in `cli/design.py`.

---

### Task 1: The password, the session secret and the gate

**Files:**
- Modify: `src/causeurs/settings.py`, `src/causeurs/wiring.py`
- Create: `src/causeurs/services/gate.py`
- Test: `tests/test_settings.py`, `tests/test_gate.py` (new), `tests/test_wiring.py`, `tests/test_health.py`

**Interfaces:**
- `settings.py`: `Settings` gains `password: str` and `session_secret: str`, after `model_api_key`. `load_settings` checks, in this order, after the two existing checks: `CAUSEURS_PASSWORD` empty or unset raises `SettingsError("CAUSEURS_PASSWORD is not set")`; `CAUSEURS_SESSION_SECRET` the same with `"CAUSEURS_SESSION_SECRET is not set"`; shorter than `SESSION_SECRET_MIN_CHARS = 32` raises `SettingsError("CAUSEURS_SESSION_SECRET must be at least 32 characters")`.
- `services/gate.py`, module docstring `The gate: the password check and the session token, signed with the session secret.`:
  - `SESSION_SECONDS = 30 * 24 * 60 * 60`.
  - `class Gate`, docstring `Admits the one user by password and signs the session token.`; `__init__(self, password: str, secret: str, clock: Clock) -> None`.
  - `admits(self, password: str) -> bool`: `hmac.compare_digest` of the two passwords' UTF-8 bytes.
  - `issue(self) -> str`: `f"{expires}.{signature}"`, where `expires = int(clock.now().timestamp()) + SESSION_SECONDS` and `signature` is the hex HMAC-SHA256 of `str(expires)` (UTF-8) under the secret (UTF-8).
  - `valid(self, token: str) -> bool`: True only if the whole token matches `TOKEN_PATTERN = re.compile(r"[0-9]+\.[0-9a-f]{64}")` (`fullmatch`; ASCII only, so `١٢٣` is no number and `compare_digest` never sees a non-ASCII string), its signature matches by `hmac.compare_digest`, and `expires > clock.now().timestamp()`. Never raises, whatever the string.
- `wiring.py`: `Parts` gains `gate: Gate`, last. `build` makes `Gate(settings.password, settings.session_secret, clock)`. `build_in_memory(client, clock, rng, options=None, password: str = "password")` makes `Gate(password, IN_MEMORY_SECRET, clock)`, with the module constant `IN_MEMORY_SECRET = "in-memory-session-secret"`.
- Note: `cli/demo.py` calls `build(os.environ, in_memory=True)`, so the demo now needs `CAUSEURS_PASSWORD` and `CAUSEURS_SESSION_SECRET` too. `causeurs.sh demo` loads both; no test changes (`test_main_needs_the_model_endpoint` still fails on the base URL first).

- [ ] **Step 1: Write the tests.**
  - `tests/test_gate.py` (a `FakeClock`, `Gate("open sesame", "s" * 32, clock)`):
    - `test_only_the_password_is_admitted`: `admits("open sesame")` is True; `admits("open sesame ")`, `admits("Open sesame")` and `admits("")` are False.
    - `test_a_token_is_valid_for_thirty_days`: `token = gate.issue()`; valid now; `clock.advance(SESSION_SECONDS - 1)`: valid; `clock.advance(1)`: not valid.
    - `test_a_token_is_its_expiry_and_signature`: `issue()` at `FakeClock()`'s start (2026-12-05 00:00 UTC) is `"1799020800." + hmac.new(b"s" * 32, b"1799020800", hashlib.sha256).hexdigest()`.
    - `test_a_tampered_token_is_refused`: with `expires, signature = gate.issue().split(".")`: `f"{int(expires) + 1}.{signature}"` and `f"{expires}.{signature[:-1]}{flipped}"`, with `flipped = "1" if signature.endswith("0") else "0"`, are not valid.
    - `test_a_token_from_another_secret_is_refused`: `Gate("open sesame", "t" * 32, clock).issue()` is not valid for `gate`.
    - `test_any_string_is_answered`: `valid` returns False, without raising, for `""`, `"."`, `"abc"`, `"1.2.3"`, `"x.y"`, `"-1.ab"`, `"١٢٣.ab"` (Arabic-Indic digits), `"1.é"`.
  - `tests/test_settings.py`: `test_reads_the_password_and_the_session_secret` (the values come through); `test_the_session_secret_is_long_enough`: 31 characters raises `SettingsError` with `"CAUSEURS_SESSION_SECRET must be at least 32 characters"`, 32 pass.
  - Changed (named): `tests/test_settings.py`: `ENV` gains `"CAUSEURS_PASSWORD": "open sesame"` and `"CAUSEURS_SESSION_SECRET": "s" * 32`; the test of a missing name (the one with `match=f"{name} is not set"`) gains the two names in its parameters. `tests/test_wiring.py`, `test_build_pauses_salons_left_running`, and `tests/test_health.py`, `test_start_up_opens_and_migrates_the_database`: their env gains the same two entries. `tests/test_wiring.py` gains `test_the_parts_hold_the_gate`: `build_in_memory(...).gate.admits("password")` is True.
- [ ] **Step 2: Run** them. Expected: FAIL (`causeurs.services.gate` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 1 and 2 by breaking their code (logged).
- [ ] **Step 5: Commit** `git commit -m "Add the gate: the password and the session token"`.

---

### Task 2: The model list

**Files:**
- Modify: `src/causeurs/llm/client.py`, `src/causeurs/cli/simulate.py`, `tests/fakes.py`
- Test: `tests/test_model_client.py`

**Interfaces:**
- `ModelClient` (the Protocol) gains `async def models(self) -> list[str]: ...`.
- `OpenAIModelClient.models(self) -> list[str]`, docstring `The ids the endpoint's /v1/models returns for the key, sorted without regard to case.`: `(await self._client.models.list()).data`, each `.id`, sorted with `key=str.casefold`. No retry. Errors become `ModelCallError` with the reasons `_call` uses: `"timed out"`, `f"HTTP {status_code}"`, `f"connection failed ({reason})"` (the same `_innermost` rule). A budget error is not singled out here.
- `cli/simulate.py`: `SimulatedModelClient` gains `async def models(self) -> list[str]` returning `[]` (it is passed as a `ModelClient`; without it mypy fails).
- `tests/fakes.py`: `FakeModelClient.__init__` gains the keyword `model_list: Sequence[str] | ModelCallError = ("test-model",)`; `async def models(self) -> list[str]` returns `list(model_list)`, or raises it when it is an error.

- [ ] **Step 1: Write the tests** in `tests/test_model_client.py`:
  - `test_lists_the_models_sorted`: the endpoint answers `{"object": "list", "data": [{"id": "vmodel-b", "object": "model", "created": 0, "owned_by": "x"}, {"id": "Vmodel-a", ...}, {"id": "vmodel-c", ...}]}`; `models()` returns `["Vmodel-a", "vmodel-b", "vmodel-c"]`; the request is `GET` to `http://gateway/v1/models`.
  - `test_a_refused_model_list_is_a_model_call_error`: a 401 raises `ModelCallError` with `str(error) == "HTTP 401"`, after one request.
  - `test_an_unreachable_model_list_is_a_model_call_error`: `httpx2.ConnectError("refused")` raises `ModelCallError` whose text starts with `"connection failed ("`.
  - Changed (named): the `Gateway` helper records `(request.method, str(request.url))` tuples in a new list `requests: list[tuple[str, str]]`, and appends to `bodies` only when `request.content` is not empty (a `GET` has no body).
- [ ] **Step 2: Run** them. Expected: FAIL (no `models`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "List the endpoint's models"`.

---

### Task 3: Breakpoint tokens and the design scan

**Files:**
- Modify: `src/causeurs/static/css/tokens.json`, `src/causeurs/static/css/tokens.css` (written by the command, never by hand), `src/causeurs/cli/tokens.py`, `docs/style-guide.md`
- Create: `src/causeurs/cli/design.py`
- Test: `tests/test_tokens.py`, `tests/test_design_scan.py` (new)

**Interfaces:**
- `tokens.json` gains, after `easing`, the family `"breakpoint": {"tokens": [{"name": "breakpoint-md", "value": "768px", "usage": "Bootstrap's md: from this width up, the layout leaves the phone's single column."}, {"name": "breakpoint-lg", "value": "992px", "usage": "Bootstrap's lg: from this width up, side panels sit beside the content."}]}`. `render_css` writes the family into `:root` after `easing` (the loop's tuple gains `"breakpoint"`); then `uv run python -m causeurs.cli.tokens css`.
- `docs/style-guide.md`, *Space and shape*, a new last bullet: `- Breakpoints: \`breakpoint-md\` (768px) and \`breakpoint-lg\` (992px), Bootstrap's own. CSS cannot read a token inside a media query, so media queries write these values; the design scan checks that they do.`
- `cli/design.py`, module docstring `The design scan: colour, size, time and easing values outside the tokens (architecture principle 8).`:
  - `scan(root: Path) -> list[str]`: every offence under `root` (the package folder, `src/causeurs`), as `f"{path}:{line}: {kind} {value}"`, `path` relative to `root` in POSIX form, `line` counted from 1, `kind` one of `colour`, `size`, `time`, `easing`, `breakpoint`, `value` the text as written. Sorted by path, then line, then position in the line.
  - **Files:** `static/**/*.css` except `static/css/tokens.css`; `static/**/*.js`; `static/**/*.svg`; `web/templates/**/*.html`; nothing under `static/vendor/`. The token values come from `root / "static/css/tokens.json"`.
  - **CSS** (CSS files, the inside of a template's `<style>` blocks, and the value of each `style="…"` attribute as a list of declarations): comments are removed first, keeping their line breaks; inside each declaration's value (the text after `property:` up to `;` or `}`), quoted strings and `url(…)` are skipped. Reported:
    - `colour`: `#` with 3 to 8 hex digits; the functions `rgb`, `rgba`, `hsl`, `hsla`, `hwb`, `lab`, `lch`, `oklab`, `oklch`, `color`, `color-mix` (reported as the name with its `(`, e.g. `rgba(`); a CSS named colour (`NAMED_COLOURS`: the 148 of CSS Color Module Level 4, case ignored) standing alone: not next to a letter, a digit, `-` or `_`, so `var(--hue-teal)` is not one. `transparent` and `currentColor` are allowed.
    - `size`: a number, negative and decimal included, followed by `px`, `rem`, `em`, `pt` or `ch` (`0px` too).
    - `time`: a number followed by `ms` or `s`.
    - `easing`: `cubic-bezier(` or `steps(` anywhere; in a property whose name starts with `transition` or `animation`, the words `ease-in-out`, `ease-in`, `ease-out`, `ease`, `linear`, `step-start`, `step-end`, longest first, each standing alone as named colours do (not next to a letter, a digit, `-` or `_`): so `linear-gradient` and `var(--ease-steady)` are never one.
    - `breakpoint`: in an `@media` rule's condition, a length whose text is not the value of a `breakpoint-*` token.
    - A selector is never a declaration: `#add, a:hover {` reports nothing. Nor is an at-rule's prelude: `@media (min-width: 768px) {` holds no declaration; lengths there are checked only by the `breakpoint` rule.
  - **JavaScript:** inside each string literal (`'…'`, `"…"`, `` `…` ``): `colour` (hex and the functions), `size`, `time`, and the easing functions. Named colours are not checked in JavaScript. A bare number (`setTimeout(f, 6000)`) is not reported.
  - **SVG:** the attributes `fill`, `stroke`, `stop-color`, `color`, `flood-color`, `lighting-color` and the declarations in `style="…"`: a hex colour is reported unless its lower-case text equals a colour token's value in the light or the dark theme (`theme_colours` from `cli/tokens.py`); any colour function is reported; a named colour is reported unless it is `none`, `transparent` or `currentColor`. Sizes are not checked in SVG.
- `cli/design.py` imports `load_tokens` and `theme_colours` from `causeurs.cli.tokens` at its top; `cli/tokens.py` imports `scan` from `causeurs.cli.design` **inside** `main`'s scan branch, never at its top (the two modules would import each other).
- `cli/tokens.py`: `COMMANDS` gains `"scan"`; the module docstring gains the line `scan [root]    report colour, size, time and easing values outside the tokens; exit 1 if any`. `scan` prints each line of `scan(root)` (root: the argument, else the package folder) and returns 1 if there is any, else 0.

- [ ] **Step 1: Write the tests.**
  - `tests/test_tokens.py`: `test_the_breakpoints_are_tokens`: `tokens.css` holds `  --breakpoint-md: 768px;` and `  --breakpoint-lg: 992px;`.
  - `tests/test_design_scan.py` builds a root in `tmp_path` with a copy of the real `tokens.json` at `static/css/tokens.json`, then:
    - `test_css_values_outside_the_tokens_are_reported`: `static/css/app.css` with exactly this text (the reviewer's spike), written from a string in the test; its first line is empty, so the rule `#add, …` is line 2, and line 11 is `.t { color: var(--hue-teal) }`:

```css

#add, a:hover { color: var(--ink); background: #fff; }
/* #abc 10px */
.x{margin:0 12px;padding:var(--space-2) 0;transition: opacity var(--duration-quick) ease-in-out, transform 200ms linear}
@media (min-width: 768px) { .y { width: 37%; flex: 1 1 0; font-weight: 600; transform: rotate(-8deg) translateY(var(--space-2)); } }
@media (max-width: 700px) { .z { border: 1px solid white } }
.u { background: url("/img/#123.png"); content: "red 3s"; font-family: var(--font-sans); grid-template-areas: "a b"; }
.v { box-shadow: 0 0 0 calc(var(--ring) * 2) rgba(0,0,0,.4); animation: drift var(--duration-ambient) var(--ease-steady) infinite; background-image: linear-gradient(var(--ground), transparent) }
@keyframes drift { 0% { transform: translate(0, 0); } 100% { transform: translate(-50%, -50%); } }
.w { margin: -.5rem; line-height: 1.5; letter-spacing: -0.01em; color: currentColor; border-color: transparent }
.t { color: var(--hue-teal) }
```

      `scan(root)` is exactly `["static/css/app.css:2: colour #fff", "static/css/app.css:4: size 12px", "static/css/app.css:4: easing ease-in-out", "static/css/app.css:4: time 200ms", "static/css/app.css:4: easing linear", "static/css/app.css:6: breakpoint 700px", "static/css/app.css:6: size 1px", "static/css/app.css:6: colour white", "static/css/app.css:8: colour rgba(", "static/css/app.css:10: size -.5rem", "static/css/app.css:10: size -0.01em"]` (in each line by position: on line 6 the media condition comes first).
    - `test_tokens_css_and_vendored_files_are_skipped`: `static/css/tokens.css` and `static/vendor/x.css` and `static/vendor/x.js`, each holding `.a { color: #fff; margin: 4px }` (the `.js` as `const a = "#fff 4px";`): nothing reported.
    - `test_template_styles_are_scanned`: `web/templates/page.html` with line 1 `<div class="a" style="color: #abc; width: 37%">` and lines 2 to 4 `<style>`, `.b { margin: 4px; transition: color var(--duration-quick) var(--ease-standard) }`, `</style>`: `["web/templates/page.html:1: colour #abc", "web/templates/page.html:3: size 4px"]`.
    - `test_javascript_strings_are_scanned`: `static/js/app.js` with line 1 `el.style.width = "12px";`, line 2 `const c = '#ff0000';`, line 3 `setTimeout(close, 6000);`, line 4 `` el.style.transition = `opacity 150ms`; ``: `[".../app.js:1: size 12px", ".../app.js:2: colour #ff0000", ".../app.js:4: time 150ms"]` (written out as `static/js/app.js`).
    - `test_svg_colours_must_be_token_values`: `static/favicon.svg` with line 1 `<svg xmlns="http://www.w3.org/2000/svg">`, line 2 `<circle fill="#9A3A56" r="4"/>` (hue-rose, light, upper case), line 3 `<circle fill="#123456" stroke="white" r="4"/>`, line 4 `<circle fill="none" style="stroke: #fc9eb4" r="4"/>` (hue-rose, dark), line 5 `</svg>`: `["static/favicon.svg:3: colour #123456", "static/favicon.svg:3: colour white"]`.
    - `test_the_repository_is_clean`: `scan(Path(causeurs.__file__).parent) == []`.
    - `test_the_scan_command_runs`: `subprocess.run([sys.executable, "-m", "causeurs.cli.tokens", "scan"])` exits 0 with nothing on stdout; with the module's prepared root (the one holding the copy of `tokens.json`) as its argument and `static/css/app.css` = `.a { margin: 4px }` in it: exit 1, stdout `"static/css/app.css:1: size 4px\n"`.
- [ ] **Step 2: Run** them. Expected: FAIL (`causeurs.cli.design` cannot be imported; no breakpoint in `tokens.css`).
- [ ] **Step 3: Write the code**, then `uv run python -m causeurs.cli.tokens css`.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 8 (logged): each of the five kinds' rules, the `tokens.css` exclusion and the `vendor` exclusion removed in turn makes a test fail.
- [ ] **Step 5: Commit** `git commit -m "Add the breakpoint tokens and the design scan"`.

---

### Task 4: The blueprint

The domain part of the agent builder: what the user defines of an agent, how the form's text becomes it, and what changed between two of them. Nothing stores it yet.

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/facts/records.py`, `src/causeurs/texts/toasts.py`
- Create: `src/causeurs/catalog/blueprint.py`, `src/causeurs/texts/agents.py`
- Test: `tests/test_blueprint.py` (new)

**Interfaces:**
- `facts/enums.py`:
  - `class Hue(StrEnum)`: `ROSE = "rose"`, `EMBER = "ember"`, `OCHRE = "ochre"`, `MOSS = "moss"`, `TEAL = "teal"`, `OCEAN = "ocean"`, `IRIS = "iris"`, `PLUM = "plum"`, in this order (the style guide's).
  - `class ChangeKind(StrEnum)`: `CREATED = "created"`, `CHANGED = "changed"`, `RESET = "reset"`.
  - `class ChangeAuthor(StrEnum)`: `YOU = "you"`, `AGENT = "agent"`.
- `facts/records.py`:
  - `FieldValue = str | int | float` (a type alias).
  - `AgentFacts` gains `hue: Hue = Hue.ROSE`, last (existing constructions keep working).
  - Frozen `Blueprint`, docstring `What the user defines of an agent: every field but its id and its kind.`: `name: str`, `hue: Hue`, `profile: AgentProfile`, `model: str`, `temperature: float`, `max_tokens: int`, `reasoning_effort: ReasoningEffort`, `token_cap: int`.
  - Frozen `FieldChange`, docstring `One field of a blueprint, before and after a change.`: `field: str`, `before: FieldValue`, `after: FieldValue`.
  - Frozen `ChangeFacts`, docstring `One record of an agent's evolution log.`: `id: int`, `agent_id: int`, `kind: ChangeKind`, `field: str` (`""` unless `CHANGED`), `before: FieldValue | None`, `after: FieldValue | None` (both None unless `CHANGED`), `snapshot: Mapping[str, FieldValue]` (empty unless `CREATED` or `RESET`), `author: ChangeAuthor`, `salon_id: int | None`, `reason: str`, `created_at: datetime`.
  - Frozen `AgentSummary`, docstring `A member as the agents list shows it: the agent, and in how many salons it is.`: `agent: AgentFacts`, `salons: int`.
- `catalog/blueprint.py`, module docstring `An agent's blueprint: its fields, how the builder's text becomes them, and what changed.`:
  - `BLUEPRINT_FIELDS: tuple[str, ...] = ("name", "hue", "role", "company", "politeness", "intensity", "verbosity", "curiosity", "contrarianism", "knowledge", "positions", "motivation", "assumptions", "model", "temperature", "max_tokens", "reasoning_effort", "token_cap")`.
  - `TRAITS = ("politeness", "intensity", "verbosity", "curiosity", "contrarianism")`, `TRAIT_MIN = 0`, `TRAIT_MAX = 10`, `NAME_MAX_CHARS = 60`.
  - `blueprint_of(agent: AgentFacts) -> Blueprint`.
  - `blueprint_values(blueprint: Blueprint) -> dict[str, FieldValue]`: keys in `BLUEPRINT_FIELDS` order; `hue` and `reasoning_effort` as their text values.
  - `blueprint_from(values: Mapping[str, FieldValue]) -> Blueprint`: the reverse (`blueprint_from(blueprint_values(b)) == b`).
  - `apply_fields(current: Blueprint, fields: Mapping[str, str]) -> tuple[Blueprint, dict[str, str]]`, docstring `The blueprint with the given fields applied, and a refusal per field that is wrong; with any refusal, the blueprint is current, unchanged.` Keys not in `BLUEPRINT_FIELDS` are ignored; a field not given keeps its value. Every value is stripped of surrounding white space first. The checks, each refusal keyed by its field:
    - `name`: empty: `toasts.NAME_MISSING` = `"Give the agent a name."`; longer than `NAME_MAX_CHARS`: `toasts.NAME_TOO_LONG.format(limit=NAME_MAX_CHARS)`, `NAME_TOO_LONG = "A name has at most {limit} characters."`.
    - `hue`: not a `Hue` value: `toasts.SETTING_NOT_A_CHOICE.format(label="Colour", choices="rose, ember, ochre, moss, teal, ocean, iris, plum")`.
    - each trait: not a whole number: `toasts.SETTING_NOT_WHOLE.format(label=...)`; outside 0 to 10: `toasts.SETTING_OUT_OF_RANGE.format(label=..., minimum=0, maximum=10)`. The label is the field's from `FIELD_LABELS`.
    - `model`: empty: `toasts.MODEL_MISSING` (`"Pick a model first."`).
    - `temperature`, `max_tokens`, `reasoning_effort`, `token_cap`: `check_value(f"agent.{field}", text)` from `catalog/values.py`; its `SettingRefused` text is the refusal. (Its labels are the settings' labels: `Temperature`, `Max length`, `Reasoning effort`, `Token cap`.)
    - `role`, `company`, `knowledge`, `positions`, `motivation`, `assumptions`: any text.
  - `blueprint_changes(old: Blueprint, new: Blueprint) -> list[FieldChange]`: one per field whose value in `blueprint_values` differs, in `BLUEPRINT_FIELDS` order.
  - `least_used_hue(counts: Mapping[Hue, int]) -> Hue`: the hue with the fewest (a missing hue counts 0); ties go to the first in `Hue` order.
- `texts/agents.py`, module docstring `The agent builder's words: each field's label.`: `FIELD_LABELS: Mapping[str, str]`, in `BLUEPRINT_FIELDS` order: `name` "Name", `hue` "Colour", `role` "Role", `company` "Company", `politeness` "Politeness", `intensity` "Intensity", `verbosity` "Verbosity", `curiosity` "Curiosity", `contrarianism` "Contrarianism", `knowledge` "Knowledge", `positions` "Positions", `motivation` "Motivation", `assumptions` "Assumptions", `model` "Model", `temperature` "Temperature", `max_tokens` "Max length", `reasoning_effort` "Reasoning effort", `token_cap` "Token cap".
- `texts/toasts.py` gains `NAME_MISSING` and `NAME_TOO_LONG` (above).

- [ ] **Step 1: Write the tests** in `tests/test_blueprint.py`. `HANA = Blueprint(name="Hana Okafor", hue=Hue.EMBER, profile=AgentProfile(role="Architect", politeness=6), model="m", temperature=0.8, max_tokens=300, reasoning_effort=ReasoningEffort.LOW, token_cap=100_000)`.
  - `test_the_values_follow_the_fields`: `list(blueprint_values(HANA)) == list(BLUEPRINT_FIELDS)`; `["hue"] == "ember"`, `["reasoning_effort"] == "low"`, `["politeness"] == 6`, `["temperature"] == 0.8`; `list(FIELD_LABELS) == list(BLUEPRINT_FIELDS)`.
  - `test_values_and_blueprint_are_reversible`: `blueprint_from(blueprint_values(HANA)) == HANA`.
  - `test_the_blueprint_of_an_agent`: `blueprint_of` an `AgentFacts` with `hue=Hue.TEAL` has its name, hue, profile and Tech.
  - `test_fields_become_the_blueprint`: `apply_fields(HANA, {"name": " Hana Berg ", "hue": "teal", "politeness": "2", "positions": "\n Streets are rooms. \n", "temperature": "1.1", "max_tokens": "500", "reasoning_effort": "off", "token_cap": "50000", "unknown": "x"})` returns `(replace(HANA, name="Hana Berg", hue=Hue.TEAL, profile=replace(HANA.profile, politeness=2, positions="Streets are rooms."), temperature=1.1, max_tokens=500, reasoning_effort=ReasoningEffort.OFF, token_cap=50_000), {})`.
  - `test_fields_not_given_keep_their_values`: `apply_fields(HANA, {}) == (HANA, {})`.
  - `test_every_refusal_is_kept_per_field`: `apply_fields(HANA, {"name": " ", "hue": "blue", "politeness": "11", "intensity": "x", "model": " ", "temperature": "3", "max_tokens": "10", "reasoning_effort": "max", "token_cap": "abc", "role": "Poet"})` returns `(HANA, {"name": "Give the agent a name.", "hue": "Colour must be one of: rose, ember, ochre, moss, teal, ocean, iris, plum.", "politeness": "Politeness must be from 0 to 10.", "intensity": "Intensity must be a whole number.", "model": "Pick a model first.", "temperature": "Temperature must be from 0 to 2.", "max_tokens": "Max length must be from 20 to 4,000.", "reasoning_effort": "Reasoning effort must be one of: model_default, off, low, medium, high.", "token_cap": "Token cap must be a whole number."})` (the role is not applied: a refusal leaves the whole blueprint as it was).
  - `test_a_name_has_at_most_sixty_characters`: 60 characters pass; 61 give `{"name": "A name has at most 60 characters."}`.
  - `test_the_changes_are_the_fields_that_differ`: `blueprint_changes(HANA, replace(HANA, temperature=1.1, profile=replace(HANA.profile, politeness=2)))` is `[FieldChange("politeness", 6, 2), FieldChange("temperature", 0.8, 1.1)]`; `blueprint_changes(HANA, HANA) == []`; a hue change gives `FieldChange("hue", "ember", "teal")`.
  - `test_the_least_used_hue`: `{}` gives `Hue.ROSE`; `{Hue.ROSE: 1}` gives `Hue.EMBER`; every hue 1 but `Hue.IRIS` 0 gives `Hue.IRIS`; every hue 2 but `Hue.MOSS` and `Hue.PLUM` 1 gives `Hue.MOSS`.
- [ ] **Step 2: Run** them. Expected: FAIL (`causeurs.catalog.blueprint` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 4 for `blueprint_changes` (logged).
- [ ] **Step 5: Commit** `git commit -m "Add the agent's blueprint and its checks"`.

---

### Task 5: The colour and the evolution log in the store

**Files:**
- Modify: `src/causeurs/store/agents.py`, `src/causeurs/store/salon.py`, `src/causeurs/store/schema.py`, `src/causeurs/store/migrations.py`
- Create: `src/causeurs/store/evolution.py`
- Test: `tests/test_migrations.py`, `tests/test_evolution.py` (new)

**Interfaces:**
- `store/agents.py`:
  - `Agent` gains `hue = CharField(default=Hue.ROSE.value)`, **last** (after `assumptions`: the fresh table must match the migrated one, column order included). `agent_facts` passes `hue=Hue(agent.hue)`. `create_agent` keeps its signature unchanged (tests use it to make rows; a sixth parameter would trip PLR0913): its rows get the column's default, `rose`.
  - `members() -> list[AgentFacts]`: agents of kind `member`, ordered by name without regard to case (`fn.LOWER`), then id.
  - `member_hue_counts() -> dict[Hue, int]`: how many members have each hue (hues no member has are left out).
  - `find_member(agent_id: int) -> AgentFacts | None`: the agent if it is a member, else None (no agent, or a built-in).
  - `delete_agent(agent_id: int) -> None`.
- `store/salon.py`: `invitation_counts() -> dict[int, int]`: agent id to its number of invitations (agents with none are left out).
- `store/evolution.py`, module docstring `The evolution log: every change to an agent, written in one transaction with the change. Part of the agents' owner; its own module because it links to salons.`:
  - `class AgentChange(BaseModel)`, fields in this order: `agent = ForeignKeyField(Agent, on_delete="CASCADE")`, `kind = CharField()`, `field = CharField(default="")`, `before = TextField(null=True)`, `after = TextField(null=True)`, `snapshot = TextField(default="{}")`, `author = CharField()`, `salon = ForeignKeyField(Salon, null=True, on_delete="SET NULL")`, `reason = TextField(default="")`, `created_at = UtcDateTimeField()`. `before`, `after` and `snapshot` hold JSON (`json.dumps(..., ensure_ascii=False)`); a `before` or `after` of None is stored as SQL NULL and read back as None, as step 5 writes it.
  - `add_agent(blueprint: Blueprint, now: datetime) -> AgentFacts`: in one transaction, the agent row (kind `member`) and a `CREATED` record by `YOU`, its snapshot `blueprint_values(blueprint)`.
  - `update_agent(agent_id: int, blueprint: Blueprint, changes: Sequence[FieldChange], now: datetime) -> AgentFacts`: in one transaction, the row's fields from `blueprint` and one `CHANGED` record by `YOU` per change, in the given order.
  - `reset_agent(agent_id: int, blueprint: Blueprint, now: datetime) -> AgentFacts`: in one transaction, the row's fields from `blueprint` and one `RESET` record by `YOU`, its snapshot `blueprint_values(blueprint)`.
  - `changes(agent_id: int) -> list[ChangeFacts]`: newest first (by id, descending).
  - `first_blueprint(agent_id: int) -> Blueprint`: from the agent's `CREATED` record.
- `store/schema.py`: `ALL_TABLES` gains `AgentChange`, last.
- `store/migrations.py`: step 5, as the reviewer's spike wrote it (it passes `test_migrating_an_empty_database_matches_the_tables` and the new test below); `STEPS` gains `_step_5`, so `SCHEMA_VERSION` is 5. `peewee` imports gain `CharField`; the module imports `json`.

```python
STEP_5_HUES = ("rose", "ember", "ochre", "moss", "teal", "ocean", "iris", "plum")

STEP_5_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "agentchange" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"agent_id" INTEGER NOT NULL, "kind" VARCHAR(255) NOT NULL, '
        '"field" VARCHAR(255) NOT NULL, "before" TEXT, "after" TEXT, '
        '"snapshot" TEXT NOT NULL, "author" VARCHAR(255) NOT NULL, "salon_id" INTEGER, '
        '"reason" TEXT NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("agent_id") REFERENCES "agent" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("salon_id") REFERENCES "salon" ("id") ON DELETE SET NULL)'
    ),
    ('CREATE INDEX "agentchange_agent_id" ON "agentchange" ("agent_id")'),
    ('CREATE INDEX "agentchange_salon_id" ON "agentchange" ("salon_id")'),
)
STEP_5_MEMBER_IDS_SQL = "SELECT id FROM agent WHERE kind = 'member' ORDER BY id"
STEP_5_HUE_SQL = "UPDATE agent SET hue = ? WHERE id = ?"
STEP_5_MEMBERS_SQL = (
    "SELECT id, name, hue, role, company, politeness, intensity, verbosity, curiosity, "
    "contrarianism, knowledge, positions, motivation, assumptions, model, temperature, "
    "max_tokens, reasoning_effort, token_cap, created_at FROM agent "
    "WHERE kind = 'member' ORDER BY id"
)
STEP_5_FIELDS = (
    "name", "hue", "role", "company", "politeness", "intensity", "verbosity", "curiosity",
    "contrarianism", "knowledge", "positions", "motivation", "assumptions", "model",
    "temperature", "max_tokens", "reasoning_effort", "token_cap",
)  # fmt: skip
STEP_5_CHANGE_SQL = (
    "INSERT INTO agentchange (agent_id, kind, field, before, after, snapshot, author, "
    "salon_id, reason, created_at) VALUES (?, 'created', '', NULL, NULL, ?, 'you', NULL, '', ?)"
)


def _step_5(db: SqliteDatabase) -> None:
    migrator = SqliteMigrator(db)
    run_operations(migrator.add_column("agent", "hue", CharField(default=STEP_5_HUES[0])))
    for statement in STEP_5_SQL:
        _execute(db, statement)
    member_ids = [cast(int, row[0]) for row in _fetchall(db, STEP_5_MEMBER_IDS_SQL)]
    for index, agent_id in enumerate(member_ids):
        hue = STEP_5_HUES[index % len(STEP_5_HUES)]
        db.execute_sql(STEP_5_HUE_SQL, (hue, agent_id))  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
    for row in _fetchall(db, STEP_5_MEMBERS_SQL):
        snapshot = dict(zip(STEP_5_FIELDS, row[1:-1], strict=True))
        db.execute_sql(  # type: ignore[no-untyped-call]  # Peewee's execute_sql has no hints
            STEP_5_CHANGE_SQL, (row[0], json.dumps(snapshot, ensure_ascii=False), row[-1])
        )
```

  The step's constants are its own, frozen: never import `BLUEPRINT_FIELDS` or `Hue` into it. Built-in agents keep `rose` and get no record (they are configured in global settings, phase 3c).

- [ ] **Step 1: Write the tests.**
  - `tests/test_migrations.py` (spike-proven; add `import json`):

```python
def _a_version_4_database() -> SqliteDatabase:
    """A database at schema version 4: Sally in a salon with tokens spent, Tom in none."""
    db = _a_version_3_database()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("causeurs.store.migrations.STEPS", STEPS[:4])
        patch.setattr("causeurs.store.migrations.SCHEMA_VERSION", 4)
        assert migrate(db) == 4
    later = "2026-12-06T00:00:00.000000+00:00"
    _run(
        db,
        "INSERT INTO agent (id, name, role, company, politeness, intensity, verbosity, "
        "curiosity, contrarianism, knowledge, positions, model, temperature, max_tokens, "
        "reasoning_effort, token_cap, kind, created_at, motivation, assumptions) VALUES "
        f"(9, 'Tom Berg', 'économiste', 'Brix', 2, 7, 4, 9, 8, 'k', 'p', 'm2', 1.1, 500, "
        f"'low', 50000, 'member', '{later}', 'mo', 'as')",
    )
    _run(
        db,
        "INSERT INTO tokenusage (salon_id, agent_id, kind, prompt_tokens, cached_tokens, "
        "completion_tokens, created_at, reasoning_tokens) "
        f"VALUES (1, 1, 'speaking', 100, 0, 20, '{later}', 0)",
    )
    return db


def test_step_5_gives_members_a_hue_and_a_first_record() -> None:
    db = _a_version_4_database()
    db.pragma("foreign_keys", 1)

    assert migrate(db) == 5

    assert _fetch(db, "SELECT id, hue FROM agent ORDER BY id") == [
        (1, "rose"), (2, "rose"), (3, "rose"), (9, "ember"),
    ]  # fmt: skip
    rows = _fetch(
        db,
        "SELECT agent_id, kind, field, before, after, snapshot, author, salon_id, reason, "
        "created_at FROM agentchange ORDER BY id",
    )
    assert [row[:5] + row[6:] for row in rows] == [
        (1, "created", "", None, None, "you", None, "", "2026-12-05T00:00:00.000000+00:00"),
        (9, "created", "", None, None, "you", None, "", "2026-12-06T00:00:00.000000+00:00"),
    ]
    assert json.loads(rows[1][5]) == {
        "name": "Tom Berg", "hue": "ember", "role": "économiste", "company": "Brix",
        "politeness": 2, "intensity": 7, "verbosity": 4, "curiosity": 9, "contrarianism": 8,
        "knowledge": "k", "positions": "p", "motivation": "mo", "assumptions": "as",
        "model": "m2", "temperature": 1.1, "max_tokens": 500, "reasoning_effort": "low",
        "token_cap": 50000,
    }  # fmt: skip
    assert list(json.loads(rows[1][5])) == list(json.loads(rows[0][5]))
    assert "économiste" in rows[1][5]
    assert _fetch(db, "SELECT COUNT(*) FROM invitation") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM tokenusage") == [(1,)]
    assert _fetch(db, "SELECT COUNT(*) FROM salon") == [(1,)]
```

  Agents 2 and 3 are the Rapporteur and the auto Chair (step 3). Also `test_step_5_matches_the_blueprint`: the keys of `json.loads(rows[0][5])` equal `list(BLUEPRINT_FIELDS)` (the frozen list and the live one agree today).
  - `tests/test_evolution.py` (the `db` fixture; `T0` from `factories`; `HANA` as in Task 4 with `hue=Hue.ROSE`):
    - `test_adding_an_agent_writes_its_first_record`: `add_agent(HANA, T0)` returns facts with `kind is AgentKind.MEMBER` and `blueprint_of(facts) == HANA`; `changes(facts.id) == [ChangeFacts(id=..., agent_id=facts.id, kind=ChangeKind.CREATED, field="", before=None, after=None, snapshot=blueprint_values(HANA), author=ChangeAuthor.YOU, salon_id=None, reason="", created_at=T0)]`; `first_blueprint(facts.id) == HANA`.
    - `test_an_update_writes_one_record_per_change`: after `update_agent(id, new, blueprint_changes(HANA, new), T0 + 1 minute)` with politeness 2 and temperature 1.1: `blueprint_of(get_agent(id)) == new`; `changes(id)` kinds `[CHANGED, CHANGED, CREATED]`, the first `field == "temperature", before == 0.8, after == 1.1`, the second `politeness`, 6 to 2 (newest first); `first_blueprint(id) == HANA`.
    - `test_a_reset_writes_the_blueprint_and_a_record`: after an update, `reset_agent(id, HANA, later)`: the agent is HANA again; the newest record is `RESET` with `snapshot == blueprint_values(HANA)`; no record was removed (four in all).
    - `test_members_are_sorted_by_name`: agents `"tom Berg"`, `"Ana Ruiz"`, `"Sally Fisher"` (with `create_agent`) and the two built-ins (from the `db` fixture's migration): `[a.name for a in members()] == ["Ana Ruiz", "Sally Fisher", "tom Berg"]`.
    - `test_hue_counts_are_the_members_own`: members made with `make_agent` (from `factories`) with `hue="rose"`, `hue="rose"`, `hue="teal"`: `member_hue_counts() == {Hue.ROSE: 2, Hue.TEAL: 1}` (the built-ins, rose too, are not counted).
    - `test_deleting_an_agent_deletes_its_log`: `add_agent`, then `delete_agent(id)`: no agent row, `changes(id) == []`.
    - `test_a_deleted_salon_leaves_the_record_without_it`: an `AgentChange` row made with `salon=` a salon from `make_salon`, then that salon deleted (`delete_instance()`): the record stays, `salon_id is None`.
    - `test_invitation_counts`: Sally in two salons, Tom in one, Ana in none: `invitation_counts() == {sally.id: 2, tom.id: 1}`.
  - Changed (named), all in `tests/test_migrations.py`: `test_a_newer_database_is_refused` writes version `6` and expects `"The database is at schema version 6, newer than this app (5). Use a newer version of the app."`; `test_step_3_adds_settings_max_agents_and_the_built_in_agents` and `test_step_4_adds_the_arcstate_table` expect `migrate(db) == 5`.
- [ ] **Step 2: Run** them. Expected: FAIL (`causeurs.store.evolution` cannot be imported; `migrate` returns 4).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 3 (logged): the hue update removed, then the record insert removed, each fails the step 5 test.
- [ ] **Step 5: Commit** `git commit -m "Store each agent's colour and its evolution log"`.

---

### Task 6: The agents' service

The contract the screens are built on. Everything the agents list, the agent builder and the evolution log screen do goes through it.

**Files:**
- Modify: `src/causeurs/services/agents.py`, `src/causeurs/wiring.py`, `src/causeurs/texts/toasts.py`
- Test: `tests/test_agent_service.py`

**Interfaces:**
- `wiring.py`: `AgentService(clock, client, rng)`. `build` gives it the model client and its own `random.Random()`; `build_in_memory` gives it `client` and `rng`, the same `rng` the Director gets: intended, as in one test the draws may interleave; the golden test calls neither `draft` nor `duplicate`.
- `services/agents.py`:
  - `class AgentNotFound(Exception)`, docstring `No member has that id.`
  - Frozen `AgentResult`, docstring `What saving an agent did: whether it was saved, the toast, the agent, and a refusal per field.`: `ok: bool`, `message: str`, `agent: AgentFacts | None = None`, `errors: Mapping[str, str] = field(default_factory=dict)`.
  - Frozen `ModelChoices`, docstring `The models the endpoint offers, or why there are none.`: `models: tuple[str, ...]`, `problem: str` (`""` when the list came).
  - `AgentService.__init__(self, clock: Clock, client: ModelClient, rng: random.Random) -> None`.
  - Every method that takes an `agent_id` raises `AgentNotFound` when it is not a member's (no agent, or a built-in), found with `find_member`.
  - `create(name, model, profile=None, token_cap=None) -> AgentFacts` keeps its signature (the demo and tests use it). It now stores through `add_agent`, with `least_used_hue(member_hue_counts())`, so every new agent has a colour and a first record.
  - `members() -> list[AgentSummary]`: `members()` from the store, each with its count from `invitation_counts()` (0 when absent).
  - `member(agent_id: int) -> AgentFacts | None`: `find_member(agent_id)` (never raises).
  - `draft() -> Blueprint`: a new agent's blueprint before the user changes it: `generate_name(rng, avoid=<the members' names>)`, `least_used_hue(member_hue_counts())`, `AgentProfile()`, model `""`, and the four Tech values from `current_tuning().agent`.
  - `add(fields: Mapping[str, str]) -> AgentResult`: `apply_fields(self.draft(), fields)`; refused: `AgentResult(False, toasts.AGENT_NOT_SAVED, None, errors)` and nothing stored; else `add_agent` and `AgentResult(True, toasts.AGENT_CREATED.format(name=...), facts)`. Log `"Agent created: %s"`.
  - `save(agent_id: int, fields: Mapping[str, str]) -> AgentResult`: `apply_fields(blueprint_of(current), fields)`; refused: as in `add`, nothing stored; no change: `AgentResult(True, toasts.AGENT_UNCHANGED.format(name=current.name), current)`, nothing stored; else `update_agent` with `blueprint_changes`, `AgentResult(True, toasts.AGENT_SAVED.format(name=<the new name>), facts)`. Log `"Agent saved: %s (%d changes)"` with the new name.
  - `reset(agent_id: int) -> OrderResult`: `first = first_blueprint(agent_id)`; when the agent's blueprint already equals it: `OrderResult(False, toasts.AGENT_ALREADY_FIRST.format(name=current.name))`; else `reset_agent(agent_id, first, now)` and `OrderResult(True, toasts.AGENT_RESET.format(name=first.name))`. Log `"Agent reset: %s"`.
  - `duplicate(agent_id: int) -> AgentResult`: `replace(first_blueprint(agent_id), name=generate_name(rng, avoid=<the members' names>), hue=least_used_hue(member_hue_counts()))`, stored with `add_agent`; `AgentResult(True, toasts.AGENT_DUPLICATED.format(new=..., original=<the original's current name>), facts)`. Log `"Agent duplicated: %s from %s"`.
  - `delete(agent_id: int) -> OrderResult`: with `count = invitation_counts().get(agent_id, 0)`: 1: `OrderResult(False, toasts.AGENT_IN_ONE_SALON.format(name=...))`; more: `OrderResult(False, toasts.AGENT_IN_SALONS.format(name=..., count=count))`; 0: `delete_agent` and `OrderResult(True, toasts.AGENT_DELETED.format(name=...))`. Log `"Agent deleted: %s"`.
  - `evolution_log(agent_id: int) -> list[ChangeFacts]`: `changes(agent_id)`, newest first.
  - `async available_models(self) -> ModelChoices`: `ModelChoices(tuple(await client.models()), "")`; on `ModelCallError`: `ModelChoices((), toasts.MODELS_UNAVAILABLE.format(reason=str(error)))` and the log warning `"Model list failed: %s"`.
- `texts/toasts.py` gains:

```python
AGENT_CREATED = "{name} is created."
AGENT_SAVED = "{name} is saved."
AGENT_UNCHANGED = "Nothing to save: {name} is as it was."
AGENT_NOT_SAVED = "Not saved: check the marked fields."
AGENT_RESET = "{name} is back to the first record."
AGENT_ALREADY_FIRST = "{name} is already as first defined."
AGENT_DUPLICATED = "{new} is made from {original}'s first record."
AGENT_DELETED = "{name} is deleted."
AGENT_IN_ONE_SALON = "{name} is in a salon. Delete that salon first."
AGENT_IN_SALONS = "{name} is in {count} salons. Delete those salons first."
MODELS_UNAVAILABLE = "The model list could not be fetched ({reason})."
```

- [ ] **Step 1: Write the tests** in `tests/test_agent_service.py`. A helper `rig(model_list=...)` returns the parts and the `FakeClock` (`build_in_memory(FakeModelClient(model_list=...), clock, random.Random(0))`). `HANA_FIELDS = {"name": "Hana Okafor", "hue": "rose", "role": "Architect", "company": "", "politeness": "6", "intensity": "7", "verbosity": "4", "curiosity": "9", "contrarianism": "5", "knowledge": "", "positions": "Streets are rooms.", "motivation": "", "assumptions": "", "model": "m", "temperature": "0.8", "max_tokens": "300", "reasoning_effort": "model_default", "token_cap": "100000"}`.
  - `test_a_new_agent_gets_the_least_used_hue_and_a_first_record`: `create("Sally Fisher", "m")`, `create("Tom Berg", "m")`: hues `ROSE`, `EMBER`; `evolution_log(sally.id)` is one `CREATED` record with `snapshot == blueprint_values(blueprint_of(sally))`, `author is ChangeAuthor.YOU`, `created_at == clock.now()`.
  - `test_members_are_listed_with_their_salons`: `create` `"tom Berg"`, `"Ana Ruiz"`, `"Sally Fisher"`; `parts.salons.create_salon("The triangle", Mode.FREE_FLOOR, [sally.id])`: names `["Ana Ruiz", "Sally Fisher", "tom Berg"]`, salons `[0, 1, 0]`; no built-in in the list.
  - `test_member_is_none_for_a_built_in_or_an_unknown_id`: `member(<the Rapporteur's id>)` and `member(999)` are None; a member's id gives its facts.
  - `test_the_draft`: after `create("Sally Fisher", "m")` and `parts.settings.save("agent.temperature", "1.2")`: `draft()` has a name that is not `"Sally Fisher"`, `hue is Hue.EMBER`, `profile == AgentProfile()`, `model == ""`, `temperature == 1.2`, `max_tokens == 300`.
  - `test_add_creates_an_agent_from_the_fields`: `add(HANA_FIELDS)` is `AgentResult(True, "Hana Okafor is created.", <facts>, {})`; the stored agent's blueprint is what the fields say; its log is one `CREATED` record.
  - `test_add_refuses_and_stores_nothing`: `add({**HANA_FIELDS, "name": "", "model": ""})` is `AgentResult(False, "Not saved: check the marked fields.", None, {"name": "Give the agent a name.", "model": "Pick a model first."})`; `members() == []`.
  - `test_save_logs_each_changed_field`: after `add(HANA_FIELDS)` and `clock.advance(60)`: `save(id, {"politeness": "2", "temperature": "1.1", "role": "Architect"})` is `AgentResult(True, "Hana Okafor is saved.", <facts>)`; the log's kinds `[CHANGED, CHANGED, CREATED]`, the first `("temperature", 0.8, 1.1)`, the second `("politeness", 6, 2)`, both at the clock's time.
  - `test_saving_a_new_name_names_it`: `save(id, {"name": "Hana Berg"})` says `"Hana Berg is saved."`.
  - `test_save_without_a_change_stores_nothing`: `save(id, {"politeness": "6"})` is `AgentResult(True, "Nothing to save: Hana Okafor is as it was.", <facts>)`; the log is still one record.
  - `test_a_refused_save_stores_nothing`: `save(id, {"politeness": "11", "role": "Poet"})` is `AgentResult(False, "Not saved: check the marked fields.", None, {"politeness": "Politeness must be from 0 to 10."})`; the role is still `"Architect"`; the log is still one record.
  - `test_reset_returns_to_the_first_record`: after `save(id, {"politeness": "2", "name": "Hana Berg"})`: `reset(id) == OrderResult(True, "Hana Okafor is back to the first record.")`; the agent's blueprint equals the first record's; the log has four records, the newest `RESET`.
  - `test_reset_of_an_unchanged_agent`: `reset(id) == OrderResult(False, "Hana Okafor is already as first defined.")`; the log is still one record.
  - `test_duplicate_copies_the_first_record`: after `save(id, {"politeness": "2"})`: `duplicate(id)` is `AgentResult(True, f"{copy.name} is made from Hana Okafor's first record.", copy)` with `copy.name != "Hana Okafor"`, `copy.hue is Hue.EMBER`, `copy.profile.politeness == 6`, `copy.profile.positions == "Streets are rooms."`; the copy's log is one `CREATED` record; the original's is unchanged.
  - `test_an_agent_in_no_salon_is_deleted`: `delete(id) == OrderResult(True, "Hana Okafor is deleted.")`; `member(id) is None`.
  - `test_an_agent_in_a_salon_is_not_deleted`: in one salon: `OrderResult(False, "Hana Okafor is in a salon. Delete that salon first.")`; in two: `OrderResult(False, "Hana Okafor is in 2 salons. Delete those salons first.")`; `member(id)` is still there.
  - `test_unknown_and_built_in_agents_are_not_found`: `save`, `reset`, `duplicate`, `delete` and `evolution_log` raise `AgentNotFound` for `999` and for the Rapporteur's id.
  - `test_the_model_list`: `rig(model_list=("a", "b"))`: `await available_models() == ModelChoices(("a", "b"), "")`; `rig(model_list=ModelCallError("HTTP 401"))`: `ModelChoices((), "The model list could not be fetched (HTTP 401).")` and `"Model list failed: HTTP 401"` in the log (`caplog`).
  - `test_the_log_lines`: with `caplog` at INFO: `add`, `save` of two fields, `reset`, `duplicate`, `delete` of the copy log `"Agent created: Hana Okafor"`, `"Agent saved: Hana Okafor (2 changes)"`, `"Agent reset: Hana Okafor"`, `"Agent duplicated: <copy> from Hana Okafor"`, `"Agent deleted: <copy>"`.
  - Existing tests in the module (`the_parts()`) keep passing unchanged.
- [ ] **Step 2: Run** them. Expected: FAIL (`AgentResult` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. Prove RF 4 (`save` with every field passed through `blueprint_changes`: replace it with all fields), 5, 6 (both) and 7 by breaking their code (logged).
- [ ] **Step 5: Commit** `git commit -m "Add the agents' service: list, add, save, reset, duplicate, delete"`.
- [ ] **Step 6: Report** on the note board: "Phase 3a: built", with the head commit and the last check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

Not the builder's. Listed so the phase is whole, and so the services above are known to suffice.

- `python-multipart` added (`uv add python-multipart`): FastAPI's form parsing needs it.
- The three fonts (Inter, Fraunces, JetBrains Mono, SIL OFL) vendored as `woff2` under `static/vendor/fonts/`, with the vendor README's table and checksums; `tokens.json`'s `fonts` filled in.
- `web/app.py`: templates, static files, the gate on every route but `GET /`, `POST /session`, `/static/…`, `/favicon.svg`, `/health`. `POST /session` signs in (303 to `/agents`, or the landing page again with "Wrong password." under the field); `DELETE /session` logs out. Without a valid session: a page request goes to `/` (303), an htmx request gets `401` with `HX-Redirect: /`. Cookie `causeurs_session`: `HttpOnly`, `SameSite=Strict`, `Path=/`, `Max-Age` 30 days. `create_app` takes the parts for tests.
- The layout: header (the name, Agents, Settings greyed until 3c, Log out), one layout from phone to desktop, both themes.
- Toasts (decision 4): the `HX-Trigger` header from a service's result; success and warning close after `duration-toast` with a countdown bar, errors stay; on a phone at the top, on desktop bottom right.
- The landing page: the wallpaper of drifting Lucide line icons in `doodle`, the caption "In a salon full of agents, talk is never cheap...", the password field.
- The favicon: two or three drawings for the owner to pick; `favicon.svg` and `apple-touch-icon.png`.
- The agents list (`GET /agents`): each member's disc in its hue, name, role and company, model, salons; "New agent".
- The agent builder (`GET /agents/new`, `GET /agents/{id}`, `POST /agents`, `PUT /agents/{id}`): five sections; sliders for the traits; the colour; the model dropdown from `available_models()`, with the current model and a warning when the list fails; each refusal under its field; later sections greyed. Duplicate (`POST /agents/{id}/copies`), delete with a confirm (`DELETE /agents/{id}`).
- The evolution log (`GET /agents/{id}/log`): newest first, filters All / By the agent / By you, the first record marked, reset with a confirm (`POST /agents/{id}/reset`).
- Web tests: the gate (each open route, a closed route without and with a session, sign-in, a wrong password, logout, the htmx 401), toasts in `HX-Trigger`, each page's status and key texts. The design scan clean. Browser checks by the reviewer, then the owner, on phone and desktop widths and in both themes.
- Docs: decision 6 (the dropdown shows every model the key is given), decision 15 (`store/evolution.py` in the agents' owner), the roadmap (*Now*, 3a/3b/3c, openness under *To settle*, editing an agent in a running salon for phase 4).
- The container on the host: `./causeurs.sh up`, migration step 5 on the real database, sign in, make an agent.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: the password, the session secret and the gate

- Built `Settings.password`/`session_secret` (with `SESSION_SECRET_MIN_CHARS = 32`), `services/gate.py`, `Parts.gate`, `build`/`build_in_memory` with `IN_MEMORY_SECRET`.
- Tests: `tests/test_gate.py` (6 new); `tests/test_settings.py` +2 and its env/parametrize changed as named; `tests/test_wiring.py` env changed and `test_the_parts_hold_the_gate` added; `tests/test_health.py` env changed. No other test changed.
- Commit: `Add the gate: the password and the session token`.
- `./causeurs.sh check; echo "exit=$?"` → exit=0, 607 passed (577 before the phase; the rest are the 6 gate tests, 2 settings, 1 wiring).
- RF 1: fails with the signature comparison replaced by `if False:` (tampered and foreign-secret tests) and with the expiry comparison `>` → `>=` (thirty-days test).
- RF 2: fails with `admits` returning `True`.
- Deviations: none. Open questions: none.

### Task 2: the model list

- Built `ModelClient.models()`; `OpenAIModelClient.models()` with the three `ModelCallError` reasons and no retry, sorted by `str.casefold`; `SimulatedModelClient.models()` returning `[]`; `FakeModelClient`'s `model_list` keyword and `models()`.
- Tests: new `test_lists_the_models_sorted`, `test_a_refused_model_list_is_a_model_call_error`, `test_an_unreachable_model_list_is_a_model_call_error`; the named `Gateway` change (`requests` tuples, `bodies` only when the body is not empty). No other test changed.
- Commit: `List the endpoint's models`.
- Check: `./causeurs.sh check` exit=0 (610 passed); the golden test unchanged.
- RF: none in this task.
- Deviations: none. Open questions: none.

### Task 3: the breakpoint tokens and the design scan

- Built the `breakpoint` family in `tokens.json` (`breakpoint-md` 768px, `breakpoint-lg` 992px), regenerated `tokens.css`, `render_css` writes it after `easing`; the style guide's new last *Space and shape* bullet; `cli/design.py` (`scan`, `_files`, the CSS/JS/SVG/template rules, the 148 named colours) and `tokens.py`'s `scan` command, with `design` imported inside `main`.
- Tests: `test_the_breakpoints_are_tokens`; new `tests/test_design_scan.py` (the spike CSS's exact 11 offences; tokens.css and vendor skipped; a template's style block and style attribute; JS strings; SVG colours against token values; the repository clean; the command's exit 0 and 1).
- Commit: `Add the breakpoint tokens and the design scan`.
- Check: `./causeurs.sh check` exit=0 (618 passed); the golden test unchanged.
- RF 8: each mutation fails a test — colour rules off: 3; size off: 4; time off: 2; easing off: 1; breakpoint off: 1; tokens.css exclusion off: 3; vendor exclusion off: 3.
- `# noqa` lines, each with its reason: `E501` on the plan's module docstring and on the spike CSS, `PLC0415` on the late import the plan requires.
- Deviations: none. Open questions: none.

### Task 4: the blueprint

- Built `Hue`, `ChangeKind`, `ChangeAuthor`; `FieldValue`, `AgentFacts.hue`, `Blueprint`, `FieldChange`, `ChangeFacts`, `AgentSummary`; `catalog/blueprint.py` (`BLUEPRINT_FIELDS`, `TRAITS`, `blueprint_of`, `blueprint_values`, `blueprint_from`, `apply_fields`, `blueprint_changes`, `least_used_hue`); `texts/agents.py`; `NAME_MISSING`/`NAME_TOO_LONG` in `toasts.py`.
- Tests: new `tests/test_blueprint.py` (the 9 the plan lists). No other test changed.
- Commit: `Add the agent's blueprint and its checks`.
- Check: `./causeurs.sh check` exit=0 (627 passed); the golden test unchanged.
- RF 4: fails with `blueprint_changes`'s comparison replaced by `if True:` (`test_the_changes_are_the_fields_that_differ`).
- `# noqa` lines, each with its reason: `E501` on `apply_fields`'s exact docstring and on the exact refusal text in the test.
- Deviations: none. Open questions: none.

### Task 5: the colour and the evolution log in the store

- Built `Agent.hue` last, `agent_facts`, `members`, `member_hue_counts`, `find_member`, `delete_agent`; `invitation_counts`; `store/evolution.py` (`AgentChange`, `add_agent`, `update_agent`, `reset_agent`, `changes`, `first_blueprint`); `AgentChange` last in `ALL_TABLES`; step 5 verbatim, `SCHEMA_VERSION` 5.
- Tests: new `tests/test_evolution.py` (the 8 the plan lists); `tests/test_migrations.py` +2 (`_a_version_4_database`, the step 5 test, the blueprint-keys test) and the 3 named changes (newer db at 6, the two `migrate == 5`).
- Commit: `Store each agent's colour and its evolution log`.
- Check: `./causeurs.sh check` exit=0 (637 passed); the golden test unchanged.
- RF 3: hue update removed → `test_step_5_gives_members_a_hue_and_a_first_record` fails; record insert removed → it and `test_step_5_matches_the_blueprint` fail.
- `# noqa`/`# type: ignore` lines, each with its reason: `E501` on the plan's exact module docstring; the plan's two `type: ignore[no-untyped-call]`; the two Peewee FK id accessors.
- Deviations: `_record` is private and takes `change`/`snapshot` instead of 7 parameters (PLR0913); no interface changed. Open questions: none.

### Task 6: the agents' service

- Built `AgentService(clock, client, rng)` with `AgentNotFound`, `AgentResult`, `ModelChoices`, `create`, `members`, `member`, `draft`, `add`, `save`, `reset`, `duplicate`, `delete`, `evolution_log`, `available_models`; wiring passes the client and the rng; the 11 exact toasts.
- Tests: `tests/test_agent_service.py` gains the plan's 18 bullets as 19 tests (the model-list bullet split into its success and failure cases); the existing 5 unchanged and passing.
- Commit: `Add the agents' service: list, add, save, reset, duplicate, delete`.
- Check: `./causeurs.sh check` exit=0 (656 passed); the golden test unchanged.
- RF 4: `save` logs every field → 5 tests fail; RF 5: the errors check removed → `test_a_refused_save_stores_nothing` fails; RF 6: reset on the current blueprint → 2 fail, duplicate on the current → 1 fails; RF 7: count forced to 0 → `test_an_agent_in_a_salon_is_not_deleted` fails.
- `# noqa` lines: none new. Deviations: none. Open questions: none.

### Follow-up after the branch review

- `Gate.valid` raised `ValueError` on a correctly signed expiry of more than 4300 digits, against its "never raises": the conversion is now inside `try/except ValueError`, and `tests/test_gate.py` gains `test_a_correctly_signed_absurd_expiry_is_refused` (removing the guard fails it).
- Corrected the Task 6 log line: the plan lists 18 test bullets; the module has 19 new tests (the model-list bullet split in two).
- Not changed, for the reviewer: `create_agent` rows have no first record (tests only), and `reset`'s toast uses `facts.name` where the plan says `first.name` (identical text).
- Commit: `Keep the gate from raising on an absurd expiry`.
- Check: exit=0 (657 passed).

### Review fixes

#### FIX 1: no two agents share a name

- Built `store.agents.agent_names()` (built-ins included), `toasts.NAME_TAKEN`, and `AgentService._refuse_a_taken_name` called from `add` and `save` (own id allowed; a refused name stores nothing).
- Tests: `test_a_taken_name_is_refused`, `test_a_save_may_keep_its_own_name`.
- Commit: `Refuse an agent name another agent already has`.
- Check: exit=0 (659 passed).
- Mutation: the name check skipped → both tests fail.
- Deviations: none. Open questions: none.

#### FIX 2: the model list waits ten seconds

- Built `MODEL_LIST_TIMEOUT_SECONDS = 10.0` and passed it to `models.list(...)`; the `Gateway` helper records each request's `extensions["timeout"]` in `timeouts`.
- Tests: `test_the_model_list_waits_ten_seconds` (failed first: default 5/600), `test_a_slow_model_list_times_out` (passed first: it pins the existing `APITimeoutError` handling).
- Commit: `Wait ten seconds for the model list`.
- Check: exit=0 (661 passed).
- Mutation: the `timeout=` argument removed → the waits test fails.
- Deviations: none. Open questions: none.

#### FIX 3: the design scan skips JavaScript comments

- `_js_strings` skips `//` to the end of the line and `/* … */`, each outside a string; `//` inside a string stays string text.
- Test: `test_javascript_comments_are_skipped` (failed first: the apostrophe opened a false string and `3px` in the comment was reported).
- Commit: `Skip JavaScript comments in the design scan`.
- Check: exit=0 (662 passed).
- Mutation: both comment skips disabled → the test fails.
- Deviations: none. Open questions: none.

#### FIX 4: the design scan checks inline SVG in templates

- `_html_offences` now also checks `SVG_COLOUR_ATTRIBUTES` outside style attributes as an SVG file does; `SVG_ALLOWED` removed as dead code.
- Test: `test_template_svg_colours_are_scanned` (failed first: the template's `#123456` was not reported).
- Commit: `Scan templates for SVG colours`.
- Check: exit=0 (663 passed).
- Mutation: the template SVG attribute check skipped → the test fails. Removing `SVG_ALLOWED` changes nothing, as it filtered nothing.
- Deviations: none. Open questions: none.

#### FIX 5: the tests that did not pin the code

- `test_lists_the_models_sorted` now uses `vmodel-b`, `Vmodel-c`, `vmodel-a`; `test_members_are_sorted_by_name` now uses `tom Berg`, `ana Ruiz`, `Sally Fisher`; `test_any_string_is_answered` gains `gate.issue() + ".1"`; new `test_only_ascii_digits_are_an_expiry`.
- Commit: `Pin the sorting and the token's ASCII digits in tests`.
- Check: exit=0 (664 passed).
- Mutations, each fails its test: `key=str.casefold` → `key=str`; `fn.LOWER(Agent.name)` → `Agent.name`; `fullmatch` → `match`; `[0-9]+` → `\d+`.
- Deviations: none. Open questions: none.
