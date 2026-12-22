# Phase 5a: The Running Summary — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First check that your copy of `main` is at the commit the start note on the note board names, then create the branch: `git fetch origin`, then `git switch --no-track -c phase-5a-running-summary origin/main`. Do Tasks 1 to 5 in order, one commit each. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit adds this file too. Report the check's exit code (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. Everything under *The screens* is the reviewer's.

**Goal:** When a conversation grows too long and its older part leaves the prompts, the Rapporteur writes a summary that takes its place. Until now the older part was simply gone.

**Architecture:** A new engine part, `summarizing`, writes the summary when the beat loop is about to cut the conversation. The summary is stored with the stretch (decision 6) and stands at the end of the salon section, so it changes only when the cut has broken the cache anyway. It passes the guard, counts under the salon's cap, and a lost one leaves the old one standing.

**Tech Stack:** Python 3.11, asyncio, Peewee, pytest. No new dependency. One migration step (two columns).

**Spec:** the design (*The Rapporteur*, *Settings*), the architecture (principles 2, 4 to 7; decisions 4, 6, 10, 13 to 17), `docs/roadmap.md` (*Phase 5*), `CLAUDE.md`.

## Global Constraints

- `./causeurs.sh check` passes before every commit. No new dependency. `SCHEMA_VERSION` goes from 8 to 9 in Task 1 and stays there.
- No test calls a real model. The layers and the engine's imports are as `tests/test_layers.py` holds them; the one new engine module and its imports are in Task 4.
- **The golden test does not change.** Its Rapporteur has no model, so no summary is written there. If it moves, stop.
- The prompt order does not change: the summary is the end of the salon section. While no summary exists, every prompt is byte for byte as before.
- Every number is a named field or constant. Exact texts and docstrings given here are exact.
- **Existing tests change only where a task names them.** Any other failing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard,** logged as "RF n: fails with … removed".
- Nothing in `web/`, `templates/` or `static/` changes.

## Settled with the owner (2026-12-22)

1. The summary is written when the older part is about to be dropped, from the old summary and that part. If the call fails, the old one stays and the next one covers the gap.
2. It stands at the end of the salon section.
3. The guard checks it. It counts under the salon's cap; the Rapporteur's own token cap is not used.
4. Without a model for the Rapporteur the salon still starts, with a warning, and works as today.
5. The Rapporteur asks for no clarifications: the summary names what is unclear or open.
6. Its configuration: model, reasoning effort, summary length. No traits, no tools.
7. The summary can be read on the salon dashboard.
8. It is written with the markdown that messages allow (bold, italics, lists), without headings or emoji. The Rapporteur never reacts.

## The reviewer's calls (the owner may veto)

- **The summary length is a setting** (`prompt.summary_max_tokens`, 600, from 200 to 2,000), beside the listen length, not the Rapporteur's max length: it gets its limits, default, explanation and reset from the catalogue. A summary may run to `length_slack` times it, like a message; a longer one is lost.
- **The conversation window becomes editable** (`prompt.conversation_max_tokens`, 6,000, from 4,000 to 100,000): it now decides how often a summary is written. Its minimum stays above the 3,000 tokens a cut keeps; at or below that, a cut would cut nothing.
- **The reply is plain text, not JSON.** Nothing is parsed, so nothing is repaired.
- **The floor waits for the summary**, one call at each cut. The alternative, letting the agents speak while it is written, would give them prompts with neither the old part nor its summary.
- **A long gap is read whole, a window at a time, oldest first.** After a lost summary, or when the Rapporteur gets its model late, more is waiting than one bounded prompt holds: each part then becomes a summary of its own, and nothing is skipped. It takes one call per window.
- **When the salon stops before the summary is done, nothing is cut.** At its cap or on a budget error, the older part stays, and the same cut is tried again after a resume.
- **After a cut, the listeners are waited for again:** the Chair may have posted while the summary was written.
- **The warning comes at the first start only**, not at each resume.
- **Its calls are counted as speaking**, on the Rapporteur. No new kind of usage.
- **Only the newest summary is kept.** The messages it was made from are all still stored.

## What the spike showed (2026-12-22)

