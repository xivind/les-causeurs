# Phase 5b: Memory and Change — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First check that your copy of `main` is at the commit the start note on the note board names, then create the branch: `git fetch origin`, then `git switch --no-track -c phase-5b-memory-and-change origin/main`. Do Tasks 1 to 7 in order, one commit each. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit adds this file too. Report the check's exit code (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. Everything under *The screens* is the reviewer's.

**Goal:** An agent takes notes it brings to its next salon, tidies them when they outgrow their size, and can change its views and its temperament. What the user wrote is never lost.

**Architecture:** Two new actions (`notes`, `change`) write through the evolution log's owner. Whether a change is allowed, and what is new to an agent's prompt, are pure rules (`rules/evolution.py`). The running engine holds one number per agent, the log's newest record when it woke; from it the prompt's sections are kept as they were, and what is new goes near the end. A new engine part, `tidying`, makes the one extra call.

**Tech Stack:** Python 3.11, asyncio, Peewee, pytest. No new dependency. One migration step.

**Spec:** `docs/superpowers/specs/2026-12-26-memory-and-change-design.md` (read it whole first); the architecture (principles 2, 4 to 7; decisions 4, 6, 7, 14 to 17); `CLAUDE.md`.

## Global Constraints

- `./causeurs.sh check` passes before every commit. No new dependency. The schema version goes from 11 to 12 in Task 2 and stays there.
- No test calls a real model. The layers and the engine's imports are as `tests/test_layers.py` holds them; the one new engine module and its imports are in Task 6.
- **The golden test does not change.** If `tests/test_floor_golden.py` moves, stop.
- **The prompt grows only at its end** between two moments that bring it up to date (Task 4 names them). `tests/test_prompt_growth.py` must pass as it stands.
- Every number is a setting or a named constant. Exact texts and docstrings given here are exact. Every new text is in `texts/`, except an action's own, which is in the action's module.
- **Nothing old stays beside the new** (the spec's list). No default takes the place of an author or a reason; no code asks whether an agent is from before this phase.
- **Existing tests change only where a task names them.** Any other failing test: stop and log it.
- **Review Focus tests are proven by breaking the code they guard,** logged as "RF n: fails with … removed".
- In `web/`, `templates/` and `static/` only the lines given here change, word for word. They are the reviewer's, tried in the spike; they are here because tests demand that every setting, field, state and line is shown.

## The reviewer's calls (the owner may veto)

The spec's own calls are approved, and the role is the user's alone (owner, 2026-12-27). These came with the plan:

- **Tidying, and an edit by the user, bring that agent's prompt up to date at once.** Its memory section changes anyway, so its cache breaks there whatever we do.
- **A line is given up by its text, not by a number.** Case, spacing and a leading dash do not count. A line that does not match is refused, and the agent is told.
- **The two switches have a default in the global settings,** like the rest of Tech: that is what gives them *Reset to default*.
- **An agent's own lines in the Salon stream show only in the salon where it noted or changed something.** The evolution log has them all.
- **An agent that dozed off with its note tidies in its sleep:** the Side bar goes on saying *Dozing*, so an order of the Chair's meanwhile (give floor, wake) works as always.
- **The reason for a change has a limit too,** the *View length*: it stands in the agent's prompt for as long as the change does.
- **One known and harmless case:** the log's ids can be used again after an agent is deleted. A note may then stand in its section at once instead of near the end; the cache breaks once and nothing is lost.

## What the spike showed (2026-12-27)

- Throwaway code holds the rules, the storage, the two actions, what the agent reads and the tidying. Not in it: the mark, the log's pages, the stream lines, and the final texts other than those of Task 5's two actions. No real model was asked.
- Its own tests pass: the prompt grows only at its end while notes and changes come in; an edit by the user wins over a tidying in flight; a failed tidying waits for the next note and leaves nothing reserved.
- **The existing tests pass against it, the golden test unmoved,** apart from those the tasks below name. The changes named for Tasks 1 to 5 were tried there, except where a task gives an exact list.
- **It crashed where an agent was read before the user edited it:** an outburst waits for its slot with the agent it was given. So `prompt_input` reads the agent again (Task 4).
- **A fresh reader checked the plan against the code, twice.** It found eleven points and then six, all settled here; the worst was that saving one of the new settings broke the app (Task 1, `catalog/values.py`).
- The guides and shape lines of Task 5 were tried word for word. `test_the_cap_is_checked_before_every_call` leaves room for only about 75 more tokens: do not lengthen them.
- An agent whose fields differ from its log cannot be explained, and that is an error, not a case to handle: a test that wants a trait makes the agent with it.

## Review Focus

1. **The user's words are never overwritten.** An agent sends `"field": "knowledge"`, or edits a line of the user's positions: the first is refused, the second leaves the user's text readable and restorable. Guards: `OWN_FIELDS`; `yours`. Tasks 1, 5 and 7.
2. **An edit by the user while the agent tidies wins.** Guard: the comparison in `tidy_notes`. Tasks 2 and 6.
3. **The prompt's start holds still while notes and changes come in, and nothing is read twice or missed.** Guards: `before_news`; `news`. Tasks 1 and 4.
4. **The notes stay bounded whatever a model does.** Guards: the limit in `Recorder.note`; the size check after tidying. Tasks 5 and 6.
5. **Nothing an agent changes reaches the salon unchecked, and nothing changes without a message that is shown.** Guards: the change in the guard's text; no change without a message. Task 5.
6. **An agent at its cap, a paused salon or a dozing agent is left as it was by a tidying, and an order given meanwhile holds.** Guards: `at_cap` and `may_start` before the call; a dozing agent's state not touched. Task 6.

---

### Task 1: The rules of change

Pure functions and settings. Nothing uses them yet.

**Files:** Create `src/causeurs/rules/evolution.py`, `tests/test_evolution_rules.py`. Modify `src/causeurs/facts/enums.py`, `src/causeurs/facts/records.py`, `src/causeurs/catalog/records.py`, `src/causeurs/catalog/specs.py`, `src/causeurs/catalog/values.py`, `src/causeurs/catalog/blueprint.py`, `src/causeurs/texts/settings.py`, `src/causeurs/web/agents.py` (the import of `TRAITS`), `src/causeurs/web/settings.py`. Test also: `tests/test_catalog.py`.

**Interfaces:**
- `facts/enums.py`: `ChangeKind` gains, last, `NOTED = "noted"` and `TIDIED = "tidied"`. After `ChangeAuthor`: `ChangeRefusal(StrEnum)`, docstring `Why the app refuses a change an agent asks for.`, with `UNKNOWN_FIELD`, `NO_REASON`, `NO_MESSAGE`, `NO_SUCH_LINE`, `NOTHING_NEW`, `TOO_LONG`, `NOT_A_NUMBER`, `TOO_FAR_AT_ONCE`, `OUT_OF_REACH`, `TOO_SOON`, each with its name in lower case as its value.
- `facts/records.py`:
  - `TRAITS` moves here from `catalog/blueprint.py`, after `TRAIT_SCALE`; every import follows it. After it: `NOTE_FIELDS = ("memory_notes", "knowledge_notes")`.
  - `AgentFacts` gains, last: `takes_notes: bool = True`, `changes_itself: bool = True`, `memory: str = ""` (the user's part), `memory_notes: str = ""`, `knowledge_notes: str = ""` (the agent's).
  - `FieldChange.before` becomes `FieldValue | None`: a note has none.
  - `ChangeFacts` gains, last: `moved_by_seq: int | None = None`, `moved_by: str = ""`.
  - Three frozen records after `ChangeFacts`: `Stamp(author: ChangeAuthor, now: datetime, salon_id: int | None)`, docstring `Who made a change, when, and from which salon.`; `Cause(reason: str, moved_by_seq: int | None = None, moved_by: str = "")`, docstring `Why an agent changed itself: its reason, and for a view the message that moved it.`; `SelfChange(field: str, yours: FieldValue, now: FieldValue, cause: Cause)`, docstring `A field the agent holds otherwise than the user wrote it, and what moved it last.`
- `rules/evolution.py`:
  - `LINE_VIEWS = ("positions", "assumptions")`, `VIEWS = ("positions", "motivation", "assumptions")`, `OWN_FIELDS = (*VIEWS, *TRAITS)`.
  - `EvolutionSettings`, frozen: `memory_max_tokens: int = 600`, `tidied_share: float = 0.67`, `view_max_tokens: int = 300`, `trait_step: int = 1`, `trait_rest: int = 10`, `trait_reach: int = 3`.
  - `Wish(field: str, old: str, new: str, reason: str)`, frozen; `""` where the agent gave nothing.
  - `Standing(now: FieldValue, yours: FieldValue, moved: bool, messages_since: int | None)`, frozen: the field as it is, as the user last wrote it, whether a message by someone else was named, and how many messages the agent has written since its last trait change (None: it has made none).
  - `judge(wish: Wish, standing: Standing, settings: EvolutionSettings) -> FieldChange | ChangeRefusal`. In this order:
    1. A field outside `OWN_FIELDS`: `UNKNOWN_FIELD`. No reason: `NO_REASON`. Not `fits`: `TOO_LONG`.
    2. **A trait.** `new` not a whole number: `NOT_A_NUMBER`. The same number: `NOTHING_NEW`. `messages_since` below `trait_rest`: `TOO_SOON`. Further than `trait_step` from now: `TOO_FAR_AT_ONCE`. Outside 0 to `TRAIT_SCALE`, or further than `trait_reach` from yours without coming nearer to it than now: `OUT_OF_REACH`.
    3. **A view.** Not `moved`: `NO_MESSAGE`. For a line view the new text is the old one with one line revised (`old` and `new`), let go (`old` alone) or added at the end (`new` alone); every other line stays character for character. `old` matches a line when both are equal without a leading `- `, with runs of white space as one space and case folded; no match: `NO_SUCH_LINE`. A new line is written on one line, with `- ` in front when the line it replaces has it, or, for an added one, when any line has it. An added line that is already there, or `old` and `new` both empty: `NOTHING_NEW`. Motivation takes `new` whole; an empty one: `NOTHING_NEW`. (Its new text must fit whatever the present one's length, by step 1.) A text equal to the present one: `NOTHING_NEW`. A text over `view_max_tokens` (`estimate_tokens`) that is not shorter than the present one: `TOO_LONG`.
  - `fits(new: str, reason: str, settings: EvolutionSettings) -> bool`, docstring `Whether what the agent wrote for a change is short enough to be read at all.`: neither is over `view_max_tokens`.
  - `value_of(agent: AgentFacts, field: str) -> FieldValue`: a field of its profile, or one of `NOTE_FIELDS`.
  - `with_note(notes: str, note: str) -> str`, docstring `The notes with one more, on a line of its own.`: `- `, then the note with its white space folded.
  - `yours(records: Sequence[ChangeFacts], field: str) -> FieldValue`, docstring `What the user last wrote in that field; records newest first.`: the newest record by the user that is a creation or a reset (its snapshot) or a change of that field (its `after`).
  - `self_changes(agent: AgentFacts, records: Sequence[ChangeFacts]) -> tuple[SelfChange, ...]`, docstring `The fields the agent holds otherwise than the user wrote them; records newest first.`, in the order of `OWN_FIELDS`; the cause is that of the agent's newest change of the field.
  - `news(records: Sequence[ChangeFacts], woke_id: int) -> tuple[ChangeFacts, ...]`, docstring `What the agent noted and changed since it woke, oldest first. An edit by the user and a tidying bring its sections up to date, so nothing before one is new.` Records come newest first; reading stops at one with an id of `woke_id` or lower, one by the user, or a `TIDIED` one.
  - `before_news(agent: AgentFacts, fresh: Sequence[ChangeFacts]) -> AgentFacts`, docstring `The agent as it stood before what is new, so that its sections stay as they were.` It undoes `fresh` from the newest back: a `NOTED` record's line leaves the end of its field, a `CHANGED` one's field takes its `before`.
- `Tuning` gains `evolution: EvolutionSettings`, after `engagement`; `CATALOG` gains `_record_specs("evolution", EvolutionSettings())` after the engagement settings. `_LIMITS`: `"evolution.memory_max_tokens": (200, 2000, True)`, `"evolution.tidied_share": (0.3, 0.9, False)`, `"evolution.view_max_tokens": (100, 1000, True)`, `"evolution.trait_step": (1, 5, True)`, `"evolution.trait_rest": (0, 100, True)`, `"evolution.trait_reach": (1, 10, True)`.
- `_apply` in `catalog/values.py` gains a branch for `evolution`, after `engagement`. Without it a saved value of these settings is taken for a mode's, and every reading of the settings fails.
- `SETTING_TEXTS`, after the engagement settings:
  - `evolution.memory_max_tokens`: `Memory size`; `How many tokens an agent's own notes may take, on memory and on knowledge together. Past it, the agent tidies them, in a call of its own. Every call it makes carries them.`
  - `evolution.tidied_share`: `Tidied size`; `How much of the memory size an agent is asked to fill when it tidies its notes, so that the next note does not set off another tidying.`
  - `evolution.view_max_tokens`: `View length`; `How many tokens an agent's positions, motivation or assumptions may each grow to by its own changes. The reason it gives for a change may be as long.`
  - `evolution.trait_step`: `Trait step`; `How far an agent may move one of its traits in one change.`
  - `evolution.trait_rest`: `Messages between trait changes`; `How many of its own messages an agent lets pass after changing a trait, before it may change one again.`
  - `evolution.trait_reach`: `Trait reach`; `How far an agent may move a trait from the number you gave it. At 10 there is no limit.`

**The settings page** (exact lines): in `web/settings.py` the `"agents"` entry becomes

```python
        "agents": [
            Panel(texts.MODEL_DEFAULTS, _rows(having("agent."))),
            Panel(texts.MEMORY_AND_CHANGE, _rows(having("evolution."))),
        ],
```

and `texts/settings.py` gains `MEMORY_AND_CHANGE = "Memory and change"` after `MODEL_DEFAULTS`.

**Existing tests that change** (`tests/test_catalog.py`): `test_the_catalogue_follows_the_records` gains the `evolution.` fields after the engagement ones, and its count goes from 201 to 207; `test_what_is_editable` gains the five that can be edited; `test_overrides_reach_every_group` gains `evolution.trait_step` at 2.

- [ ] **Step 1: Write the tests** in `tests/test_evolution_rules.py`.
  - `test_a_trait_moves_within_its_limits`, with the defaults and yours 5: from 5 to 6 is `FieldChange("politeness", 5, 6)`; 5 to 7 `TOO_FAR_AT_ONCE`; 8 to 9 `OUT_OF_REACH`; 8 to 7 allowed; 5 to 6 with 9 messages since `TOO_SOON`, with 10 allowed; `"six"` `NOT_A_NUMBER`; 5 to 5 `NOTHING_NEW`. With yours 10: 10 to 11 `OUT_OF_REACH`.
  - `test_a_trait_out_of_reach_may_only_come_back`: now 9, yours 5: 8 allowed, 10 refused. With a step of 5: 4 allowed.
  - `test_one_line_changes_and_the_rest_stays`, on `"- Definitions come first.\n- Use matters."`: `definitions  come first.` revised to `Use comes first.` gives `"- Use comes first.\n- Use matters."`; `- Use matters.` let go; `New.` added as `- New.`; a text without dashes gets none; a line with odd spacing that is not the one changed keeps it.
  - `test_a_view_is_refused`: one case for each of `UNKNOWN_FIELD` (`knowledge`, `memory`, `name`, `role`: RF 1), `NO_REASON`, `NO_MESSAGE`, `NO_SUCH_LINE`, `NOTHING_NEW` (a line already there; an empty motivation), `TOO_LONG` (1,300 characters added; a reason of 1,300 characters, for a view and for a trait).
  - `test_a_text_over_its_length_may_only_shrink`: a text of 1,600 characters, 800 to a line, takes a shorter line and refuses a longer one.
  - `test_yours_is_the_users_last_word` (RF 1): a creation, a change by the agent, one by the user, one by the agent: the user's. After a reset: the snapshot's.
  - `test_what_is_new_stops_at_a_user_or_a_tidying` and `test_before_news_undoes_what_is_new` (RF 3): two notes in one field, one in the other, a trait changed twice: `before_news` gives the agent as it was; with a user's record in between, only what came after it is new.
  - `tests/test_catalog.py`: the limits, as the other settings have them; `test_every_setting_reaches_the_tuning`: for each spec of the `CATALOG`, `tuning_from` with its default does not raise.
- [ ] **Step 2: Run them.** Expected: FAIL (no `rules/evolution.py`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove, logged: RF 1: `knowledge` let into `OWN_FIELDS`. RF 3: `news` that does not stop at the user's record. Also: the reach without "coming nearer"; the wait with `<=`.
- [ ] **Step 5: Commit** `git commit -m "Settle how an agent may change, as rules"`.

---

### Task 2: Notes, switches and causes are stored

**Files:** Modify `src/causeurs/store/agents.py`, `src/causeurs/store/evolution.py`, `src/causeurs/store/migrations.py`, `src/causeurs/facts/records.py`, `src/causeurs/catalog/records.py`, `src/causeurs/catalog/specs.py`, `src/causeurs/catalog/blueprint.py`, `src/causeurs/texts/agents.py`, `src/causeurs/texts/settings.py`, `src/causeurs/services/agents.py`, `src/causeurs/services/model_check.py`, `src/causeurs/web/agents.py`, `src/causeurs/web/templates/builder.html`. Test: `tests/test_evolution.py`, `tests/test_migrations.py`, `tests/test_blueprint.py`.

**Interfaces:**
- `Agent` gains, last and in this order: `takes_notes = BooleanField(default=True)`, `changes_itself = BooleanField(default=True)`, `memory`, `memory_notes`, `knowledge_notes`, each a `TextField(default="")`. `AgentChange` gains, last: `moved_by_seq = IntegerField(null=True)`, `moved_by = CharField(default="")`. The facts read them.
- `Blueprint` gains, last, without a default: `takes_notes: bool`, `changes_itself: bool`. They are in `BLUEPRINT_FIELDS` after `token_cap`, in `_SETTING_FIELDS`, and in every function that makes or reads a blueprint. The memory and the notes are **not** in it: a reset leaves them to its own rule, and a duplicate has none.
- `AgentTech` gains, last: `takes_notes: bool = True`, `changes_itself: bool = True`; `_LIMITS`, after `agent.token_cap`: both `(None, None, True)`. `SETTING_TEXTS`: `agent.takes_notes`: `Take notes`; `Whether an agent notes what it wants to keep, and reads its notes in every salon.` `agent.changes_itself`: `Change itself`; `Whether an agent may change its own views and temperament when it speaks.`
- `FIELD_LABELS` gains, last: `takes_notes` `Take notes`, `changes_itself` `Change itself`, `memory` `Memory`, `memory_notes` `Memory notes`, `knowledge_notes` `Knowledge notes`.
- `store/evolution.py`. Every write takes a `Stamp`; `_Stamp` goes, and so do the fixed author and the empty reason in `_record`.
  - `add_agent(blueprint: Blueprint, stamp: Stamp) -> AgentFacts`.
  - `change_agent(agent_id: int, changes: Sequence[FieldChange], stamp: Stamp, cause: Cause | None = None) -> AgentFacts`, in place of `update_agent`, docstring `Store the changed fields and one CHANGED record for each, in one transaction.` It writes the columns the changes name and no others.
  - `add_note(agent_id: int, field: str, note: str, stamp: Stamp) -> AgentFacts`, docstring `Store one more note in that field, and a NOTED record of it alone, in one transaction.` The record's `before` is None and its `after` the note, white space folded.
  - `tidy_notes(agent_id: int, changes: Sequence[FieldChange], stamp: Stamp) -> bool`, docstring `Store the tidied notes and a TIDIED record for each that changed; False, and nothing stored, when a field no longer holds what the agent read.` It compares inside the transaction.
  - `reset_agent(agent_id: int, blueprint: Blueprint, cleared: Sequence[FieldChange], stamp: Stamp) -> AgentFacts`, docstring `Store the blueprint, clear the notes given, and record both, in one transaction.` The cleared notes get CHANGED records, then comes the RESET one.
  - `last_change_id() -> int`, docstring `The newest record's id, 0 when there is none.`
  - `changes_after(agent_id: int, change_id: int) -> list[ChangeFacts]`, docstring `The agent's records newer than that one, newest first.`
  - `standing_changes(agent_id: int) -> list[ChangeFacts]`, docstring `The records that say how the agent stands: its creation, its resets and its changed fields, newest first.` No notes and no tidyings, whose texts are long and not needed.
- Migration step 12, docstring `The user's part of an agent's memory, its own notes, its two switches, and what moved it.`: the seven columns, in the order of the tables. **It also adds both switches, on, to the snapshot of every `created` and `reset` record:** a reset reads the first one, and no code may ask whether they are there.
- `services/agents.py` gets `_stamp(self, salon_id: int | None) -> Stamp`, the user's, and uses it for every write.

**The agent's page** (exact lines). In `web/agents.py`, `_text` gets the docstring `A field's value as the form writes it: no thousands separators, floats short, a switch as on or off.` (wrapped at the line length) and begins with

```python
    if isinstance(value, bool):
        return "on" if value else "off"
```

In `web/templates/builder.html`, after the `</div>` that closes `<div class="tech-grid">`:

```html
        {% for name in ["takes_notes", "changes_itself"] %}
        <div{{ saves() }}>
          <input type="hidden" name="{{ name }}" value="off">
          <label class="switch-row"><span class="body">{{ labels[name] }}</span><span class="switch"><input id="f-{{ name }}" type="checkbox" role="switch" name="{{ name }}" value="on"{% if values[name] == "on" %} checked{% endif %}{{ invalid(name) }}><span></span></span></label>
          {{ field_error(name) }}
        </div>
        {% endfor %}
```

**Existing tests that change:**
- `tests/test_migrations.py`: `test_a_newer_database_is_refused` stores 13 and reads `version 13, newer than this app (12)`; the last step's test ends at 12; the snapshot in `test_step_5_gives_members_a_hue_and_a_first_record` gains both switches, true.
- Every `Blueprint(…)` in `tests/test_evolution.py`, `test_blueprint.py`, `test_stream_rows.py` and `test_agent_service.py` (also the `HANA.__class__(…)` there) gains both switches, on.
- `tests/test_evolution.py`, `test_stream_rows.py` and `test_salon_stream.py` call `change_agent` in place of `update_agent`, and give a `Stamp`.
- `test_the_values_follow_the_fields`: `FIELD_LABELS` is the blueprint's fields and then the three memory fields.
- `tests/test_catalog.py`: the count goes to 209, and `test_what_is_editable` gains `agent.takes_notes` and `agent.changes_itself`.

- [ ] **Step 1: Write the tests.**
  - `test_a_change_writes_only_its_own_fields`: a trait and a view changed by the agent with a cause; the other columns stay, and the two records carry the author, the salon, the reason and what moved it.
  - `test_a_note_is_a_record_of_its_own`: two notes; the field holds both lines, each record its own note and no `before`.
  - `test_a_tidying_keeps_the_text_before`; `test_an_edit_while_it_tidies_wins` (RF 2): with the field changed since, `tidy_notes` is False, and neither field nor log changes, the other field's text included.
  - `test_a_reset_clears_what_it_is_given`: the log holds the cleared text; the fields and the RESET record are as before.
  - `test_step_12_gives_every_agent_its_notes_and_switches`: a database at version 11, with a created and a reset record, migrates to 12; both switches on, three empty texts; both snapshots have the switches and are otherwise unchanged; `first_blueprint` reads the first.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove, logged: RF 2: the comparison removed. Also: the snapshots left as they were.
- [ ] **Step 5: Commit** `git commit -m "Store an agent's notes, its switches and what moved it"`.

---

### Task 3: An action has a switch and a guide

**Files:** Modify `src/causeurs/facts/actions.py`, `src/causeurs/actions/__init__.py`, `src/causeurs/prompts/builder.py`, `src/causeurs/engine/context.py`, `src/causeurs/engine/speaking.py`, `src/causeurs/engine/listening.py`, `src/causeurs/services/model_check.py`. Test: `tests/test_actions.py`, `tests/test_prompt.py`.

**Interfaces:**
- `ActionSpec` gains, last: `switch: str = ""` (the `AgentFacts` field that turns the action off; empty: always on) and `guide: str = ""` (its section of the prompt).
- `actions/__init__.py`: `specs_for(agent: AgentFacts) -> tuple[ActionSpec, ...]`, docstring `The specs of the actions the agent may use: those its Tech has not switched off.` It takes the place of `SPECS`, which goes. `apply_reply` skips an action the agent has switched off, whatever the reply says.
- `prompts/builder.py`: `PromptInput` gains `trait_step: int`, after `glasl_ceiling` and without a default. `_system` puts each spec's guide after `LISTEN_GUIDE`, in the order of the actions, with `{trait_step}` filled in. `EngineOptions` gains `evolution: EvolutionSettings`, from the tuning, with the defaults as its default like its other groups; `SalonContext.prompt_input` gives the step from there, and `model_check` from the tuning.

**Existing tests that change** (`tests/test_prompt.py`): `SPECS` becomes a constant of the test's own, the specs of `ACTIONS`; `prompt_for` gives `trait_step=1`.

- [ ] **Step 1: Write the tests.** `test_a_switched_off_action_leaves_the_prompt_and_the_reply`: with a stand-in action whose switch is `takes_notes`, an agent with it off has neither its shape lines nor its guide, and its field in a reply is not applied; with it on, all three. `test_the_guides_follow_the_listening_guide`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0.
- [ ] **Step 5: Commit** `git commit -m "Give an action a switch and a guide of its own"`.

---

### Task 4: What the agent reads

**Files:** Create `src/causeurs/texts/evolution.py`. Modify `src/causeurs/prompts/builder.py`, `src/causeurs/engine/context.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/facts/enums.py`. Test: `tests/test_prompt.py`, `tests/test_memory_in_prompts.py` (new).

**Interfaces:**
- `StreamKind` gains, last: `CHANGE_REFUSED = "change_refused"`; its data is `{"why": …, "after_seq": …}`.
- `texts/evolution.py`, docstring `What an agent reads about its notes and its changes, and what the screens say of them.`:
  - `KNOWLEDGE_NOTES_HEADER = "# What you have noted about the subjects"`
  - `MEMORY_HEADER = "# What you remember"`, `MEMORY_NOTES_HEADER = "# What you have noted from your salons"`
  - `NOTHING_HELD = "Nothing now."`, `CAME_WITH_NOTHING = "nothing"`
  - `VIEW_HISTORY = "You came in holding:\n{yours}\n{who} moved you to what stands above. Your reason: {reason}"`
  - `TRAIT_HISTORY = " You came in at {yours}. Your reason: {reason}"`
  - `NEW_MEMORY_NOTE = "You have noted, to remember: {note}"`, `NEW_KNOWLEDGE_NOTE = "You have noted, about the subject: {note}"`
  - `NEW_VIEW = "You have changed your {field}. This now holds, in place of what stands above:\n{now}"`
  - `NEW_TRAIT = "You have changed your {field}: it is now {now}. {text}"`, the text that of the trait's level (`TRAIT_TEXTS`)
  - `CHANGE_NOT_MADE = "The change you asked for was not made: {why} You are as you were."`
  - `REFUSALS: Mapping[ChangeRefusal, str]`: `UNKNOWN_FIELD` `you can change only your positions, motivation, assumptions and temperament.`; `NO_REASON` `you gave no reason.`; `NO_MESSAGE` `you did not name, by its number, a message by someone else that moved you.`; `NO_SUCH_LINE` `the line you give up is not among yours.`; `NOTHING_NEW` `it would have changed nothing.`; `TOO_LONG` `that text, or your reason, would have been too long.`; `NOT_A_NUMBER` `a trait needs a whole number.`; `TOO_FAR_AT_ONCE` `a trait moves only a little at a time.`; `OUT_OF_REACH` `that is further than you can go from who you are.`; `TOO_SOON` `it is too soon after your last change of temperament.`
- `PromptInput` gains, last: `history: tuple[SelfChange, ...] = ()`, `news: tuple[ChangeFacts, ...] = ()`, `refused: ChangeRefusal | None = None`.
- **The sections.** The knowledge section is the user's text under `KNOWLEDGE_HEADER`, then the notes under theirs; either may be missing. A new `memory_section(agent)` follows it, before the salon: the user's part under `MEMORY_HEADER`, then the notes under `MEMORY_NOTES_HEADER`; either may be missing, and it is None when both are. A changed view's history stands at the end of its own section, a changed trait's at the end of its line. A view the agent has let go of entirely keeps its section, with `NOTHING_HELD`, for as long as it has a history. The docstring at the top of the module says so.
- **What is new** stands first in the ending of all three requests (speaking, listening, outburst), oldest first, one entry each. A refused change follows it when the agent speaks (a turn or an outburst), not when it listens. A field changed twice shows only its newest value.
- `SalonContext`:
  - It holds the log's newest record id as the salon's prompts were last brought up to date, and one for each agent invited or woken since.
  - `bring_up_to_date(self) -> None`, docstring `From here on every agent reads what was noted and changed in its own sections.` Called when the context is made (a start or a resume is a new engine) and right after `_cut_if_due` stores the new stretch.
  - `woke(self, agent_id: int) -> None`, docstring `From here on that agent reads what it noted and changed in its own sections.` `SalonEngine.apply` calls it after an `Invite` or a `Wake` that was done.
  - `prompt_input` gives the agent as `before_news` leaves it, its `news`, its `history` (`self_changes` of that agent and the records that are not new), and a refusal until the agent has written a message after it, as `Guard.note` does for a withheld one. The other agents are read as today: what they see of each other, name and role, no agent can change.
  - **`prompt_input` reads the agent from the store itself.** The one it is given may be older than the log: an outburst waits for its slot, and the user may edit the agent meanwhile.
  - Only the prompt sees the agent as it was. The rules (who speaks, who wakes, who dozes) read the agent as it is.

**Existing tests that change:**
- `tests/factories.py`: `make_agent` also stores the agent's creation record (by the user, at `T0`, with its blueprint as the snapshot) when its kind is *member*, as the app does. So `test_deleting_a_salon_removes_everything_of_it` (`test_store.py`) finds two records: `[None, None]`.
- `tests/test_listening.py`: `make_dozer` goes; its agents are made with `curiosity=0`.
- `test_new_enum_values` (`test_facts.py`): the list becomes the last seven, with `change_refused` at its end.

- [ ] **Step 1: Write the tests.** In `tests/test_prompt.py`: the two parts of knowledge and of memory, each missing in turn; each kind of history; a view let go of; each kind of news in all three endings; each refusal's sentence, in both speaking endings and not in the listening one. In `tests/test_memory_in_prompts.py`, with the engine:
  - `test_the_start_holds_still_while_notes_and_changes_come` (RF 3): over seven beats, with notes, a changed trait and a changed motivation by one agent, every request of every agent has the system message of the one before, and its conversation starts with the one before's. The agent's last ending holds each of them exactly once, and its system message none.
  - `test_a_cut_moves_them_up` (RF 3), and the same for a new engine, for a snooze and a wake: the system message holds the notes and the history, the ending no longer does.
  - `test_an_edit_by_the_user_is_read_at_the_next_call`: the agent notes; the user rewrites the note; the next request has the new text in its section and the old one nowhere.
  - `test_an_agent_read_before_an_edit_is_read_again`: `prompt_input`, given the facts from before a user's edit, returns the agent as edited.
  - `test_a_change_counts_at_once`: after a change of intensity, the director's next view has the new number.
  - `test_a_refused_change_is_told_once`: in the next speaking request, and not after the agent has written again.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove, logged: RF 3: `before_news` skipped; the cut without `bring_up_to_date`; the wake without `woke`; the agent not read again.
- [ ] **Step 5: Commit** `git commit -m "Let an agent read its memory, its notes and how it has changed"`.

---

### Task 5: The agent notes, and changes itself

**Files:** Create `src/causeurs/actions/notes.py`, `src/causeurs/actions/change.py`. Modify `src/causeurs/prompts/reply.py`, `src/causeurs/actions/base.py`, `src/causeurs/actions/__init__.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/context.py`, `src/causeurs/engine/guarding.py`, `src/causeurs/engine/speaking.py`, `src/causeurs/store/salon.py`, `src/causeurs/texts/guard.py`, `src/causeurs/texts/toasts.py`. Test: `tests/test_reply.py`, `tests/test_changing.py` (new), `tests/test_guard.py`.

**Interfaces:**
- `prompts/reply.py`: `ChangeItem` with `field: str` (case folded), `old: str`, `new: str`, `reason: str` (null is `""`; a number becomes its text; stripped) and `moved_by: int | None`. `Reply` gains `memory_note: str | None`, `knowledge_note: str | None` (blank is None, as for the message) and `change: ChangeItem | None`.
- `actions/notes.py`, for speaking and listening, switch `takes_notes`. Shape lines: `  "memory_note": "what you want to remember from this salon, in a sentence or two, or null"` and `  "knowledge_note": "what you have learned about the subject, in a sentence or two, or null"`. Guide:

  ```
  # Your notes
  When something strikes you as worth keeping, note it at once. Most messages are not worth a note. Ask yourself: would it make sense to someone who was not there? If it would, it is a knowledge_note. If not, it is a memory_note: what happened, who said it, what you made of it. You will read your notes in other salons, so name the people and the subject. No one else ever sees them.
  ```
- `actions/change.py`, for speaking only, switch `changes_itself`, after `notes` in `ACTIONS`. Shape line: `  "change": null, which is nearly always right, or {"field": "positions", "old": "the line you give up", "new": "what you hold instead", "moved_by": 12, "reason": "why, in a sentence"}`. Guide:

  ```
  # Changing yourself
  You may change, as people do, but seldom: one thing at a time, when you speak, and with a reason. The field is positions, motivation, assumptions, politeness, intensity, verbosity, curiosity or contrarianism.
  - Your positions, motivation and assumptions change when someone's argument moves you. Give that message's number in moved_by. That others agree is no argument, and holding on to a view is as honourable as conceding it.
  - Your temperament changes through what you have been through. Leave moved_by null, and give the new number in new, at most {trait_step} away from the present one.
  In positions and assumptions you change one line. Give the line as it stands in old, and the new one in new. Leave new null to let a line go, or old null to add one. For motivation, leave old null and give the whole new text in new.
  When you change your mind, say so in your message.
  ```
- What it does with a change: nothing without a message in the reply. The message named counts when it is in this salon and by another agent of the kind *member* or by the Chair. `Standing` comes from the agent as stored now, `standing_changes`, and the messages written since the agent's newest trait change, **the one this change came with not counted**. A refusal goes to `Recorder.change_refused`, a change to `Recorder.changed_itself`; a trait's `Cause` has the reason only.
- `store/salon.py`, after `messages_after`: `messages_since(agent_id: int, since: datetime) -> int`, docstring `How many messages the agent has written after that time, in every salon.`
- `ActionContext` gains `evolution: EvolutionSettings` and `notes_limit: int` (`length_limit(memory_max_tokens)`), before `heard`.
- `Recorder`, each storing first and then publishing `StatusUpdate(salon_id, "agent_changed", {"agent_id", "agent_name"})`:
  - `note(self, agent: AgentFacts, field: str, note: str, limit: int) -> None`: when both notes fields together, **as stored now**, would be over the limit with it (one reply can hold two notes), nothing is stored and a warning toast says `NOTE_NOT_KEPT = "A note by {name} was not kept: it would take their notes to {tokens} tokens, over the limit of {limit}."`
  - `changed_itself(self, agent: AgentFacts, change: FieldChange, cause: Cause) -> None`.
  - `change_refused(self, agent: AgentFacts, why: ChangeRefusal) -> None`: an entry in the agent's own stream, and nothing published.
- **The guard** (`Guard.check`): when the reply has a change of a field in `OWN_FIELDS` that `fits`, and the agent's switch is on, the guard reads the message, a blank line, and `CHANGE_FOR_GUARD = "(The author also changes their own {field} to: {new} Their reason: {reason})"` (`texts/guard.py`). A withheld message's own text is stored as before, without that line. Any other change is refused by `judge`, so it must not cost the message. `Speaking` reserves for the guard with room for twice `view_max_tokens` more (the text and the reason) when the switch is on and a guardrail is. The length check is on the message alone.
- `Speaking._land` returns the reply it applied, or None when it was lost (Task 6 needs it).

**Existing tests that change** (`tests/test_actions.py`): the context gets `EvolutionSettings()` and 900 as the two new values, and the actions' names end with `notes`, `change`.

- [ ] **Step 1: Write the tests.** `tests/test_reply.py`: a number in `new`, nulls, a blank note, a change without a field (invalid). `tests/test_changing.py`, with the engine:
  - `test_a_note_is_kept_when_speaking_and_when_listening`, and in no salon event, nor in any other agent's request.
  - `test_a_note_past_the_limit_is_not_kept` (RF 4): the toast, and the notes as they were; and a reply with a note of each kind, where only the first has room: one is kept.
  - `test_a_view_changes_with_the_message_that_moved_it`: the record has the reason, the number and the name; the same for the Chair's message. Refused: its own message, a number that does not exist, the Rapporteur's remark.
  - `test_the_users_texts_cannot_be_reached` (RF 1): `knowledge`, `memory`, `memory_notes`, `name`, `role`, `token_cap`: each refused, and no column changes.
  - `test_no_change_without_a_message` (RF 5): with `"message": null`, and in a listen reply.
  - `test_the_guard_reads_the_change` (RF 5): its request holds the new text and the reason; withheld: no message, no change, no note, and the stored text is the message alone. With a reason of 1,300 characters, or the field `knowledge`, the request holds the message alone. The guard's share is larger by twice `view_max_tokens` with the switch and a guardrail on, and not otherwise.
  - `test_a_lost_reply_changes_nothing`: a message over its length, with a note and a change.
  - `test_the_wait_between_trait_changes_counts_across_salons`: at a `trait_rest` of 2, the change with the second message after is refused and with the third allowed, one of them written in another salon.
  - `test_switched_off`: neither notes nor changes, though the reply has them.
  - `test_stored_before_it_is_announced`: a hub that reads the store as `agent_changed` is published finds the change there.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove, logged: RF 4: the limit in `note` removed; the limit taken from the agent as it was given. RF 5: the change left out of the guard's text; a change applied without a message; `fits` left out of the guard. Also: the Rapporteur's remark accepted; the change's own message counted.
- [ ] **Step 5: Commit** `git commit -m "Let an agent take notes and change itself"`.

---

### Task 6: The agent tidies its notes

**Files:** Create `src/causeurs/prompts/tidying.py`, `src/causeurs/engine/tidying.py`, `tests/test_tidying.py`. Modify `src/causeurs/facts/enums.py`, `src/causeurs/prompts/tokens.py`, `src/causeurs/prompts/summary.py`, `src/causeurs/texts/evolution.py`, `src/causeurs/texts/salon.py`, `src/causeurs/texts/failures.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/engine/reply.py`, `budget.py`, `recorder.py`, `speaking.py`, `listening.py`, `salon_engine.py`, `src/causeurs/web/live.py`. Test also: `tests/fakes.py`, `tests/test_layers.py`.

**Interfaces:**
- `AgentState` gains `UPDATING_MEMORY = "updating_memory"`, after `SPENT`; its word is `Updating memory`.
- `WORDS_PER_TOKEN` moves from `prompts/summary.py` to `prompts/tokens.py`.
- `prompts/tidying.py`: `Tidied(BaseModel)` with `memory: str` and `knowledge: str` (null is `""`; stripped; **a missing one is invalid**, which sets off the repair: a model that forgets a kind must not wipe it); `parse_tidied(text: str) -> Tidied`, raising `ReplyError` like `parse_reply`; `build_tidy_request(agent: AgentFacts, evolution: EvolutionSettings, settings: PromptSettings) -> ChatRequest`. The agent's own model, temperature and effort; `max_tokens` is the memory size and the reasoning allowance. The system message is `TIDY_SYSTEM`; the user message holds the agent's name, role and company (not `MESSAGE_LIMIT`: the length of a message is not that of its notes; `persona_section` and this share one function for those lines), the temperament, the views, the user's part of the memory (`TIDY_YOURS`), then both notes fields, each under its header, `TIDY_NONE` for an empty one.
- `texts/evolution.py`:

  ```
  TIDY_SYSTEM: You are {name}, a guest in salons where people talk about a subject. Between the talk you tidy your own notes, because they have grown too long to carry along. No one else reads them.

  Write both kinds anew. Memory is what happened to you: who said what, and what you made of them. Knowledge is what you have learned about the subjects, whoever was there.
  Keep what matters to you, given who you are. Do not only shorten: where several notes point the same way, write down what they add up to. Keep who said what. Drop what is settled, stale or said twice. Never make up anything that is not in your notes.
  Write short lines, each starting with "- ". At most {max_words} words for both together: longer notes are thrown away, and you keep the old ones.

  Reply with one JSON object and nothing else: {{"memory": "your memory, as lines", "knowledge": "your knowledge, as lines"}}.
  ```

  `TIDY_YOURS = "# What you were given to remember (it stays as it is; do not repeat it)"`, `TIDY_MEMORY = "# Your memory notes"`, `TIDY_KNOWLEDGE = "# Your knowledge notes"`, `TIDY_NONE = "(none)"`. `{max_words}` is the memory size times `tidied_share` times `WORDS_PER_TOKEN`, rounded down.
- `engine/reply.py`: `TidiedOutcome`, with `tidied: Tidied | None` and `ReplyOutcome`'s other fields and its `why`; `get_tidied(client, request, budget) -> TidiedOutcome`, one repair, as for a reply. `Budget.tidied(self, agent, request, reserved) -> TidiedOutcome`, counted as `UsageKind.SPEAKING`.
- `Recorder.tidied(self, agent: AgentFacts, changes: Sequence[FieldChange]) -> None`: `tidy_notes`; when it stored them, `agent_changed` is published; when it did not, nothing. `Recorder.settle` also puts back an agent left `UPDATING_MEMORY`.
- `engine/tidying.py`: `Tidying(context, budget, wake_listeners)`, the last the callable `Speaking` gets, with one public method, `async after(self, agent: AgentFacts, *replies: Reply | None) -> None`, docstring `Tidy the agent's notes when a note in those replies took them past their size.` In order:
  1. Nothing without a note in the replies, with the switch off, with both fields together at or under the memory size, for a snoozed agent, or for one at its cap. Otherwise **the listeners are woken first**, so the others hear the latest message meanwhile (the agent itself is busy, so it is passed over).
  2. In a slot of speaking priority: the agent read again, nothing if it was snoozed meanwhile, the call reserved (`may_start`; if it does not fit, the salon has paused: nothing), the state `UPDATING_MEMORY` unless the agent dozes, then the call.
  3. Both texts together above 0 tokens and at or under the memory size: `Recorder.tidied`, with what the agent read as each `before`. Otherwise the old notes stay, a line goes to the log (`Notes not tidied for %s: %s`), and, while the salon runs, a warning toast: `TIDY_FAILED = "{name} could not tidy their notes: {why}. The next note sets off another try."` `why` is the outcome's, `too_long(…)`'s, or `NOTHING_WRITTEN = "nothing was left of them"` (`texts/failures.py`).
  4. The agent spent if it is at its cap now; otherwise, when its state is still `UPDATING_MEMORY`, its awake state. **A state that something else has set meanwhile stays.**
- **Where it is called,** once for each turn and once for each listen call, always while the agent is still busy, so that the beat waits and it hears nothing meanwhile:
  - At the end of `Speaking.turn`, with what `_land` returned. `Speaking` itself wakes the listeners where it does today, and nowhere else: woken after every turn, they start in another order and the golden test moves (tried).
  - In `Listening._loop`, with the listen reply and the outburst's. `Speaking.burst_out` returns the reply it applied, or None, and does not tidy itself: so a tidying that failed is not tried again at once.
  - `SalonEngine` makes one `Tidying` and gives it to both.

**The Side bar** (exact line): `SEAT_LOOKS` in `web/live.py` gains, last, `AgentState.UPDATING_MEMORY: ("st-memory", "notebook-pen"),`.

**Existing tests that change** (`tests/test_layers.py`): `ENGINE_IMPORTS` gains `"tidying": {"budget", "ceiling", "context", "reply"}`, and `tidying` in the sets of `speaking`, `listening` and `salon_engine`. The fake client in `tests/fakes.py` answers a tidying from a script of its own, known by its system message.

- [ ] **Step 1: Write the tests** in `tests/test_tidying.py`, with a memory size of 20 and a note of 100 characters.
  - `test_the_note_that_fills_the_memory_sets_it_off`: when speaking, when listening and in an outburst. The records are `noted`, then `tidied` with the text before; the states `updating_memory`, then `listening`.
  - `test_the_others_hear_while_it_tidies`: another member's listen call to the new message starts before the tidying ends.
  - `test_an_outburst_and_its_listen_reply_make_one_try`: both with a note, the tidying fails: one call (and its repair), one toast.
  - `test_the_floor_waits_and_the_agent_hears_nothing_meanwhile`: the Chair posts during the call; no agent ever has two calls in flight, and no turn begins before it ends.
  - `test_an_edit_by_the_user_meanwhile_stays` (RF 2).
  - `test_a_failed_tidying_keeps_the_old_and_the_next_note_tries_again` (RF 4), for a failed call, nonsense twice, both texts empty, and a text over the size: the notes stay, one toast; a beat without a note makes no call, one with a note does; nothing stays reserved once the listeners are done.
  - `test_a_kind_left_empty_is_cleared_and_stays_in_the_log`: `{"memory": "- a", "knowledge": null}` with knowledge notes there. `test_a_kind_left_out_is_asked_for_again`: `{"memory": "- a"}` sets off the repair; twice, and both kinds stay.
  - `test_left_as_it_was` (RF 6): at its cap, no call; over the salon's cap, the salon pauses and no call is made; dozing before, meanwhile and after, with no new `woke` or `dozed` entry; dozing, with the floor given during the call: awake afterwards, and picked next; snoozed while it waits for its slot, no call; a pause during the call: the tidied notes are stored and nobody speaks.
  - `test_a_lost_reply_sets_off_nothing`: a message over its length, with a note, from an agent whose notes are already over the size.
  - `test_what_it_reads`: the request holds the user's part, the views and both kinds, and no message limit; the words are 268 at the defaults.
  - `test_its_tokens_count_for_the_agent_and_the_salon`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove, logged: RF 2: `before` taken from the agent read after the call. RF 4: the size check after the call removed. RF 6: `at_cap` removed; `may_start` skipped; `UPDATING_MEMORY` set for a dozing agent too. Also: the listeners not woken before the call.
- [ ] **Step 5: Commit** `git commit -m "Have an agent tidy its notes when they outgrow their size"`.

---

### Task 7: What the user can see and do

**Files:** Modify `src/causeurs/services/agents.py`, `src/causeurs/services/salons.py`, `src/causeurs/services/stream_lines.py`, `src/causeurs/facts/enums.py`, `src/causeurs/facts/records.py`, `src/causeurs/store/evolution.py`, `src/causeurs/store/salon.py`, `src/causeurs/texts/stream.py`, `src/causeurs/texts/evolution.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/web/dashboard.py`. Test: `tests/test_agent_service.py`, `tests/test_services.py`, `tests/test_stream_lines.py`.

**Interfaces:**
- `AgentService.save` also takes `memory`, `memory_notes` and `knowledge_notes`, stripped at both ends, one record each like any other field. `add` ignores them: a new agent has none.
- `AgentService.self_changes(self, agent_id: int) -> tuple[SelfChange, ...]`, docstring `What the agent holds otherwise than the user wrote it.`
- `AgentService.undo(self, agent_id: int, field: str, salon_id: int | None = None) -> OrderResult`, docstring `Put a field the agent has changed back to what the user last wrote.` A CHANGED record by the user. Toasts: `AGENT_UNDONE = "{name}: {field} as you last wrote it."` (the label in lower case); `NOTHING_TO_UNDO = "Nothing to undo: {name} has not changed that."`, not ok, also for a field that does not exist.
- `AgentService.reset(self, agent_id: int, salon_id: int | None = None, *, hard: bool = False)`: soft also clears `knowledge_notes`; hard clears `memory_notes` too. `memory` stays. `AGENT_ALREADY_FIRST` only when there is nothing to clear either.
- `AgentService.log_page(self, agent_id: int, author: ChangeAuthor | None = None, before: int | None = None) -> LogPage`, docstring `The member's records older than that one, newest first, a page at a time.` `LOG_PAGE = 50` in the module; `LogPage(records: tuple[ChangeFacts, ...], more: bool)` in `facts/records.py`. The filter is in the query, not after it. `evolution_log` stays until the screens use `log_page`; **the reviewer removes it with them.**
- `Seat` gains, last: `mark: ChangeFacts | None`: the agent's newest own record made in this salon, unless it has written a message here after it. `texts/evolution.py`: `mark_words(change: ChangeFacts) -> str`: `Politeness 5 to 6`; `Changed a position`, `Changed their motivation`, `Changed an assumption`; `Took a note`; `Tidied their notes`.
- `LineKey` gains, last: `SELF_CHANGED`, `SELF_TEXT_CHANGED`, `SELF_NOTED`. In the group `CHANGES`: `{name} changed their {field} from {before} to {after}.`, `{name} changed their {field}.`, `{name} updated their {field}.`; the field of a note or a tidying is `memory` or `knowledge notes`. Only in the salon where it happened. `FREE_TEXT_FIELDS` gains the three memory fields. A switch reads `on` or `off`.

**The dashboard** (exact lines): `LINE_ICONS` in `web/dashboard.py` gains

```python
    LineKey.SELF_CHANGED: ("history", ""),
    LineKey.SELF_TEXT_CHANGED: ("history", ""),
    LineKey.SELF_NOTED: ("notebook-pen", ""),
```

**Existing tests that change** (`tests/test_stream_lines.py`): `_build_cases` gains the three keys, with a note and a tidying under `SELF_NOTED`.

- [ ] **Step 1: Write the tests.**
  - `test_the_user_edits_and_clears_the_agents_notes`: records by the user; a salon that runs uses them at the next call.
  - `test_undo_brings_back_what_the_user_last_wrote` (RF 1): created with A, edited to B, changed by the agent to C and then D: B, one new record by the user, and `self_changes` is empty. A trait likewise. Twice: the second is refused.
  - `test_the_two_resets`, and `test_a_reset_with_only_notes_to_clear`; `test_a_duplicate_has_no_memory`: neither part, and no notes; the switches are those of the first record.
  - `test_the_log_comes_a_page_at_a_time`: 120 records: 50, 50, 20; with a filter, 50 of the 70 that match.
  - `test_the_mark_goes_with_the_next_message`: there after a note while listening and after a change; gone after the agent's next message; not there for a note made in another salon.
  - The three lines, `mark_words` for each kind, and no line in another salon.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run the check.** Expected: exit 0. Prove, logged: RF 1: `undo` to the first record in place of the user's last.
- [ ] **Step 5: Commit** `git commit -m "Show what an agent noted and changed, and let the user undo it"`.

Then post the note `Phase 5b: built` on the note board, with the branch's head and the check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

- **The agent's page:** *Memory* with *Written by you* and *Written by Nina* and the tokens used of the memory size; Nina's notes under the user's knowledge; *Changed by Nina* on a changed field, with what the user wrote, what moved her, the log, and *Undo Nina's changes*; *Hard reset* as a checkbox where the agent is reset. The *Not available yet* card goes.
- **The evolution log:** notes and tidyings, the reason and what moved it, 50 at a time with *Earlier*; `evolution_log` and the sentences that no longer hold go.
- **The salon page:** *Updating memory* with `notebook-pen` in plum; the mark under the name with `history`; both from `agent_state` and `agent_changed`.
- **The two switches in Tech** get their help and *Reset to default*, and the app's script must know a switch from a text field. The `st-memory` colour in the stylesheet.
- **Settings:** look at the new panel under *Agents*.
- The icon `undo-2`, with its row in the style guide's table.
- Browser checks at phone and desktop widths in both themes. Docs: the roadmap's *Now*.
- **On the host (the owner):** step 12 on a copy of the real database first; then the spec's *The demo: what to look at*. Also whether a listen reply with notes is ever cut off: *Listen length* is 400 tokens, on top of the reasoning allowance.

---

## Progress log

### Task 1: The rules of change

- Done: `facts/enums.py` (`ChangeKind.NOTED`/`TIDIED`, `ChangeRefusal`); `facts/records.py` (`TRAITS` moved from `catalog/blueprint.py`, `NOTE_FIELDS`, the notes and switches on `AgentFacts`, nullable `FieldChange.before`, `moved_by_seq`/`moved_by`, `Stamp`, `Cause`, `SelfChange`); `rules/evolution.py` (`EvolutionSettings`, `Wish`, `Standing`, `judge`, `fits`, `value_of`, `with_note`, `yours`, `self_changes`, `news`, `before_news`); `Tuning.evolution`, catalogue specs and limits, `_apply` branch, six setting texts and `MEMORY_AND_CHANGE`, the Agents settings panel, `TRAITS` imports.
- Tests: `tests/test_evolution_rules.py` (the nine named tests, plus `test_self_changes_names_the_cause` and `test_with_note_folds_white_space` for those interfaces); `tests/test_catalog.py`'s three named tests and `test_the_evolution_limits`/`test_every_setting_reaches_the_tuning`.
- Commit: `Settle how an agent may change, as rules`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1306 passed).
- RF 1: fails with `"knowledge"` added to `OWN_FIELDS` (`test_a_view_is_refused`); fails with the author check removed from `yours` (`test_yours_is_the_users_last_word`).
- RF 3: fails with the user's record no longer stopping `news` (`test_what_is_new_stops_at_a_user_or_a_tidying`).
- Also proven: `test_a_trait_out_of_reach_may_only_come_back` fails without the "coming nearer" allowance; `test_a_trait_moves_within_its_limits` fails with `<` made `<=` for `trait_rest`.
- Deviations: none. Left undone: none.

### Task 2: Notes, switches and causes are stored

- Done: `Agent` and `AgentChange` columns and facts; `Blueprint`, `AgentTech`, `_LIMITS`, `SETTING_TEXTS`, `FIELD_LABELS` switches and labels; `store/evolution.py` (`Stamp` on every write, `add_agent`, `change_agent`, `add_note`, `tidy_notes`, `reset_agent`, `last_change_id`, `changes_after`, `standing_changes`); migration step 12; `services/agents.py` `_stamp`; `services/model_check.py` switches; agent page `_text` and the two switch rows in `builder.html`.
- Tests: the six named tests in `tests/test_evolution.py`, plus `test_the_records_since_and_how_the_agent_stands` for `last_change_id`, `changes_after` and `standing_changes`; `tests/test_migrations.py`, `tests/test_blueprint.py`, `tests/test_catalog.py`, `tests/test_stream_rows.py`, `tests/test_salon_stream.py` and `tests/test_agent_service.py` updated as planned.
- Commit: `Store an agent's notes, its switches and what moved it`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1313 passed).
- RF 2: fails with the before-comparison removed from `tidy_notes` (`test_an_edit_while_it_tidies_wins`).
- Snapshots guard: fails with step 12's snapshot update removed (`test_step_12_gives_every_agent_its_notes_and_switches`).
- Deviations: one extra test, `test_the_records_since_and_how_the_agent_stands`, covering three named interfaces the plan lists no test for. Left undone: none.
- Needs a browser check: the two switch rows in Tech on the agent's page.

### Task 3: An action has a switch and a guide

- Done: `ActionSpec.switch`/`guide`; `actions.specs_for`, `SPECS` removed, `apply_reply` skips a switched-off action; `PromptInput.trait_step` and guides after `LISTEN_GUIDE` with `{trait_step}` filled in; `EngineOptions.evolution` from the tuning; engine and `model_check` use `specs_for` and the step.
- Tests: `test_a_switched_off_action_leaves_the_prompt_and_the_reply` (`tests/test_actions.py`); `test_the_guides_follow_the_listening_guide` (`tests/test_prompt.py`); `tests/test_prompt.py`'s `SPECS` and `prompt_for` updated as planned.
- Commit: `Give an action a switch and a guide of its own`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1315 passed).
- Deviations: none. Left undone: none.

