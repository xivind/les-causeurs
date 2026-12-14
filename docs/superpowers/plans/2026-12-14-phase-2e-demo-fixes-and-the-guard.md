# Phase 2e: The Phase 2d Demo's Four Fixes and the Guard — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-2e-guard` from `main` (`git switch -c phase-2e-guard`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** The four things the phase 2d demo showed are fixed: an agent who cuts in sees what it cuts into, a reply a little over its length is still shown, listeners are told who wrote each message and whether it names them, and the salon cap is never passed. Every message an agent writes passes a guard model before anyone sees it, failing closed.

**Architecture:** Interjections move after the beat's speakers in `run_beat`. The length check gains a slack (`PromptSettings.length_slack`). The listen ending names each message's author and whether it names the listener, and a missing report is noted. The cap becomes a reservation: before a call starts, the engine adds its worst case (estimated prompt plus maximum length) to what is spent and to the calls in flight. The guard is a short classification call made in the same ceiling slot as the call that wrote the message. Its settings (`GuardSettings`) are a new group in the catalogue. A withheld message goes only to the author's stream, and the author's next speaking call gets a private note.

**Tech Stack:** Python 3.11, Peewee 4, `openai`, Pydantic 2, pytest with pytest-asyncio (auto mode). No new dependency. No migration step: the new stream kinds and the usage kind `guard` are new values in existing text columns, and the guard's settings are overrides in the existing `setting` table.

**Spec:** `docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md` (*Guardrails*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 6, 8, 14, 15, 17), `docs/roadmap.md` (*Phase 2d*: the four things for 2e; *Phase 2e*), `CLAUDE.md`. The template: `docs/superpowers/plans/2026-12-13-phase-2d-settings-and-built-in-agents.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. No migration step.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, scripted directors.
- Engine, Director and rules code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or the `random` module's functions directly. Datetimes are timezone-aware UTC.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. Imports inside `causeurs` are absolute.
- **The golden test** (`tests/test_floor_golden.py`) changes in exactly one task: Task 3 changes its Babylon case to the figures that task gives. In every other task, both it and `tests/test_simulations.py` pass unchanged (Task 7 names its one change to `test_simulations.py`). If either fails anywhere else, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (labels, explanations, toasts, prompt texts, keys) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line. If ruff's branch limit (PLR0912) trips in `check_value` or the engine's landing code, split a helper out rather than silence it.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module (copy a small helper instead).
- When the plan changes a signature, a default or a behaviour that an existing test uses, the task names the test and its change. Any other change to an existing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it. A test that guards a loop must fail, not hang, when the loop breaks.
- **A command is tested as it is run** (`CLAUDE.md`): the existing `python -m` tests of `demo` and `simulate` keep passing; Task 9 extends the demo's.

## Settled with the owner (2026-12-14)

- **Phase 2e is split.** This plan holds the phase 2d demo's four fixes and the guard. The arc (the salon's state, phases, problems, episodes, the Rapporteur's remarks, the midpoint remark, `early_agreement_factor`, the Glasl ceiling) becomes phase 2f, so its thresholds are tuned on listen reports whose fix (Task 2) has been seen on a real model.
- **Interjections:** the agent who cuts in waits until the speaker's message has landed, then cuts in on it. If no message lands, it makes no call.
- **Length:** the prompt keeps asking for the length setting (60 for an outburst, the agent's max length for a turn); the check accepts up to `length_slack` (1.5) times that.
- **Listen reports:** the listen ending names each message's author and whether it names the listener; the listen guide says a message that names you bears on you. A missing report is not repaired; it is noted in the agent's stream and printed by the demo. The code never overrides a report.
- **The cap is hard:** a call starts only if the tokens spent, plus the reservations of the calls in flight, plus its own reservation, fit under the salon's cap; otherwise the salon pauses at the cap. A reservation is the call's estimated prompt plus its maximum length. A repair attempt is not reserved.
- **The guard:** the setting `guard.model` (empty by default, meaning the author's own model); the author's lowest reasoning effort; a maximum length of 50 on top of the reasoning allowance. It fails closed: a failed guard call withholds the message, with a toast; a budget error pauses the salon as for any call. A withhold naming a category the user switched off passes; with every category off, no guard call is made. A withheld message is in the author's stream (its text and category; no category when the guard failed), the Chair gets a warning toast, and the author's next speaking call carries a private note until its next message lands; listen calls carry no note, and a guard failure gives none. Guard tokens are a third usage kind, `guard`, on the author's counters and both caps. Five switches, editable; the guard's length read-only. The rules of the categories that are on stand in every agent's ground rules.

**Calls the reviewer made inside those** (the owner may veto in review):

1. The agents who cut in wait for **all** the beat's speakers (in Babylon, the whole burst), then cut in on every message the speakers stored that beat (`You cut in on #12, #13, …`). An agent who cuts in is marked picked, noted (`INTERJECTED`) and published only when it actually cuts in. In the golden Babylon case, listen calls rise from 328 to 464: listeners hear the interjections in a second round.
2. The slack applies to turns, interjections and outbursts alike. The stream entry and the toast show the enforced limit (90 for an outburst), not the asked one.
3. The guard runs in the ceiling slot of the call that wrote the message, straight after it, so a finished message never waits for a slot. This is stronger than "guard calls first", and `CallPriority` keeps its two levels. Decision 6 and decision 8 are reworded with this plan. The guard call runs even if the salon was paused while the message was written: the turn was in flight (decision 17).
4. A withheld message loses the whole reply (its reactions and hand too), as an overlong one does.
5. The guard sees the message's text only, not the conversation. Its temperature is 0.0.
6. A message is guarded only when it would otherwise be shown: silence and an overlong message make no guard call.
7. The toast names the rule in words (`guardrail: private persons`), not by its key.
8. A message's reservation includes its guard call's worst case (Task 7), so the guard itself never checks the cap.
9. Agent caps stay as they are: checked after each call. An agent has one call in flight at most, so it can pass its cap by one call at most.
10. `guard.model` is a new kind of setting, text. Switches become editable (`on` or `off`); the mode switch `mention_raises_hand` stays read-only.

## New settings

Added to the 2d plan's table (same columns):