- On throwaway code, the 16 tests of `tests/test_summarizing.py` below pass (19 runs), and each of 15 breaks of the code is caught.
- **A fresh agent built the first version of this plan and found three faults**, all fixed here and in the spike: the next summary could not cover what a lost one missed; a post by the Chair during the summary let an agent listen and speak at once; a cut at the cap dropped the older part with no summary.
- The golden test did not move. Eighteen existing tests did, all because they pin what this plan changes; each is named in its task.
- The first version announced the summary before storing it (hard rule 5). RF 1 guards that.
- Cost of one summary at the defaults, estimated and not measured: about 4,000 tokens in, 600 out, and about 900 for the guard, once per cut, about every 3,000 tokens of conversation. After the first, every call carries up to 600 tokens more.

## Review Focus

1. **Stored, then announced.** Guard: `set_summary` before the `WRITTEN` entry. Task 4.
2. **A withheld or lost summary reaches no prompt, and what it covered is read later, whole.** Guards: `check_text`'s answer; `summary_seq` moved only by a summary that is stored; the loop in `catch_up`. Task 4.
3. **The cap holds, and nothing is dropped there.** Guards: `may_start` before the call; the guard's share released when the guard is not asked; no cut when `catch_up` is False. Task 4.
4. **Nothing is read twice or missed.** Guards: both bounds on the events; `oldest_within`. Task 4.
5. **The prompt grows only at the end between cuts.** Guard: the summary kept by `refresh_stretch`. Tasks 3 and 4.
6. **A salon stopped while the summary is written begins no beat, and what the Chair posted meanwhile is heard before the next pick.** Guards: `should_stop` and `listening.wait` after the cut. Task 4.

---

### Task 1: The summary is stored with the stretch

**Files:** Modify `src/causeurs/facts/records.py`, `src/causeurs/store/salon.py`, `src/causeurs/store/migrations.py`. Test: `tests/test_store.py`, `tests/test_migrations.py`.

**Interfaces:**
- `Stretch` gains, last: `summary: str = ""` and `summary_seq: int = 0` (the last event the summary covers).
- `Salon` gains, last: `stretch_summary = TextField(default="")`, `stretch_summary_seq = IntegerField(default=0)`; `salon_facts` and `set_stretch` read and write them.
- `store/salon.py`, before `set_goal`: `set_summary(salon_id: int, text: str, upto_seq: int) -> None`, docstring `Store the running summary, and the last event it covers.` It touches those two columns only.
- Migration step 9, docstring `The Rapporteur's running summary, and the last event it covers.`: adds the two columns.

**Existing tests that change** (`tests/test_migrations.py`): the seven `migrate(db, T0) == 8` become `== 9`; in `test_a_newer_database_is_refused` the stored version 9 becomes 10 and the text says `version 10, newer than this app (9)`.