### Task 4: What the agent reads

- Done: `texts/evolution.py` (exact constants, `REFUSALS`); `StreamKind.CHANGE_REFUSED`; `PromptInput` gains `history`, `news`, `refused`; `builder.py` knowledge notes, `memory_section`, view and trait history, news first in all three endings, refusal in the two speaking endings; `SalonContext` tracks the log's newest id and each agent's wake, `bring_up_to_date`, `woke`, `prompt_input` reads the agent from the store, gives `before_news`, `news`, `self_changes` of the records that are not new, and a refusal until the agent speaks; `_cut_if_due` brings up to date; `apply` wakes after an `Invite` or `Wake` that was done.
- Tests: `tests/test_memory_in_prompts.py` (the seven named tests plus `test_a_new_engine_reads_them_at_once` and `test_an_invite_reads_them_at_once`); `tests/test_prompt.py` (seven named tests); `tests/factories.py`, `tests/test_store.py`, `tests/test_listening.py`, `tests/test_facts.py` as planned.
- Commit: `Let an agent read its memory, its notes and how it has changed`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1331 passed).
- RF 3: fails with `before_news` skipped (`test_the_start_holds_still_while_notes_and_changes_come`); the cut without `bring_up_to_date` (`test_a_cut_moves_them_up`); the wake without `woke` (`test_a_snooze_and_a_wake_move_them_up`); the agent not read again (`test_an_agent_read_before_an_edit_is_read_again`).
- Deviations: two extra engine tests (`test_a_new_engine_reads_them_at_once`, `test_an_invite_reads_them_at_once`); `test_a_refused_change_is_told_once` does not check a listening request (the listening exclusion is covered in `test_prompt.py`). Left undone: none.