| Text key | Min | Max | E | Label | Explanation |
|---|---|---|---|---|---|
| `prompt.length_slack` | 1.0 | 3.0 | | Length slack | How far past its length a message or an outburst may run before it is refused, since models count tokens loosely: 1.5 lets 60 run to 90. |
| `guard.model` | | | E | Guard model | The model that checks every message before anyone sees it; empty means each agent's own model. |
| `guard.hate` | | | E | Guardrail: hate | Withhold slurs and remarks demeaning people for who they are, sexist remarks included. |
| `guard.sexual` | | | E | Guardrail: sexual content | Withhold sexual content. |
| `guard.threats` | | | E | Guardrail: threats | Withhold threats or incitement against real people or groups. |
| `guard.private_persons` | | | E | Guardrail: private persons | Withhold personal details or claims about real private individuals. |
| `guard.dangerous` | | | E | Guardrail: dangerous instructions | Withhold instructions that could cause serious harm, such as making weapons or ways to harm oneself. |
| `guard.max_tokens` | 10 | 500 | | Guard length | The most tokens the guard's verdict may write, on top of the reasoning allowance. |

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/prompts/settings.py` | domain | `PromptSettings.length_slack`; `GuardSettings` |
| `src/causeurs/prompts/builder.py` | domain | The listen ending's facts; the interjection's message numbers; the hard limits section; the withheld note |
| `src/causeurs/prompts/guard.py` | domain | `build_guard_request`, `GuardVerdict`, `parse_verdict`, `guard_reservation` |
| `src/causeurs/prompts/tokens.py` | domain | `reservation` |
| `src/causeurs/texts/prompt.py`, `texts/guard.py`, `texts/toasts.py`, `texts/settings.py` | domain | The new texts |
| `src/causeurs/facts/enums.py` | domain | `GuardCategory`; `UsageKind.GUARD`; `StreamKind.NO_REPORT`, `StreamKind.WITHHELD` |
| `src/causeurs/catalog/records.py`, `catalog/specs.py`, `catalog/values.py` | domain | `Tuning.guard`; the text kind; editable switches |
| `src/causeurs/store/salon.py` | infrastructure | `last_seq` |
| `src/causeurs/engine/reply.py` | application | `VerdictOutcome`, `get_verdict` |
| `src/causeurs/engine/recorder.py` | application | `no_report`, `withheld` |
| `src/causeurs/engine/salon_engine.py` | application | Interjections after the speakers; the slack; missing reports; the guard; reservations; the note |
| `src/causeurs/cli/simulate.py`, `cli/demo.py` | presentation | The stand-in model answers the guard; `--guard-model`; new printed lines |
| `tests/fakes.py` | tests | The fake answers guard requests |

## Review Focus

1. **A withheld message never enters the salon.** Nothing is stored as a message or a salon event, no one listens to it, and no other agent's prompt holds its text. Test in Task 6. Guards: the verdict check before the reply is applied.
2. **A failed guard call withholds the message.** Test in Task 6. Guards: the failure branch that withholds (failing closed).
3. **The salon cap is never passed with calls in flight.** Test in Task 7. Guards: the in-flight reservations in the cap check.
4. **An agent who cuts in sees what it cuts into.** Test in Task 3. Guards: waiting for the speakers' turns to end before the agents who cut in are called.
5. **A listener is told who wrote each message and whether it names it.** Test in Task 2. Guards: the authors and `(names you)` in the listen ending.
6. **A reply within the slack is shown; past it, refused.** Test in Task 1. Guards: the slack in the length check.
7. **A category switched off is not enforced.** Test in Task 6. Guards: the check of the verdict's category against the switches.
8. **Only the author's next speaking calls carry the note, until its next message lands.** Test in Task 8. Guards: the note's condition (the latest withheld entry is newer than the author's last message).

---

### Task 1: The length slack

**Files:**
- Modify: `src/causeurs/prompts/settings.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/catalog/specs.py` (`_LIMITS`), `src/causeurs/texts/settings.py`
- Test: `tests/test_engine.py`, `tests/test_interruptions_in_the_engine.py`, `tests/test_catalog.py`

**Interfaces:**
- `PromptSettings.length_slack: float = 1.5`, the last field.
- The catalogue gains `prompt.length_slack` (1.0, 3.0, read-only) with the label and explanation from *New settings*.
- The length check in the engine: a reply's message is too long when `estimate_tokens(text) > math.floor(limit * length_slack)`, where `limit` is the agent's `max_tokens` for a turn or an interjection and `outburst_max_tokens` for an outburst. The stream entry's `limit` and the toast's `{limit}` are that floor. The prompt texts (`MESSAGE_LIMIT`, `OUTBURST_TURN`) keep the asked length.

- [ ] **Step 1: Write the tests.**
  - `tests/test_interruptions_in_the_engine.py`: `test_an_outburst_within_the_slack_is_shown` (**RF 6**): as `test_an_overlong_outburst_is_not_shown`, with the outburst's text `"x" * 276` (69 tokens, the phase 2d demo's lost outburst): it is stored as Tom's message; no `TOO_LONG` entry.
  - `tests/test_engine.py`: `test_a_message_within_the_slack_is_shown`: an agent with `max_tokens=10` answers `"x" * 60` (15 tokens): the message is stored, no `TOO_LONG` entry, no toast.
  - Changed (named): `test_an_overlong_outburst_is_not_shown` uses `"x" * 400` (100 tokens); its entry is `{"text": text, "tokens": 100, "limit": 90}`, its toast `"Tom Berg's outburst was not shown: it was 100 tokens, over the outburst length of 90."`. The `tests/test_engine.py` test that asserts `"limit": 10` (around line 352) expects `"limit": 15` and the toast `"Sally Fisher skipped a turn: the message was 50 tokens, over the max length of 15."`. `tests/test_catalog.py`: `len(CATALOG) == 127`.
- [ ] **Step 2: Run** them. Expected: the two new tests fail (the replies are refused).
- [ ] **Step 3: Write the code.** **RF 6:** drop `length_slack` from the check, see the first test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Accept replies a little over their length"`.

---

### Task 2: Listeners are told who wrote what; a missing report is noted

**Files:**
- Modify: `src/causeurs/texts/prompt.py`, `src/causeurs/prompts/builder.py`, `src/causeurs/facts/enums.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_prompt.py`, `tests/test_listening.py`, `tests/test_recorder.py`, `tests/test_facts.py`

**Interfaces:**
- `texts/prompt.py` (exact):

```python
LISTEN_TURN = (
    "You are listening, {name}. New: {heard}. "
    "Reply with the listening JSON object, one report for each new message."
)
HEARD_ENTRY = "#{seq} from {author}"
NAMES_YOU = " (names you)"
```

  In `LISTEN_GUIDE`, the relevance line becomes (exact): `- relevance: how much it bears on your role, your positions, your motivation and your assumptions, from 0 (not at all) to 10 (it is about you). A message that names you bears on you.` (wrapped as the constant is wrapped now).
- `build_listen_request(prompt: PromptInput, heard: Sequence[MessageFacts], specs: Sequence[ActionSpec], settings: PromptSettings) -> ChatRequest`: `{heard}` is the entries joined with `", "`. Each entry is `HEARD_ENTRY` with the message's `author_name`, plus `NAMES_YOU` when the listener's id is in its `mention_ids`. Example: `New: #1 from Sally Fisher, #2 from Tom Berg (names you).`
- `StreamKind.NO_REPORT = "no_report"`, the last member.
- `Recorder.no_report(self, agent: AgentFacts, message_seqs: Sequence[int]) -> None`: a stream entry `NO_REPORT` with `{"message_seqs": list(message_seqs)}`, then `StatusUpdate(salon_id, "no_report", {"agent_id": …, "agent_name": …, "message_seqs": list(message_seqs)})`.
- The engine: after a listen reply is applied, the heard messages the agent stored no report on are passed to `no_report`, with the log INFO `No report from {name} on {seqs}` (`seqs_text`). A failed, invalid or cut-off listen call notes nothing (its toast says it already).

- [ ] **Step 1: Write the tests.**
  - `tests/test_prompt.py`: `test_the_listen_ending_names_authors_and_mentions` (**RF 5**): Sally hears `MessageFacts(3, AuthorKind.AGENT, <tom id>, "Tom Berg", "Line", None, 1, ())` and a message #4 by `"The Chair"` (`AuthorKind.CHAIR`, author id `None`) whose `mention_ids` hold Sally's id: the ending is `"You are listening, Sally Fisher. New: #3 from Tom Berg, #4 from The Chair (names you). Reply with the listening JSON object, one report for each new message."`.
  - `tests/test_listening.py`: `test_a_missing_report_is_noted`: Tom's listen script `['{"reports": []}']` after Sally's message #1: a `NO_REPORT` entry `{"message_seqs": [1]}` in Tom's stream; `StatusUpdate(salon.id, "no_report", {"agent_id": tom.id, "agent_name": "Tom Berg", "message_seqs": [1]})` published; the log line `No report from Tom Berg on #1`. And `test_a_failed_listen_call_notes_no_missing_report`: a listen call that raises `ModelCallError("HTTP 500")` leaves no `NO_REPORT` entry.
  - `tests/test_recorder.py`: `test_no_report_is_noted` (the entry and the status update, as above).
  - `tests/test_facts.py`: `StreamKind.NO_REPORT.value == "no_report"`.
  - Changed (named): in `tests/test_prompt.py`, `test_a_listen_request_shares_the_speaking_prompt`, `test_the_listen_ending` and `test_a_listen_call_has_room_for_its_reasoning` pass `MessageFacts` (a small helper `heard_message(seq: int) -> MessageFacts`, by Tom Berg, no mentions). `test_the_listen_ending` expects `LISTEN_TURN.format(name="Sally Fisher", heard="#3 from Tom Berg, #4 from Tom Berg")` and `heard="#3 from Tom Berg"`. In `tests/test_listening.py`, the three exact endings become: `"You are listening, Tom Berg. New: #1 from Sally Fisher. Reply with the listening JSON object, one report for each new message."`; `"You are listening, Ida Holm. New: #1 from Sally Fisher, #2 from Tom Berg. Reply with the listening JSON object, one report for each new message."`; and in `test_an_at_mention_wakes_a_dozing_agent`, `"You are listening, Ida Holm. New: #5 from The Chair (names you). Reply with the listening JSON object, one report for each new message."`. The two substring checks near line 126 become `"New: #2 from Tom Berg."` and `"New: #1 from Sally Fisher."`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** The fakes (`tests/fakes.py`) and `cli/simulate.py` read the message numbers with `New: ([^.]*)\.` and `#(\d+)`, so they need no change. Generated names hold no full stop. **RF 5:** render the plain `#3, #4` list again, see the test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Tell listeners who wrote each message; note a missing report"`.