- [ ] **Step 1: Write the tests.** `test_a_stretch_keeps_its_summary` (`test_store.py`): `set_stretch` with summary `"So far"` and 12, read back equal; a new salon has `""` and 0. `test_a_summary_is_stored_alone`: `set_summary` changes the two fields and leaves the rest of the stretch. `test_step_9_adds_the_running_summary` (`test_migrations.py`): a database at version 8 with one salon row (as the step 7 test makes one) migrates to 9, the row has `""` and 0, and its other columns are unchanged.
- [ ] **Step 2: Run them.** Expected: FAIL (`Stretch` has no `summary`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Store a running summary with the stretch"`.

---

### Task 2: The settings

**Files:** Modify `src/causeurs/prompts/settings.py`, `src/causeurs/catalog/specs.py`, `src/causeurs/texts/settings.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/store/agents.py`, `src/causeurs/services/agents.py`. Test: `tests/test_catalog.py`, `tests/test_agent_service.py`.

**Interfaces:**
- `PromptSettings.summary_max_tokens: int = 600`, last. `_LIMITS`: `"prompt.summary_max_tokens": (200, 2000, True)`, and `"prompt.conversation_max_tokens": (4000, 100000, True)`.
- `SETTING_TEXTS["prompt.summary_max_tokens"]`: label `Summary length`; explanation `The most tokens the Rapporteur's running summary may take. Every call carries it once a conversation has been summed up.`
- `SETTING_TEXTS["prompt.conversation_max_tokens"]`: the label stays; the explanation becomes `Past this many tokens, the Rapporteur sums up the older part of the conversation, and the agents read the summary in its place.`
- `store/agents.py`: `set_reasoning_effort(agent_id: int, effort: ReasoningEffort) -> AgentFacts`, docstring `Store the agent's reasoning effort.`
- `services/agents.py`, after `set_built_in_model`: `set_built_in_effort(self, kind: AgentKind, text: str) -> OrderResult`, docstring `Give the built-in agent of that kind the reasoning effort, or say what is wrong.` The text is checked by `check_value("agent.reasoning_effort", text)`; its refusal is the answer. On success the toast is `BUILT_IN_EFFORT_SET = "{name} now reasons at: {effort}."`, the effort as in `EFFORT_LABELS`, lower case.

**Existing tests that change** (`tests/test_catalog.py`): `test_the_catalogue_follows_the_records` counts 200; `test_what_is_editable` gains `prompt.conversation_max_tokens` and `prompt.summary_max_tokens`.

- [ ] **Step 1: Write the tests.** `test_the_window_stays_above_what_a_cut_keeps`: the window's minimum is greater than `PromptSettings().conversation_keep_tokens`; `check_value` refuses `"3999"` and takes `"4000"`. `test_the_rapporteurs_effort`: `"low"` answers ok with `The Rapporteur now reasons at: low.` and is stored; `"huge"` is refused and changes nothing.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Add the summary's settings and the Rapporteur's reasoning effort"`.

---

### Task 3: What the Rapporteur reads, and what the agents read

**Files:** Create `src/causeurs/texts/summary.py`, `src/causeurs/prompts/summary.py`. Modify `src/causeurs/prompts/conversation.py`, `src/causeurs/prompts/builder.py`. Test: `tests/test_summary_prompt.py` (new), `tests/test_conversation.py`, `tests/test_prompt.py`.

**Interfaces:**
- `texts/summary.py`, whole:

```python
"""What the Rapporteur reads when it writes the running summary."""

SUMMARY_SYSTEM = """\
You are the Rapporteur of a salon: a conversation between several people about a subject. \
You keep the record. You take no part, and you have no opinion on the subject.

The oldest part of the conversation is about to leave the participants' view. \
Write the summary that takes its place. They will read it instead of what was said, so \
someone who reads only your summary must be able to carry on.

Keep:
- the main points, and who made them, by name;
- where people disagree, and what each side holds;
- who changed their mind, and why;
- what the Chair asked for;
- questions still open, and anything that was unclear.

You may be given your summary so far. Write one new summary that covers both: keep what \
still matters from the old one, and shorten what matters less now. Never lose a \
disagreement to save space.

Report only what was said. Do not judge, advise or add anything.
Write plain text. You may use **bold**, *italics* and lists; no headings and no emoji. \
Keep it under {max_tokens} tokens. Reply with the summary and nothing else."""
SUMMARY_SALON = "# The salon"
SUMMARY_NO_TOPIC = "No topic is set."
SUMMARY_CAST = "In the salon: {names}."
SUMMARY_SO_FAR = "# Your summary so far"
SUMMARY_NONE_YET = "You have not written a summary yet."
SUMMARY_PART = "# What leaves their view now"
SUMMARY_TURN = "Write the new summary."
SUMMARY_IN_PROMPT = "# What was said before\nThe Rapporteur's summary of the earlier conversation:"
```

- `prompts/conversation.py`, last: `oldest_within(events: Sequence[SalonEventFacts], limit: int, settings: PromptSettings) -> Sequence[SalonEventFacts]`, docstring `The oldest events that fit the limit together; at least one, if there is any.` An event's size is `estimate_tokens` of its `render_entry`, as in `jump_start`, which does not change.
- `prompts/summary.py`, docstring `The Rapporteur's request for the running summary: the old one, and what is about to go.` `SUMMARY_TEMPERATURE = 0.3`. `build_summary_request(rapporteur: AgentFacts, salon: SalonFacts, cast: Sequence[AgentFacts], events: Sequence[SalonEventFacts], settings: PromptSettings) -> ChatRequest`, two messages:
  - system: `SUMMARY_SYSTEM` with `summary_max_tokens`;
  - user, four sections with a blank line between them: `SUMMARY_SALON`, then on lines of their own the topic (`TOPIC_LINE` or `SUMMARY_NO_TOPIC`; the agents' `NO_TOPIC` tells them to pick one), the goal if any (`GOAL_LINE`) and the cast (`SUMMARY_CAST`, each agent `introduced`, joined by `", "`), all as the salon is now; `SUMMARY_SO_FAR` and the stretch's summary, or `SUMMARY_NONE_YET`; `SUMMARY_PART` and one `render_entry` line per event; `SUMMARY_TURN`.
  - The Rapporteur's model and reasoning effort; `max_tokens` is `summary_max_tokens` plus the reasoning allowance.
- `salon_section`: when the stretch has a summary, a blank line, `SUMMARY_IN_PROMPT` and the summary follow the cast's line. `builder.py`'s module docstring says `this salon as the stretch began, with the running summary`.

- [ ] **Step 1: Write the tests.**
  - `test_oldest_within`: with entries of known size, the oldest ones that fit, in order; one entry over the limit alone is still given; no events give none.
  - `test_the_summary_request`: the exact two messages for a salon with a topic, a goal, two agents, an old summary and two events; without topic, goal or old summary, `SUMMARY_NO_TOPIC` and `SUMMARY_NONE_YET`; the model, effort, temperature and `max_tokens`.
  - `test_the_salon_section_ends_with_the_summary` (`test_prompt.py`): with a summary, the system message ends with `SUMMARY_IN_PROMPT`, a line break and the summary, and is otherwise the one without a summary (RF 5).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Write the summary's prompt and give it its place in the agents'"`.

---

### Task 4: The Rapporteur writes the summary

**Files:** Create `src/causeurs/engine/summarizing.py`. Modify `src/causeurs/facts/enums.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/engine/reply.py`, `budget.py`, `guarding.py`, `recorder.py`, `salon_engine.py`. Test: `tests/test_summarizing.py` (new), `tests/fakes.py`, `tests/test_layers.py`, `tests/test_facts.py`.

**Interfaces:**
- `facts/enums.py`: `StreamKind.SUMMARY = "summary"`, last. After `StreamKind`: `SummaryStep(StrEnum)`, docstring `What became of one summary: begun, written, withheld by the guard, or failed.`, with `BEGAN`, `WRITTEN`, `WITHHELD`, `FAILED` and those words in lower case as values.
- `texts/toasts.py`: `SUMMARY_FAILED = "The Rapporteur's summary was lost. The next one covers what it missed."`; `SUMMARY_WITHHELD = "The Rapporteur's summary was withheld by a guardrail. The next one covers what it missed."`; for the log, `SUMMARY_EMPTY = "an empty reply"` and `SUMMARY_TOO_LONG = "too long"`.
- `engine/reply.py`: `TextOutcome`, a frozen record with `text: str | None` and `ReplyOutcome`'s other fields; `get_text(client: ModelClient, request: ChatRequest) -> TextOutcome`, docstring `Call the model for plain text: nothing to parse, so nothing to repair.` The text is stripped. A cut-off, an empty reply or a failed call fails as for a reply; a reply that is blank once stripped fails as `call`, with `SUMMARY_EMPTY` as its detail.
- `engine/budget.py`: `text(self, agent, request, reserved) -> TextOutcome`, counted as `UsageKind.SPEAKING`. What `reply` does after its call (release, usage, reasoning, refused reasoning, budget error) moves to one private method that both use.
- `engine/guarding.py`: `check_text(self, agent: AgentFacts, text: str, reserved: int) -> Withheld | None`, docstring `Ask the guard about a text others will read; None when it may be read.` It is the second half of `check`, which now calls it.
- `engine/recorder.py`: `summary(self, step: SummaryStep, upto_seq: int) -> None`, docstring `Note what became of a summary: an entry of the salon's own, then the screen.` An entry of kind `SUMMARY` without an agent, data `{"step": …, "upto_seq": …}`, then a `StatusUpdate` of kind `"summary"` with the same data. `settle` also notes `FAILED` when the salon's newest `SUMMARY` entry is `BEGAN`: its call is gone.
- `engine/summarizing.py`: `Summarizing(context, budget, guard)` with one public method, `async catch_up(self, start_seq: int) -> bool`, docstring `Sum up everything before that event, a window at a time, oldest first; False when the salon stopped before it was done. A lost summary leaves the rest to the next cut.`
  - Without a model for the Rapporteur: True, and nothing else happens.
  - It writes one summary after another while there are events after the stretch's `summary_seq` and before `start_seq`, each of the oldest of them that fit `conversation_max_tokens` (`oldest_within`). When all are covered: True. When one is not written, it stops: True if the salon still runs (the cut goes ahead with the old summary), False if it does not.
  - One summary, in order:
    1. The request, with the salon as it is now and everyone in its cast, snoozed ones too: they may have spoken.
    2. In a slot of speaking priority: the call and the guard's share (`Guard.part(summary_max_tokens)`) reserved together. If they do not fit, the salon has paused at its cap: not written, and no entry.
    3. `BEGAN` noted, with the last event's number, then the call. No text, or a text over `length_limit(summary_max_tokens)`: the guard's share released, and the summary is lost (`FAILED`).
    4. The guard asked, in the same slot. A category: lost, `WITHHELD`. A guard call that failed: lost, `FAILED`.
    5. Otherwise `set_summary` with the last event's number, then `WRITTEN` noted.
  - Lost: a warning in the log (`Summary lost in %s: %s`, the salon's label and why), the entry, and a warning toast, `SUMMARY_WITHHELD` or `SUMMARY_FAILED`, only while the salon still runs: a budget error has its own toast.
- `engine/salon_engine.py`: the cut leaves `run_beat` for `async _cut_if_due(self) -> bool`, docstring `Cut a conversation grown too long, its older part summed up first; False when the beat must not go on, because the salon stopped meanwhile.` When a cut is due: `catch_up`, and on False it returns False and cuts nothing; then the stretch is stored, from the salon read again (the Chair may have changed it meanwhile); then `listening.wait()`; then it returns whether the salon may go on (`should_stop`). `run_beat` returns `[]` on False. `_stretch` copies the summary and its number from the salon's present stretch.

**Existing tests that change:** `tests/test_layers.py`, `ENGINE_IMPORTS`: `"summarizing": {"budget", "ceiling", "context", "guarding"}`, and `salon_engine` gains `"summarizing"`. `tests/test_facts.py`, `test_new_enum_values`: the last six kinds, ending in `"summary"`. `tests/fakes.py`: `FakeModelClient` gains `summary_script` (like `guard_script`; by default `Summary <n>`, 100 tokens in and 20 out) and `summary_requests`; a summary request, known by its system message's first sentence, goes only there.

- [ ] **Step 1: Write the tests** in `tests/test_summarizing.py`: Sally and Tom, both picked every beat, a window of 60 and a keep of 30, the Rapporteur's model `record-model` unless said otherwise. A helper runs beats until the stretch has moved a given number of times, and fails after 30.
  - `test_written_at_the_cut_and_read_by_all`: the stretch holds `Summary 1` up to `start_seq - 1`; the next speaking request's system message ends with it; no line that request keeps was in what the Rapporteur read (RF 4); the entries are `began`, `written`.
  - `test_the_next_reads_the_old_and_only_what_is_new` (RF 4): the second request holds `Summary 1`, and its numbered lines share none with the first's.
  - `test_a_lost_summary_keeps_the_old_and_the_next_covers_the_gap` (RF 2, 3), for a failed call, a text of 5,000 characters, a blank one and a cut-off one, each after a first good summary: the old text stays with its own `summary_seq`; the last entry is `failed`; exactly one toast, a warning. After one more cut, **every** line the lost request held is in a later request, and `summary_seq` is `start_seq - 1`. Once the listeners are done, nothing stays reserved.
  - `test_a_withheld_summary_reaches_no_prompt` (RF 2): the guard withholds for `hate`; the entries are `began`, `withheld`; the text is in no agent's request.
  - `test_without_a_model_the_cut_is_as_before`: no request, no entry, no summary in the prompt, and the stretch still moves.
  - `test_a_pause_while_it_is_written` (RF 6): the Chair pauses during the call. The summary is stored, nobody speaks, and the beat's number does not rise.
  - `test_a_summary_over_the_cap_pauses_the_salon` (RF 3): the cap set 1,200 tokens above what is spent. The salon pauses for its cap, no summary call is made, and the stretch still starts at 1.
  - `test_the_stretch_takes_what_changed_while_it_was_written`: the topic set during the call is the stretch's; the call held one slot of the ceiling.
  - `test_a_long_gap_is_read_whole_a_window_at_a_time` (RF 2, 4): three cuts without a model, then one with: more than one request, which together hold every line from `#1` to the cut exactly once; the second holds `Summary 1`.
  - `test_a_gap_half_read_goes_on_at_the_next_cut` (RF 2): the same, the second call failing: the first summary is kept, and at the next cut the first request holds the very lines the failed one held.
  - `test_a_post_while_it_is_written_is_heard_before_the_pick` (RF 6): the Chair posts during the call, and each listen call takes 20 turns of the event loop. The next two agent requests are listen requests, and no agent ever has two calls in flight.
  - `test_a_new_stretch_keeps_the_summary`: `refresh_stretch` changes neither the text nor its number.
  - `test_settling_ends_a_summary_left_begun`: `BEGAN`, then `settle` twice: `began`, `failed`.
  - `test_the_summary_is_stored_before_it_is_announced` (RF 1): a hub that reads the store as `written` is published finds the text there.
  - `test_a_budget_error_pauses_the_salon` (RF 3): paused, with one toast, an error, and the stretch still starts at 1.
  - `test_the_prompt_only_grows_between_cuts` (RF 5): over two cuts, each agent's requests have exactly three different system messages.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove each Review Focus item, logged. RF 1: `WRITTEN` noted before `set_summary`. RF 2: the guard's answer ignored; the length check dropped; `catch_up` True after a loss whatever the salon's state. RF 3: `may_start` skipped; the guard's share not released; the cut made although `catch_up` is False. RF 4: each bound dropped in turn (without the lower one the loop never ends: stop it by hand); every event given in place of `oldest_within`. RF 5: the summary dropped in `_stretch`. RF 6: `_cut_if_due` always True; the wait removed.
- [ ] **Step 5: Commit** `git commit -m "Have the Rapporteur sum up what leaves the conversation"`.

---

### Task 5: What the Chair is told

**Files:** Modify `src/causeurs/services/salons.py`, `src/causeurs/services/stream_lines.py`, `src/causeurs/facts/enums.py`, `src/causeurs/texts/stream.py`, `src/causeurs/texts/toasts.py`. Test: `tests/test_summary_services.py` (new), `tests/test_services.py`, `tests/test_live.py`, `tests/test_stream_lines.py`.

**Interfaces:**
- `SalonService.start`: a salon that has had no beat yet, with no model for the Rapporteur, starts and answers `OrderResult(True, …, warning=True)` with `SALON_RUNNING_NO_SUMMARY = "{label} is running. The Rapporteur has no model, so a long conversation gets no summary."`
- `SalonService.summarizing(self, salon_id: int) -> bool`, docstring `Whether the Rapporteur is writing the running summary now.`: the newest `SUMMARY` entry is `BEGAN`.
- The summary itself needs no function: it is `summary(salon_id).salon.stretch.summary`.
- `LineKey`, last: `SUMMARIZED = "summarized"`, `SUMMARY_WITHHELD = "summary_withheld"`, `SUMMARY_LOST = "summary_lost"`. Lines, in the group `STATUS`: `The Rapporteur summed up the earlier conversation.`, `The Rapporteur's summary was withheld by a guardrail.`, `The Rapporteur's summary was lost.` `BEGAN` makes no line.

**Existing tests that change:** `tests/test_services.py`, `test_a_salon_runs_until_paused` and `test_an_engine_error_pauses_the_salon`: the start answers with the warning. `tests/test_live.py`, `test_the_moves_change_the_salon_and_answer_with_the_parts`: the first toast is `Rivers is running. The Rapporteur has no model, so a long conversation gets no summary.` `tests/test_stream_lines.py`: `_build_cases` gains the three keys.

- [ ] **Step 1: Write the tests.** `test_a_first_start_without_a_rapporteur_warns_once`: the first start warns, the next does not, both are ok. `test_a_first_start_with_a_rapporteur_does_not_warn`. `test_the_lines_and_whether_it_writes_now`: `summarizing` is False, True after `BEGAN`, False after `WRITTEN`; `stream` gives the three lines and none for `BEGAN`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Tell the Chair about the summary"`.

Then post the note `Phase 5a: built` on the note board, with the branch's head and the check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

- **Settings, the Rapporteur:** its reasoning effort beside its model (`set_built_in_effort`), and the model's explanation, which says today that it writes nothing. *Summary length* and *Conversation window* appear under the lengths by themselves.
- **The typing line** shows the Rapporteur while `summarizing`, from the hub's `summary` updates; a page opened meanwhile shows it too.
- **The dashboard:** the summary, rendered like a message, and a plain line while there is none. The three new lines need icons in `LINE_ICONS`; until then the dashboard cannot draw them.
- **A start that warns** shows a warning toast. The Rapporteur's token updates name an agent with no seat: the page must take them.
- Browser checks at phone and desktop widths in both themes. Docs: the style guide, the roadmap's *Now*.
- **On the host (the owner):** the container on the real database (migration step 9); a model for the Rapporteur; the conversation window at 4,000; a salon run past its first cut, or a long text posted to bring it on. Look at: whether the summary is fair to each side, whether the agents still know what was said before it, its tokens and seconds, and how long the floor waited.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*