### Task 5: The agent notes, and changes itself

- Done: `prompts/reply.py` (`ChangeItem`, `Reply.memory_note`/`knowledge_note`/`change`); `actions/notes.py` and `actions/change.py` (after `notes` in `ACTIONS`); `ActionContext.evolution`/`notes_limit`; `Recorder.note`/`changed_itself`/`change_refused`; `store/salon.py:messages_since`; `Guard.check` reads the change (`CHANGE_FOR_GUARD`), keeps the message alone, `check_text` takes `stored`; `Speaking` reserves `2 * view_max_tokens` more for the guard and `_land` returns the applied reply; `NOTE_NOT_KEPT`.
- Tests: `tests/test_changing.py` (the ten named tests); `tests/test_reply.py` (three tests); `tests/test_actions.py` updated as planned. `tests/test_guard.py` unchanged: the guard's share and change line are tested through the engine in `test_the_guard_reads_the_change`.
- Commit: `Let an agent take notes and change itself`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1344 passed).
- RF 4: fails with the limit check removed from `Recorder.note`; fails with the notes read from the agent as it was given (`test_a_note_past_the_limit_is_not_kept`).
- RF 5: fails with the change left out of the guard's text, with `fits` left out, and with a change applied without a message (`test_the_guard_reads_the_change`, `test_no_change_without_a_message`).
- Also proven: `test_a_view_changes_with_the_message_that_moved_it` fails with the Rapporteur's remark accepted; `test_the_wait_between_trait_changes_counts_across_salons` fails with the change's own message counted.
- Deviations: `tests/test_guard.py` not changed (listed under Test but no named test there; guard behaviour tested in `test_changing.py`); the notes' "both fields together" token count joins the non-empty fields with a newline (`_notes_tokens`). Left undone: none.