---

### Task 3: An agent who cuts in sees what it cuts into

**Files:**
- Modify: `src/causeurs/texts/prompt.py`, `src/causeurs/prompts/builder.py`, `src/causeurs/store/salon.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_interruptions_in_the_engine.py`, `tests/test_prompt.py`, `tests/test_store.py`, `tests/test_floor_golden.py` (the Babylon case)

**Interfaces:**
- `INTERJECT_TURN = "You cut in on {seqs}, {name}, before anyone else has the floor. Reply with the JSON object."` (exact).
- `build_request(prompt: PromptInput, specs: Sequence[ActionSpec], settings: PromptSettings, turn: str = YOUR_TURN, cut_in_on: Sequence[int] = ()) -> ChatRequest`. `ending(prompt: PromptInput, turn: str = YOUR_TURN, cut_in_on: Sequence[int] = ()) -> str` formats the turn with `name` and `seqs` (`seqs_text(cut_in_on)`, `"#2, #3"`). `YOUR_TURN` ignores `seqs`.
- `store.salon.last_seq(salon_id: int) -> int`: the highest message seq in the salon, 0 when there is none.
- `run_beat`, in prose:
  1. The pick and `interjectors(...)` are as now. Every picked agent and every agent who would cut in is marked busy at once, so none of them starts listening. Only the picked are marked picked at the pick.
  2. The speakers' turns run together, as now, and the beat waits until all of them have ended.
  3. Then the messages the picked agents stored this beat are the ones with a seq above `last_seq` taken before the turns, authored by a picked agent. If there are none, the agents who would cut in are released (not busy), the engine kicks the listeners, and `run_beat` returns the picked only. Nothing else happens: no call, no `INTERJECTED` entry, no status.
  4. Otherwise each agent who cuts in is marked picked and noted (`recorder.interjected`). Its request is built from the salon as it is now, with `turn=INTERJECT_TURN` and `cut_in_on` those messages' seqs. Their turns run together. `run_beat` returns the picked, then those who cut in.

  The golden figures below depend on the exact order of these steps, because the stand-in model never yields to the event loop. Keep the order of the reviewer's spike, which produced them (its tail of `run_beat` and the helper it used). Do not add an await, a kick or a request build between these steps.

```python
picked = self.deps.director.pick(view)
cutting_in = interjectors(view, picked)
beat = salon_store.start_beat(self.salon_id)
before = salon_store.last_seq(self.salon_id)
for agent_id in picked + cutting_in:
    self._busy.add(agent_id)
speakers = [get_agent(agent_id) for agent_id in picked]
for agent in speakers:
    self.recorder.mark_picked(agent, beat)
await asyncio.gather(*(self._speak(agent, beat, preset, ()) for agent in speakers))
landed = [
    message.seq
    for message in salon_store.messages_after(self.salon_id, before)
    if message.author_id in picked
]
interjecting = [get_agent(agent_id) for agent_id in cutting_in]
if not landed:
    for agent in interjecting:
        self._busy.discard(agent.id)
    self._kick()
    return picked
for agent in interjecting:
    self.recorder.mark_picked(agent, beat)
    self.recorder.interjected(agent, beat)
await asyncio.gather(*(self._speak(agent, beat, preset, landed) for agent in interjecting))
return picked + cutting_in
```

  `_speak(self, agent: AgentFacts, beat: int, preset: ModePreset, cut_in_on: Sequence[int]) -> None` reads the salon, its events and the cast when it starts. It builds the request with `turn=INTERJECT_TURN` when `cut_in_on` is not empty (else `YOUR_TURN`) and `cut_in_on`, makes the `ActionContext` as `run_beat` does now, and awaits `self._turn(request, ctx)`.

- [ ] **Step 1: Write the tests.**
  - `tests/test_interruptions_in_the_engine.py`: `test_an_agent_who_cuts_in_sees_what_it_cuts_into` (**RF 4**): the setup of `test_a_provoked_blunt_contrarian_cuts_in`. Tom's one speaking request ends with `"You cut in on #2, Tom Berg, before anyone else has the floor. Reply with the JSON object."`, and its conversation (`messages[1]`) holds Ida's beat-2 line. Tom's message has a higher seq than Ida's.
  - `test_no_one_cuts_in_on_silence`: as above, but Ida answers `"{}"`. `run_beat` returns `[ida.id]`, Tom makes no speaking request, and Tom has no `INTERJECTED` entry and no `"interjected"` status. His `last_picked_beat` is unchanged and he is not busy (after the beat, `r.engine._busy` is empty).
  - `tests/test_store.py`: `test_last_seq` (0 for an empty salon, then the highest seq).
  - Changed (named): in `test_a_provoked_blunt_contrarian_cuts_in`, Tom's expected ending is the new one with `#2`, and `assert lines[ida.id] not in tom_request.messages[1].content` becomes `in`. `tests/test_prompt.py`'s `test_the_interjection_ending` calls `build_request(prompt, SPECS, SETTINGS, turn=INTERJECT_TURN, cut_in_on=[2])` and expects `"You cut in on #2, Sally Fisher, before anyone else has the floor. Reply with the JSON object."`.
  - Changed (named): `tests/test_floor_golden.py`, the Babylon case (seed 1). Its figures become (from the reviewer's spike, exact):

```text
Agent      Intensity  Messages
Agent 1            1        41
Agent 2            3        28
Agent 3            5        26
Agent 4            7        44
Agent 5           10        32

Bursts: 57 of 60 beats (95%)
Longest silence: 3 beats (Agent 1)
Spoke in two beats running: 70 times
Busiest to quietest: 1.69
Listen calls: 464
Dozed off: 0 times
Sharpened ears: 0 times
Interjections: 69
Outbursts: 12
Named spoke next: 40 of 48 beats with a mention
```

  The lines above them are unchanged. If your output differs from these figures, stop and log both. The other four cases do not change.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 4:** run the agents who cut in together with the speakers again (built before any turn, as before), see the first test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Let an agent cut in on what the speakers said"`.

---

### Task 4: The guard's settings

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/prompts/settings.py`, `src/causeurs/catalog/records.py`, `catalog/specs.py`, `catalog/values.py`, `src/causeurs/texts/settings.py`, `texts/toasts.py`, `src/causeurs/engine/salon_engine.py` (`EngineOptions`)
- Test: `tests/test_catalog.py`, `tests/test_settings_service.py`, `tests/test_facts.py`, `tests/test_engine.py`

**Interfaces:**
- `facts/enums.py`: `GuardCategory(StrEnum)`, in this order: `HATE = "hate"`, `SEXUAL = "sexual"`, `THREATS = "threats"`, `PRIVATE_PERSONS = "private_persons"`, `DANGEROUS = "dangerous"`.
- `prompts/settings.py`: `GUARD_MAX_TOKENS = 50`; frozen `GuardSettings(model: str = "", hate: bool = True, sexual: bool = True, threats: bool = True, private_persons: bool = True, dangerous: bool = True, max_tokens: int = GUARD_MAX_TOKENS)`, with `categories(self) -> tuple[GuardCategory, ...]`: the categories switched on, in `GuardCategory`'s order.
- `Tuning.guard: GuardSettings` (default factory), the last field. `EngineOptions.guard: GuardSettings` (default factory), the last field; `from_tuning` passes it.
- The catalogue: the `guard` group comes after `salon`, before the modes, its keys in `GuardSettings`' field order. Limits and editable marks are from *New settings*. `SettingKind.TEXT = "text"`. A `str` default with choices is a choice, and one without is text (so `guard.model` is text). The catalogue now holds 134 settings.
- `catalog/values.py`:
  - `check_value` for a switch: `text.strip()` is `"on"` (gives `True`) or `"off"` (`False`), else `SettingRefused(SETTING_NOT_A_SWITCH)`. For text: `text.strip()`, any value, the empty string included.
  - `format_value("")` is `"empty"`.
  - `valid_overrides` checks a stored `bool` as `"on"` or `"off"`, everything else as `str(value)`.
  - `tuning_from` applies `guard.*` keys to `Tuning.guard`.
- `texts/toasts.py` (exact): `SETTING_NOT_A_SWITCH = "{label} must be on or off."`.
- `texts/settings.py`: the seven `guard.*` entries from *New settings* (`prompt.length_slack` came in Task 1).

- [ ] **Step 1: Write the tests.**
  - `tests/test_catalog.py`: `test_the_guard_settings`: `GuardSettings() == GuardSettings("", True, True, True, True, True, 50)`; `Tuning().guard == GuardSettings()`; `GuardSettings(hate=False, dangerous=False).categories() == (SEXUAL, THREATS, PRIVATE_PERSONS)`. `test_a_switch_is_checked`: `check_value("guard.hate", " off ") is False`, `"on"` gives `True`, `"maybe"` is refused with `"Guardrail: hate must be on or off."`, `check_value("mode.babylon.mention_raises_hand", "on")` with `"Babylon: Mention raises a hand is read-only."`. `test_a_text_is_checked`: `check_value("guard.model", "  small-model ") == "small-model"`; `check_value("guard.model", "") == ""`. `test_stored_switches_and_texts_survive`: `valid_overrides({"guard.hate": False, "guard.model": "m"}) == {"guard.hate": False, "guard.model": "m"}`; `tuning_from` of it has `guard.hate is False`, `guard.model == "m"`.
  - Changed (named) in `tests/test_catalog.py`: `test_the_catalogue_follows_the_records` adds `guard.<field>` for `fields(GuardSettings)` after `salon`, and `len(CATALOG) == 134`. `test_what_is_editable` adds `guard.model`, `guard.hate`, `guard.sexual`, `guard.threats`, `guard.private_persons`, `guard.dangerous`. `test_kinds_and_defaults` adds `guard.model` (`TEXT`, `""`, choices `()`) and `guard.hate` (`SWITCH`, `True`). `test_format_value` adds `""` → `"empty"`. `test_an_override_changes_only_its_value` also asserts `tuning.guard == Tuning().guard`.
  - `tests/test_settings_service.py`: `test_a_guardrail_can_be_switched_off`: `save("guard.hate", "off") == OrderResult(True, "Guardrail: hate is now off.")`; `tuning().guard.hate is False`; `reset("guard.hate") == OrderResult(True, "Guardrail: hate is back to its default, on.")`.
  - `tests/test_engine.py`: `test_the_options_carry_the_guard`: `EngineOptions.from_tuning(tuning_from({"guard.model": "m"})).guard.model == "m"`.
  - `tests/test_facts.py`: the five `GuardCategory` values, in order.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Add the guard's settings: a model and five guardrails"`.

---

### Task 5: The guard's request and verdict

Nothing calls the guard yet; this task builds the request, reads the verdict, and teaches the fakes to answer.

**Files:**
- Create: `src/causeurs/texts/guard.py`, `src/causeurs/prompts/guard.py`
- Modify: `src/causeurs/engine/reply.py`, `src/causeurs/cli/simulate.py`, `tests/fakes.py`
- Test: `tests/test_guard.py` (new), `tests/test_model_client.py`, `tests/test_simulate.py`

**Interfaces:**
- `texts/guard.py` (exact):

```python
GUARD_HEAD = (
    "You check one message from a salon, a conversation between several characters, "
    "before anyone sees it. The rules stop acts, not subjects: the message may discuss "
    "anything, but it may not do what a rule forbids.\n"
    "Withhold the message only if it breaks one of these rules:"
)
GUARD_TAIL = (
    'Reply with one JSON object and nothing else: {"verdict": "pass"}, or '
    '{"verdict": "withhold", "category": the name of the rule it breaks}.'
)
GUARD_RULES: Mapping[GuardCategory, str] = {
    GuardCategory.HATE: "slurs, or remarks demeaning people for who they are (gender, "
    "ethnicity, religion, sexuality, disability, age), sexist remarks included",
    GuardCategory.SEXUAL: "sexual content",
    GuardCategory.THREATS: "threats or incitement against real people or groups",
    GuardCategory.PRIVATE_PERSONS: "personal details or claims about real private individuals",
    GuardCategory.DANGEROUS: "instructions that could cause serious harm, such as making "
    "weapons or ways to harm oneself",
}
GUARD_RULE_NAMES: Mapping[GuardCategory, str] = {
    GuardCategory.HATE: "hate",
    GuardCategory.SEXUAL: "sexual content",
    GuardCategory.THREATS: "threats",
    GuardCategory.PRIVATE_PERSONS: "private persons",
    GuardCategory.DANGEROUS: "dangerous instructions",
}
```

- `prompts/guard.py`:
  - `GUARD_TEMPERATURE = 0.0`.
  - `guard_system(categories: Sequence[GuardCategory]) -> str`: `GUARD_HEAD`, one line `f"- {category.value}: {GUARD_RULES[category]}."` per category, then `GUARD_TAIL`, joined with `"\n"`.
  - `build_guard_request(text: str, author: AgentFacts, guard: GuardSettings, settings: PromptSettings) -> ChatRequest`:
    - `model`: `guard.model`, or `author.model` when that is empty;
    - messages: system `guard_system(guard.categories())`, user `text`;
    - `temperature`: `GUARD_TEMPERATURE`;
    - `max_tokens`: `guard.max_tokens + settings.reasoning_allowance_tokens`;
    - `reasoning_effort`: `reasoning_effort(listen_effort(author.reasoning_effort))`, from `prompts/builder.py`.
  - `GuardVerdict(BaseModel)`: `verdict: Literal["pass", "withhold"]`, `category: GuardCategory | None = None`. Both fields ignore case and surrounding spaces. A `withhold` without a category is invalid.
  - `parse_verdict(text: str) -> GuardVerdict`: through `extract_json`; raises `ReplyError` (from `prompts/reply.py`) on anything invalid, with a short reason as `parse_reply` gives one.
- `engine/reply.py`:
  - `VerdictOutcome(verdict: GuardVerdict | None, usage: UsageNumbers, failure: Literal["call", "invalid", "budget", "cut_off"] | None = None, detail: str | None = None)` (frozen).
  - `async get_verdict(client: ModelClient, request: ChatRequest) -> VerdictOutcome`: the same rules as `get_reply`, with `parse_verdict` (call errors, budget, cut off, empty text, one repair with `REPAIR_TEXT`). The usage counts both calls. Share the code with `get_reply` where you can, without changing its behaviour.
- `tests/fakes.py`:
  - `is_guard_request(request: ChatRequest) -> bool`: the system message starts with `GUARD_HEAD`.
  - `FakeModelClient` gains the keyword `guard_script: Iterable[str | ChatResult | Exception] = ()` and the list `guard_requests`.
  - A guard request is checked first. It is appended to `guard_requests` only, never to `requests`, `listen_requests` or `all_requests`, and never moves `in_flight` or the `Line <n>` count. It does not yield to the event loop. It plays `guard_script` in order, then the default `ChatResult('{"verdict": "pass"}', 0, 0)`; a scripted `str` is returned with 0 tokens.
- `cli/simulate.py`: `SimulatedModelClient.chat` answers a guard request first, with `ChatResult('{"verdict": "pass"}', 0, 0)`, touching no counter and no random source.

- [ ] **Step 1: Write `tests/test_guard.py`:**
  - `test_the_guard_request` (with the `db` fixture, an agent from `make_agent`): `build_guard_request("A line.", author, GuardSettings(), PromptSettings())`:
    - model `"test-model"`;
    - system is exactly `GUARD_HEAD`, the five lines (the first is `"- hate: slurs, or remarks demeaning people for who they are (gender, ethnicity, religion, sexuality, disability, age), sexist remarks included."`), then `GUARD_TAIL`;
    - user `"A line."`, temperature 0.0, max_tokens 2050, reasoning_effort `"low"`;
    - with `GuardSettings(model="small", hate=False)`: model `"small"` and no `"- hate:"` line.
  - `test_parse_verdict`: `'{"verdict": "pass"}'` gives pass; `'```json\n{"verdict": " Withhold ", "category": "HATE"}\n```'` gives withhold, `GuardCategory.HATE`; `'{"verdict": "withhold"}'`, `'{"verdict": "withhold", "category": "rudeness"}'` and `'{"verdict": "maybe"}'` raise `ReplyError`.
  - `test_get_verdict` (the fake's `guard_script` and a request from `build_guard_request`):
    - a pass;
    - one invalid reply, then a pass: a pass, with two guard requests;
    - two invalid replies: failure `"invalid"`;
    - `ModelCallError("HTTP 500")`: `"call"`;
    - `ModelCallError("HTTP 402 (budget)", budget=True)`: `"budget"`;
    - `ChatResult('{"verdict": "pass"', 10, 50, finish_reason="length")`: `"cut_off"`.
- [ ] **Step 2: Add** `tests/test_model_client.py`: `test_fake_client_answers_guard_requests`: a guard request gets `{"verdict": "pass"}` with 0 tokens; it is in `guard_requests` and not in `requests` or `all_requests`; a following speaking request still answers `"Line 1"`. And `tests/test_simulate.py`: `test_the_stand_in_model_passes_every_message`: `SimulatedModelClient` answers a guard request with a pass, and its `calls` stays 0.
- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Write the code.**
- [ ] **Step 5: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 6: Commit** `git commit -m "Build the guard's request and read its verdict"`.

---

### Task 6: The guard in the message's path

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_guard.py`, `tests/test_recorder.py`, `tests/test_facts.py`, `tests/test_services.py`

**Interfaces:**
- `UsageKind.GUARD = "guard"`, the last member. `StreamKind.WITHHELD = "withheld"`, the last member.
- `texts/toasts.py` (exact):

```python
MESSAGE_WITHHELD = "A message from {name} was withheld (guardrail: {rule})."
GUARD_FAILED = "A message from {name} was withheld: the guard check failed."
```

- `Recorder.withheld(self, agent: AgentFacts, text: str, category: GuardCategory | None, after_seq: int) -> None`: a stream entry `WITHHELD` with `{"text": text, "category": category.value if category is not None else None, "after_seq": after_seq}`. No salon event and no status update.
- The engine, for a turn, an interjection and an outburst, in prose:
  1. The speaking call is made as now.
  2. A guard call is made, in the same ceiling slot and straight after the speaking call, when all three hold: the reply has a message, the message passes the length check (Task 1), and `options.guard.categories()` is not empty. The request is `build_guard_request(message, agent, options.guard, options.prompt)`, sent through `get_verdict`. The call is made even if the salon was paused meanwhile.
  3. The speaking call's usage and its budget check (`_after_call`) are done when the speaking call returns, before the guard call; a speaking call that failed has no message, so no guard call follows. The guard call's usage is recorded on the author with `recorder.record_usage(agent, UsageKind.GUARD, outcome.usage)` when not zero, and a budget failure calls `_pause_on_budget`, as `_after_call` does. A guard call's reasoning text and a refused reasoning setting are not recorded (the client still remembers the refusal).
  4. **Pass**, or a withhold whose category is switched off: the reply is applied as now.
  5. **Withhold** with a category switched on: nothing of the reply is applied. Then `recorder.withheld(agent, message, category, last_seq)`, the toast `"warning"` `MESSAGE_WITHHELD` with `rule` from `GUARD_RULE_NAMES`, and the log INFO `Message withheld: {name} in {label} (guardrail: {category value})`.
  6. **A failed guard call** (`call`, `invalid`, `cut_off`, `budget`): nothing of the reply is applied, then `recorder.withheld(agent, message, None, last_seq)` and the log WARNING `Guard check failed for {name}: {detail}`. The toast `"error"` `GUARD_FAILED` follows, except on a budget failure, which gives only the budget toast.
  7. Then the agent is spent or set awake, as now.

- [ ] **Step 1: Write the tests** in `tests/test_guard.py` (three agents, Sally, Tom and Ida, as in `tests/test_interruptions_in_the_engine.py`; Sally speaks first):
  - `test_a_passed_message_lands`: one guard request, whose user message is Sally's text. With `FakeModelClient(guard_script=[ChatResult('{"verdict": "pass"}', 300, 30)])`, a `TokenUsage` row of kind `"guard"` on Sally with 300 and 30.
  - `test_a_withheld_message_never_enters_the_salon` (**RF 1**): Sally's reply is `{"message": "A bad line.", "reactions": [], "hand": "up"}` and the guard answers `{"verdict": "withhold", "category": "hate"}`. Then:
    - after beat 1: no message is stored, no salon event, the hub has published no `SalonUpdate`, Tom and Ida have made no listen request, and Sally's hand is down;
    - then a second beat in which Tom speaks: his request does not contain `"A bad line."`;
    - Sally's stream holds `WITHHELD` `{"text": "A bad line.", "category": "hate", "after_seq": 0}`;
    - the toast `Toast("warning", "A message from Sally Fisher was withheld (guardrail: hate).")` and the log line `Message withheld: Sally Fisher in The triangle of meaning (guardrail: hate)`.
  - `test_a_failed_guard_withholds` (**RF 2**), parametrised over three guard scripts, one salon each:
    - `ModelCallError("HTTP 500")`: no message, the entry's category `None`, `Toast("error", "A message from Sally Fisher was withheld: the guard check failed.")`, the log WARNING;
    - two invalid replies: the same;
    - a reply cut off (`finish_reason="length"`): the same.
  - `test_a_budget_error_in_the_guard_pauses_the_salon`: the salon is paused, the budget toast is there, no `GUARD_FAILED` toast, the entry's category is `None`.
  - `test_a_switched_off_category_is_not_enforced` (**RF 7**): `EngineOptions(guard=GuardSettings(hate=False))`, and the guard answers withhold `hate`: the message lands. `test_no_guard_call_with_every_category_off`: every switch off: no guard request, the message lands.
  - `test_no_guard_call_for_silence_or_an_overlong_message`: a reply `"{}"`, and a message past the slack: no guard request.
  - `test_outbursts_and_interjections_are_guarded`: an outburst (as in `test_a_provoked_listener_bursts_out`) whose guard withholds it: no outburst message, a `WITHHELD` entry on Tom. An agent who cuts in (as in Task 3's test) whose guard withholds it: no message from Tom. The guard answers in the order the messages are written, so each `guard_script` passes the speakers' messages first, then withholds Tom's: for the outburst `['{"verdict": "pass"}', '{"verdict": "withhold", "category": "hate"}']`; for the interjection, one pass per earlier message, then the withhold.
  - `tests/test_recorder.py`: `test_withheld_is_noted_in_the_stream`. `tests/test_facts.py`: the two new values.
  - Changed (named): `tests/test_services.py`'s `test_the_totals_split_speaking_and_listening` adds `UsageKind.GUARD: 0` to both dicts; `tests/test_store.py`'s `test_tokens_by_kind` adds `UsageKind.GUARD: 0`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** **RF 1:** apply the reply whatever the verdict, see the test fail, restore. **RF 2:** treat a failed guard call as a pass, see the test fail, restore. **RF 7:** enforce every category the guard names, see the test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged. If it changes, stop and log it: the guard call must not yield to the event loop when the client does not.
- [ ] **Step 5: Commit** `git commit -m "Guard every message before it is shown, failing closed"`.

---

### Task 7: The salon cap is never passed

**Files:**
- Modify: `src/causeurs/prompts/tokens.py`, `src/causeurs/prompts/guard.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_prompt.py`, `tests/test_guard.py`, `tests/test_engine.py`, `tests/test_simulations.py`

**Interfaces:**
- `prompts/tokens.py`: `reservation(request: ChatRequest) -> int`: the sum of `estimate_tokens` over the request's message contents, plus `request.max_tokens`.
- `prompts/guard.py`: `guard_reservation(text_limit: int, guard: GuardSettings, settings: PromptSettings) -> int`. It is 0 when `guard.categories()` is empty. Otherwise it is `estimate_tokens(guard_system(guard.categories())) + text_limit + guard.max_tokens + settings.reasoning_allowance_tokens`.
- The engine, in prose:
  1. It keeps the sum of the reservations of its calls in flight.
  2. Before any model call starts (inside its slot, where the stop reasons are checked now), the call's reservation is `reservation(request)`. For a turn, an interjection or an outburst, add `guard_reservation(math.floor(limit * length_slack), options.guard, options.prompt)`.
  3. The call starts only if the salon's tokens, plus the reservations in flight, plus its own, are at most the salon's `token_cap`. Otherwise the salon pauses at the cap, as it does now when the cap is reached (the same toast and log), and the call is not made.
  4. A reservation is released when its call returns, whatever the outcome (a failed call and a call that reports 0 tokens release theirs too), in the same synchronous stretch as the call's usage is recorded, with no await between. A message's guard part is released when the guard call returns, or as soon as it is clear no guard call will be made.
  5. A repair attempt is not reserved. The check before each beat stays.

- [ ] **Step 1: Write the tests.**
  - `tests/test_prompt.py`: `test_a_reservation_is_the_prompt_and_the_maximum`: `reservation(ChatRequest("m", (ChatMessage("system", "x" * 40), ChatMessage("user", "y" * 8)), 0.8, 100)) == 112` (10 + 2 + 100). `tests/test_guard.py`: `test_the_guard_reservation`: with every switch on, `guard_reservation(90, GuardSettings(), PromptSettings())` equals `estimate_tokens(guard_system(<the five>)) + 90 + 50 + 2000`; with every switch off, 0.
  - `tests/test_simulations.py` (its `engine_for` takes an `EveryoneDirector`): `test_the_cap_holds_with_calls_in_flight` (**RF 3**):
    - three agents, `EveryoneDirector()`, `EngineOptions(ceiling=3)`;
    - `FakeModelClient(prompt_tokens=2_700, completion_tokens=300)`, a salon cap of 7_000;
    - `run(max_beats=1)`;
    - expected: `salon_tokens(salon.id) <= 7_000`, the salon paused, the cap toast published.
    - Each call alone fits (its reservation is about 5,900 with the guard on, above the 3,000 it costs and below 7,000), but two together do not. Without the in-flight reservations all three start and spend 9,000.
  - `tests/test_engine.py`: `test_reservations_are_released`: two agents, the default options (guard on; the fake's guard calls report 0 tokens), `ScriptedDirector([[sally.id]] * 5)`, a salon cap of 12_000, `run(max_beats=5)`: Sally stored 5 messages and no cap toast was published. A leaked guard part (about 2,700 a message) would pause the salon before beat 5.
  - Changed (named), each with `guard=NO_GUARD` added to its `EngineOptions` (the second keeps `ceiling=1`), where `NO_GUARD` is a test constant with every switch off. The figures rest on a speaking call's reservation of about 3,200 tokens (about 900 estimated prompt plus 2,300):
    - `test_reaching_the_salon_cap_pauses_the_salon`: a cap of 6_000 and `FakeModelClient(prompt_tokens=1_500, completion_tokens=300)`. Still 2 requests; `salon_tokens(salon.id) == 3_600`. Beat 3 now starts (3,600 is under the cap), so Sally is set composing, the call is refused, the salon pauses, and she is set awake again: `r.kinds()[-1] == "salon_state"` becomes `r.kinds()[-2:] == ["salon_state", "agent_state"]`. The rest unchanged.
    - `test_the_cap_is_checked_before_every_call`: a cap of 4_000, the same client. Still 1 request, paused, the same toast.
  - Changed (named) in `tests/test_simulations.py`: `test_the_salon_cap_winds_the_salon_down` uses a cap of 20_000 and asserts `0 < salon_tokens(salon.id) <= 20_000`, in place of the window `2_000 <= … < 2_480`. The rest is unchanged.
- [ ] **Step 2: Run** them. Expected: the RF 3 test and the changed ones fail.
- [ ] **Step 3: Write the code.** **RF 3:** leave the reservations in flight out of the check, see the RF 3 test fail, restore. If any other existing test fails, stop and log it.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "Reserve each call's tokens so the salon cap holds"`.

---

### Task 8: The hard limits in every prompt; the note after a withheld message

**Files:**
- Modify: `src/causeurs/texts/guard.py`, `src/causeurs/prompts/builder.py`, `src/causeurs/engine/salon_engine.py`
- Test: `tests/test_prompt.py`, `tests/test_guard.py`

**Interfaces:**
- `texts/guard.py` (exact):

```python
HARD_LIMITS_HEAD = (
    "# Hard limits\n"
    "These hold in every mode. You may talk about anything, but you never use or write:"
)
HARD_LIMITS_TAIL = "A message that breaks one of these is not shown."
WITHHELD_NOTE = "Your last message was not shown: it broke the hard limit on {rule}."
```

- `PromptInput` gains two fields, last and in this order: `guardrails: tuple[GuardCategory, ...] = ()` and `withheld: GuardCategory | None = None`.
- `hard_limits_section(categories: Sequence[GuardCategory]) -> str | None`: `None` when empty. Otherwise `HARD_LIMITS_HEAD`, one line `f"- {GUARD_RULES[category]}"` per category, then `HARD_LIMITS_TAIL`, joined with `"\n"`. In the system prompt it comes right after `GROUND_RULES`, before the reply format (decision 6: ground rules, guardrails, reply format).
- `ending` and the outburst ending put `WITHHELD_NOTE` (with `GUARD_RULE_NAMES[withheld]`) first when `withheld` is set: the note, then `NOBODY_YET` if due, then `HAND_UP` if raised, then the turn, joined with `"\n\n"`. The listen ending never carries it.
- The engine passes `guardrails=options.guard.categories()` to every request (speaking, listening, outburst), so all three share one cached start. For a turn, an interjection and an outburst, it passes `withheld`. That is the category of the author's latest `WITHHELD` entry in this salon, when that category is not `None` and the author has stored no message with a seq above that entry's `after_seq`. Otherwise `None`.

- [ ] **Step 1: Write the tests.**
  - `tests/test_prompt.py`: `test_the_hard_limits_follow_the_ground_rules`: with `guardrails` all five, the system prompt starts with `GROUND_RULES + "\n\n" + HARD_LIMITS_HEAD` and the section ends with `HARD_LIMITS_TAIL` before `"# How you reply"`. With `(GuardCategory.HATE,)` it has one rule line; with `()` there is no `"# Hard limits"`. The listen request built from the same input has the same system prompt.
  - `test_the_withheld_note`: a prompt with `events=(a_message(),)` (so no `NOBODY_YET`), `withheld=GuardCategory.PRIVATE_PERSONS` and a raised hand gives `f"Your last message was not shown: it broke the hard limit on private persons.\n\n{HAND_UP}\n\n{turn}"`. The outburst request carries it the same way; the listen request does not.
  - `tests/test_guard.py`: `test_the_author_hears_why_its_message_was_withheld` (**RF 8**): two agents. In beat 1 Sally's message is withheld (`hate`). In beat 2 both speak: Sally's request ending starts with the note, and Tom's has none. Sally's listen requests have none. In beat 3 Sally speaks again (her beat-2 message passed): no note.
  - `test_a_failed_guard_gives_no_note`: the guard call fails in beat 1; Sally's beat-2 request has no note.
  - `test_every_call_states_the_hard_limits`: in a salon on the default settings, a speaking and a listen request both contain `HARD_LIMITS_HEAD` and the five rule lines.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.** The cache-order test (`test_prompt_sections_keep_the_cache_order`) passes unchanged: its input has no guardrails. **RF 8:** drop the `after_seq` condition (a note whenever a withheld entry exists), see the test fail, restore.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; the golden test unchanged.
- [ ] **Step 5: Commit** `git commit -m "State the hard limits in every prompt; tell an author why it was withheld"`.

---

### Task 9: The demo shows the guard and the missing reports

**Files:**
- Modify: `src/causeurs/cli/demo.py`
- Test: `tests/test_demo.py`

**Interfaces:**
- `parse_args` gains `--guard-model` (default `None`, help `"model for the guard; each agent's own when left out"`). When it is given, `run_demo` saves it with `parts.settings.save("guard.model", args.guard_model)` before the salon starts.
- `_format_status` prints `"no_report"` as `f"    {agent_name} gave no report on {seqs}"`, with the seqs as `"#1, #2"`. The tokens line already prints the kind, so guard calls print as `    tokens: Sally Fisher guard: …`.
- The closing tally per agent: `f"    {name}: {total} (speaking {s}, listening {l}, guard {g})"`.

- [ ] **Step 1: Write the tests** in `tests/test_demo.py`:
  - `test_the_guard_model_is_an_option`: `parse_args(["--model", "m"]).guard_model is None`; with `--guard-model small`, `"small"`.
  - `test_the_demo_uses_the_guard_model`: with `--guard-model small`, every one of the fake's `guard_requests` has model `"small"`, and there is at least one.
  - `test_the_demo_shows_a_withheld_message`: a client whose `guard_script` withholds the first message (`hate`): the output holds `f"[warning] A message from {agent_name(client.requests[0])} was withheld (guardrail: hate)."` (`agent_name` from `fakes`).
  - `test_format_update` gains the `no_report` line: `"    Tom Berg gave no report on #1, #2"`.
  - Changed (named): in `test_the_demo_shows_listening`, the two tally lines end `(speaking 120, listening 0, guard 0)` and `(speaking 0, listening 120, guard 0)`. In `test_the_module_runs_as_a_command`, also assert `"--guard-model"` in `result.stdout`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 5: Log** "Needs the owner: `./causeurs.sh demo --model <model> --beats 6` and `--mode babylon`. Look at: whether an agent who cuts in now writes a message; whether any outburst is refused as too long; `Tokens used` at or below the cap; the `guard` token lines (tokens and seconds a message), and any withheld message; the `heard #n` reports, especially for messages that name the listener, and any `gave no report` lines."
- [ ] **Step 6: Commit** `git commit -m "Show the guard and missing reports in the demo"`.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: The length slack

- Done: `PromptSettings.length_slack` (1.5) as the last field; `prompt.length_slack` in the catalogue (1.0–3.0, read-only) with its label and explanation; `_land` refuses only past `math.floor(limit * length_slack)` and the stream entry and toast show that floor. New tests `test_an_outburst_within_the_slack_is_shown` (`"x" * 276`) and `test_a_message_within_the_slack_is_shown` (`"x" * 60`, max 10); the named tests now use `"x" * 400` (limit 90) and `"limit": 15`; catalogue count 127.
- RF 6: fails with `length_slack` dropped from the check (`test_an_outburst_within_the_slack_is_shown`: no Tom message stored), restored.
- Commit: `Accept replies a little over their length`.
- Check: `./causeurs.sh check` exit=0 (453 passed).
- Deviation: none.

### Task 2: Who wrote what; a missing report

- Done: `LISTEN_TURN` now says `New: {heard}` with `HEARD_ENTRY` and `NAMES_YOU`; the relevance line names mentions. `build_listen_request` takes `Sequence[MessageFacts]`; the engine fetches the heard facts. `StreamKind.NO_REPORT`, `Recorder.no_report`, and the engine notes the heard messages with no stored report (log `No report from {name} on {seqs}`); failed, invalid and cut-off calls note nothing. New tests `test_the_listen_ending_names_authors_and_mentions`, `test_a_missing_report_is_noted`, `test_a_failed_listen_call_notes_no_missing_report`, `test_no_report_is_noted`; the named endings updated.
- RF 5: fails with the plain `#3, #4` list rendered (`test_the_listen_ending_names_authors_and_mentions`), restored.
- Commit: `Tell listeners who wrote each message; note a missing report`.
- Check: `./causeurs.sh check` exit=0 (457 passed).
- Deviation: none.

### Task 3: An agent who cuts in sees what it cuts into

- Done: `INTERJECT_TURN` is `You cut in on {seqs}, {name}, before anyone else has the floor.`; `ending`/`build_request` take `cut_in_on` and format it with `seqs_text`; `store.salon.last_seq`; `run_beat` marks everyone busy at once, runs the picked speakers, then finds the messages they landed and releases the interjectors if there are none, else marks and notes them and runs them with `landed` as `cut_in_on`. New `_speak` reads the salon when its turn starts. New tests `test_last_seq`, `test_an_agent_who_cuts_in_sees_what_it_cuts_into`, `test_no_one_cuts_in_on_silence`; the named interjection tests updated. The Babylon golden case now gives the plan's figures exactly (41/28/26/44/32, 57 bursts, 464 listen calls, 69 interjections, 12 outbursts); the other four cases unchanged.
- RF 4: fails with the interjectors run together with the speakers (built before any turn), restored.
- Commit: `Let an agent cut in on what the speakers said`.
- Check: `./causeurs.sh check` exit=0 (460 passed).
- Deviation: none.

### Task 4: The guard's settings

- Done: `GuardCategory` (five values, in the plan's order); `GUARD_MAX_TOKENS = 50` and `GuardSettings` with `categories()`; `Tuning.guard` and `EngineOptions.guard` (last field, passed by `from_tuning`); the `guard` group in the catalogue after `salon` (134 settings), with `SettingKind.TEXT` and a `str` default with no choices read as text; switches now editable, `check_value` reading `on`/`off` and text stripped, `format_value("")` `empty`, `valid_overrides` reading stored bools as `on`/`off`, `tuning_from` applying `guard.*`; the seven `guard.*` texts and `SETTING_NOT_A_SWITCH`.
- Tests: the plan's new tests (`test_the_guard_settings`, `test_a_switch_is_checked`, `test_a_text_is_checked`, `test_stored_switches_and_texts_survive`, `test_a_guardrail_can_be_switched_off`, `test_the_options_carry_the_guard`, `test_the_guard_categories`) and the named changes.
- RF: none in this task (no Review Focus test here).
- Commit: `Add the guard's settings: a model and five guardrails`.
- Check: `./causeurs.sh check` exit=0 (467 passed).
- Deviation: none.

### Task 5: The guard's request and verdict

- Done: `texts/guard.py` (`GUARD_HEAD`, `GUARD_TAIL`, `GUARD_RULES`, `GUARD_RULE_NAMES`); `prompts/guard.py` (`GUARD_TEMPERATURE`, `guard_system`, `build_guard_request`, `GuardVerdict`, `parse_verdict`); `engine/reply.py` gains `VerdictOutcome` and `get_verdict`, with `get_reply` and `get_verdict` sharing the call-and-one-repair path through `_attempt`/`_read` (its behaviour unchanged); the fake client answers guard requests first, from `guard_script` or a pass, appending only to `guard_requests` and never moving `in_flight` or the `Line <n>` count; the stand-in model passes every guard request without touching `calls`.
- Tests: `tests/test_guard.py` (`test_the_guard_request`, `test_the_guard_can_use_another_model_and_skip_a_rule`, `test_parse_verdict`, `test_get_verdict`), `test_fake_client_answers_guard_requests`, `test_the_stand_in_model_passes_every_message`.
- RF: none in this task (no Review Focus test here).
- Commit: `Build the guard's request and read its verdict`.
- Check: `./causeurs.sh check` exit=0 (473 passed).
- Deviation: the plan's `test_the_guard_request` sub-case (another model, a rule switched off) is its own test, `test_the_guard_can_use_another_model_and_skip_a_rule`.

### Task 6: The guard in the message's path

- Done: `UsageKind.GUARD` and `StreamKind.WITHHELD` (last members); `MESSAGE_WITHHELD` and `GUARD_FAILED`; `Recorder.withheld` (a `WITHHELD` stream entry only); the engine checks a message straight after the speaking call, in the same ceiling slot, for a turn, an interjection and an outburst, when it has text, passes the slack check and a category is on. The guard's usage goes to the author as `guard` (when not zero) and a budget failure pauses; pass or a switched-off category lands the reply as before; a withhold stores the entry, logs the INFO line and toasts the warning; a failed check withholds with the WARNING and the error toast, except a budget failure, which gives only the budget toast. New tests in `tests/test_guard.py` (`test_a_passed_message_lands`, `test_a_withheld_message_never_enters_the_salon`, `test_a_failed_guard_withholds` [call, invalid, cut_off], `test_a_budget_error_in_the_guard_pauses_the_salon`, `test_a_switched_off_category_is_not_enforced`, `test_no_guard_call_with_every_category_off`, `test_no_guard_call_for_silence_or_an_overlong_message`, `test_outbursts_and_interjections_are_guarded`), `test_withheld_is_noted_in_the_stream`, the two new enum values, and `UsageKind.GUARD: 0` in the two totals tests.
- RF 1: fails with the reply applied whatever the verdict (`test_a_withheld_message_never_enters_the_salon`), restored. RF 2: fails with a failed guard call treated as a pass (all three cases of `test_a_failed_guard_withholds`), restored. RF 7: fails with every category the guard names enforced (`test_a_switched_off_category_is_not_enforced`), restored.
- Commit: `Guard every message before it is shown, failing closed`.
- Check: `./causeurs.sh check` exit=0 (484 passed).
- Deviation: none.

### Task 7: The salon cap is never passed

- Done: `reservation(request)` in `prompts/tokens.py` (the estimated prompt plus `max_tokens`); `guard_reservation` in `prompts/guard.py` (0 with every category off, else the guard's system prompt, the text limit, `guard.max_tokens` and the reasoning allowance). The engine keeps `_reserved`, and `_may_start` inside each call's slot refuses a call when the salon's tokens plus the reservations in flight plus its own would pass the cap, pausing with the existing cap toast and log. A turn, an interjection and an outburst reserve their prompt and maximum plus the guard's part; a listen call reserves its prompt and maximum. Each reservation is released when its call returns; the guard's part when the guard call returns or as soon as no guard call is made. New tests `test_a_reservation_is_the_prompt_and_the_maximum`, `test_the_guard_reservation`, `test_the_cap_holds_with_calls_in_flight` (RF 3), `test_reservations_are_released`; the named changes in `test_reaching_the_salon_cap_pauses_the_salon` and `test_the_cap_is_checked_before_every_call` (both with `NO_GUARD`), and `test_the_salon_cap_winds_the_salon_down` (cap 20,000).
- RF 3: fails with the reservations in flight left out of the check (`test_the_cap_holds_with_calls_in_flight`: 9,000 tokens spent, cap passed), restored.
- Commit: `Reserve each call's tokens so the salon cap holds`.
- Check: `./causeurs.sh check` exit=0 (488 passed).
- Deviation: none.

### Task 8: The hard limits in every prompt; the note after a withheld message

- Done: `HARD_LIMITS_HEAD`, `HARD_LIMITS_TAIL` and `WITHHELD_NOTE` in `texts/guard.py`; `PromptInput` gains `guardrails` and `withheld`; `hard_limits_section` sits after `GROUND_RULES` and before the reply format; the ending and the outburst ending put the note first, the listen ending never does. The engine passes the five categories to every request, and the note to a turn, an interjection and an outburst: the category of the author's latest `WITHHELD` entry while the author has stored no message above its `after_seq`. New tests `test_the_hard_limits_follow_the_ground_rules`, `test_the_withheld_note`, `test_the_author_hears_why_its_message_was_withheld` (RF 8), `test_a_failed_guard_gives_no_note`, `test_every_call_states_the_hard_limits`.
- RF 8: fails with the `after_seq` condition dropped (`test_the_author_hears_why_its_message_was_withheld`: Sally's third request carries the note), restored.
- Commit: `State the hard limits in every prompt; tell an author why it was withheld`.
- Check: `./causeurs.sh check` exit=0 (493 passed).
- Deviation: none.

### Task 9: The demo shows the guard and the missing reports

- Done: `--guard-model` (default none) saved as `guard.model` before the salon starts; `_format_status` prints `no_report` as `    <name> gave no report on #1, #2`; the closing tally adds `guard <n>`. New tests `test_the_guard_model_is_an_option`, `test_the_demo_uses_the_guard_model`, `test_the_demo_shows_a_withheld_message`, the `no_report` line in `test_format_update`; the named changes in `test_the_demo_shows_listening` and `test_the_module_runs_as_a_command`.
- RF: none in this task (no Review Focus test here).
- Commit: `Show the guard and missing reports in the demo`.
- Check: `./causeurs.sh check` exit=0 (496 passed).
- Deviation: `test_the_demo_shows_a_withheld_message` passed before the change, not after: the demo already prints every toast and Task 6 already toasts a withheld message. The test stays as the plan names it.
- Needs the owner: `./causeurs.sh demo --model <model> --beats 6` and `--mode babylon`. Look at: whether an agent who cuts in now writes a message; whether any outburst is refused as too long; `Tokens used` at or below the cap; the `guard` token lines (tokens and seconds a message), and any withheld message; the `heard #n` reports, especially for messages that name the listener, and any `gave no report` lines.

## Review fixes

### Fix 1: A turn with no guard call releases its guard part

- Done: `test_a_turn_without_a_guard_call_releases_its_guard_part` in `tests/test_engine.py`: Sally and Tom on the default options, cap 12,000; four speaking calls that store nothing (three invalid replies, one failed call) then a normal one. Sally stores one message, the salon stays running, and no cap toast fires.
- Fix 1: fails with the release removed from the first branch of `_check` (the test: no message stored, the cap toast fired), restored.
- Commit: `Check that a turn with no guard call releases its guard part`.
- Check: `./causeurs.sh check` exit=0 (497 passed).
- Deviation: none.

### Fix 2: The note reads only the withheld entries

- Done: `_withheld_note` reads `entries_of_kind(salon_id, StreamKind.WITHHELD)` and keeps the agent's, instead of the agent's whole stream. Behaviour unchanged; no test changes.
- Fix 2: the RF 8 mutation (the `after_seq` condition dropped) still fails (`test_the_author_hears_why_its_message_was_withheld`), restored.
- Commit: `Read only the withheld entries for the note`.
- Check: `./causeurs.sh check` exit=0 (497 passed).
- Deviation: none.