### Task 6: The agent tidies its notes

- Done: `AgentState.UPDATING_MEMORY` and its word; `SEAT_LOOKS` line; `WORDS_PER_TOKEN` moved to `prompts/tokens.py`; `prompts/tidying.py` (`Tidied`, `parse_tidied`, `build_tidy_request`, shared `identity_lines`); `texts/evolution.py` tidy texts; `TidiedOutcome`, `get_tidied`, `Budget.tidied`; `Recorder.tidied` and `settle`; `engine/tidying.py`; `Speaking.turn` and `Listening._loop` call it, `burst_out` returns the applied reply; `SalonEngine` shares one `Tidying`; fake client `tidy_script`.
- Tests: `tests/test_tidying.py` (all named tests); `tests/fakes.py`, `tests/test_layers.py` updated.
- Commit: `Have an agent tidy its notes when they outgrow their size`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1356 passed).
- RF 2: fails with `before` taken from the agent read after the call (`test_an_edit_by_the_user_meanwhile_stays`).
- RF 4: fails with the size check after the call removed (`test_a_failed_tidying_keeps_the_old_and_the_next_note_tries_again`).
- RF 6: fails with `at_cap` removed, with `may_start` skipped, with `UPDATING_MEMORY` set for a dozing agent too, and with the snoozed check after the slot removed (`test_left_as_it_was`). Also proven: listeners not woken before the call (`test_the_others_hear_while_it_tidies`).
- Deviations: the outburst test uses 40-character notes so both notes fit under the note limit (two 100-character notes would add a `NOTE_NOT_KEPT` toast); `notes_tokens` lives in `prompts/tokens.py` and `identity_lines` in `prompts/builder.py` so `tidying` and `persona_section` share them. `Recorder.settle`'s `UPDATING_MEMORY` branch has no named test. Left undone: none.

### Task 7: What the user can see and do

- Done: `AgentService.save` memory/memory_notes/knowledge_notes (stripped, one record each; `add` ignores them); `self_changes`, `undo` (`AGENT_UNDONE`, `NOTHING_TO_UNDO`), `reset(hard=...)` clearing knowledge notes (and memory notes on hard) while keeping `memory`, `log_page`/`LOG_PAGE = 50` with `LogPage`; `store/evolution.py` `changes_page` (filter in the query) and `own_change_in_salon`; `store/salon.py` `wrote_message_after`; `Seat.mark`; `texts/evolution.py` `mark_words`; `LineKey.SELF_*`, the three self lines, memory fields in `FREE_TEXT_FIELDS`, switches as `on`/`off`; dashboard `LINE_ICONS`.
- Tests: all named tests in `tests/test_agent_service.py`, `tests/test_services.py`, `tests/test_stream_lines.py`; `_build_cases` gains the three keys; `test_unknown_and_built_in_agents_are_not_found` extended for the new methods.
- Commit: `Show what an agent noted and changed, and let the user undo it`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1369 passed).
- RF 1: fails with `undo` taking the first record instead of the user's last write (`test_undo_brings_back_what_the_user_last_wrote`).
- Deviations: `test_what_is_left_out`'s agent-change case now sits in another salon (an agent's change in the same salon is now shown); the self field words (`memory`, `knowledge notes`) live in `texts/stream.py` so the code-rules scan sees no shown words outside `texts/`; `mark_words` is tested in `tests/test_stream_lines.py`. Left undone: none.
- Needs a browser check: the new self-change/note lines and their `history`/`notebook-pen` icons in the dashboard stream.

### Review fixes: A1–A5 and B1–B8

- Done: A1 one leading dash dropped in revised and added lines and in `with_note`, with `_undo` using `with_note`; A2 folding before dash detection so indented lines match; A3 `prompt_input` reads `changes_after` and `standing_changes`, computes `before_news` once, and `AgentService.self_changes`/`undo` use `standing_changes`; A4 empty `after` in `NEW_VIEW` shows `NOTHING_HELD`; A5 outburst reads `specs_for(prompt.agent)`.
- Done: B1 `_messages_since` takes the records already read and returns `count - 1`; B2 `_moved_by` keeps only `AgentKind.MEMBER`; B3 `yours` raises `LookupError(field)` instead of empty fallbacks; B4 removed redundant branches in `news`, `before_news` and `_undo`; B5 `_refusal` reads `"why"` directly; B6 `change_line` drops the last `else`; B7 `MEMORY_FIELDS` built from `NOTE_FIELDS`, `_cleared_notes` uses `NOTE_FIELDS`, `undo` refuses an unknown field before reading the log, exact reset docstring; B8 `Recorder.note` leaves folding to `with_note`.
- Tests: `test_a_new_line_keeps_one_dash`, `test_a_note_keeps_one_dash_and_before_news_undoes_it`, `test_an_indented_line_can_be_changed`, `test_prompt_input_reads_standing_and_fresh_records_only`, `test_a_view_let_go_of_says_nothing_now_in_the_news`, `test_an_outburst_reads_the_switch_as_it_is_when_its_call_starts`.
- Commit: `Fix what the review of phase 5b found`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1375 passed).
- Deviations: none. Left undone: the C tests follow in the next commit.

### Review fixes: C1–C23 guard tests

- Done: added C1–C5 to `tests/test_evolution_rules.py`, C6–C9 to `tests/test_changing.py`, C10–C13 to `tests/test_memory_in_prompts.py`, C14–C19 to `tests/test_tidying.py`, C20–C21 and C23's create/add checks to `tests/test_agent_service.py`, C22 to `tests/test_services.py`, and C23's model-check guard to `tests/test_model_check.py`.
- Tests: all 24 new tests pass; each was seen to fail with its break (29 breaks, including C7's two, C10's three, C13's two and C23's create/add/model-check parts).
- Commit: `Test the guards the review found bare`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1399 passed).
- Deviations: none. Left undone: none.
