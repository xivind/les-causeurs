# Phase 4a: Watch and Run — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-4a-watch-and-run` from `main` (`git switch -c phase-4a-watch-and-run`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. You build Tasks 1 to 5 only: everything under *The screens* is the reviewer's.

**Goal:** A salon run and followed from the browser: start, pause, resume, leave, return, close and give the floor, with messages, the typing line and the Side bar live. Below the screens, what this plan has the builder build: why a salon paused, a floor that reaches a dozing agent, a name locked while a salon is open, everything the salon page shows in one call, and a way to follow a salon that loses nothing and repeats nothing.

**Architecture:** The engine, the orders and the hub exist. Reads for the page go in a new store module, `store/views.py`, and reach the web through `SalonService.view` and `SalonService.entry`. Following a salon is a new module, `services/watch.py`, over the hub and the stored salon events; the web turns its items into server-sent events and renders no facts of its own.

**Tech Stack:** Python 3.11, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. No migration step.

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Salons and their lifecycle*, *The Chair*, *Stopping and cost*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 3, 4, 5, 15, 17), `docs/style-guide.md`, `docs/roadmap.md` (*Phase 4*), `CLAUDE.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. No migration step: `SCHEMA_VERSION` stays 5.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, `ScriptedDirector`, a seeded `random.Random`.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. Imports inside `causeurs` are absolute. No new top-level package.
- **The golden test** (`tests/test_floor_golden.py`) does not change in any task, and the catalogue keeps its 198 settings. If either moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (messages, keys) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module.
- **No existing test changes.** Tests are added to existing files, with the imports they need. If an existing test fails, stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- No new command in `cli/`; the existing `python -m` tests keep passing.

## Settled with the owner (2026-12-19)

- **Phase 4 is split.** 4a, watch and run (this plan). 4b, take part: post, @-mention, quote, react, topic, goal and mode, changes to the cast. 4c, study it: the dashboard's figures and the Salon stream. The opinion map and the cast check move to phase 5, with the utility model they need.
- **An agent may be edited while its salon runs.** The change applies from the agent's next call, and the toast says so. Its **name is locked** while it is in a running or paused salon that has messages (call 9 says from when).
- **One salon page for every state.** The conversation in the middle, the Side bar beside it; only the buttons and the moving parts change (*The screens*).
- **A Start button.** Opening a salon's page no longer starts it.
- **The reason a salon paused is stored and shown** at the top of the page, also when the Chair paused it: "Paused by you."
- **Leaving is a button.** Closing the tab changes nothing: the salon runs on, and its agents still take the Chair to be present.
- **Giving the floor is in 4a:** without it a Chair-led salon would stay silent.
- **Reopening a closed salon stays in phase 5.** The Close dialog says to use Pause for a salon one may want to continue.

**Calls the reviewer made inside those** (the owner may veto in review):

1. Giving the floor to a dozing agent wakes it, with its engagement back at the start value, and an agent that holds the floor does not doze off. Today the app says "has the floor next" and the agent never speaks, because the Director skips dozing agents.
2. An agent at its token cap is refused the floor, with a toast saying why. Nobody is given the floor in a closed salon.
3. Giving the floor is offered in Town hall and Chair-led only, as the design says.
4. Resetting an agent is refused when it would change a locked name. A reset that keeps the name is not.
5. A pause after the last beat shows no reason: only the commands can cause it.
6. When an engine ends, and when the app starts, an agent still marked as composing goes back to listening, so no typing line is left behind.
7. Stopping the app waits at most 3 seconds for open pages (Task 5).
8. Toasts from a running salon reach the salon page only; the other pages hold no stream in 4a.
9. The name is locked from the salon's first beat, not only from its first message: an agent renamed while the first message was being written would stand in the salon under two names.
10. An error after the Chair has closed or paused a salon leaves it as the Chair left it: no toast, only the log line. Today such an error turns a closed salon back into a paused one.
11. When one speaker's call fails with an unexpected error, the engine waits for the others before it stops. Today their messages can land after the salon has been started again.
12. "From the next call" has one exception, left as it is: an outburst that follows a message the agent was already listening to still uses the agent as it was.

## What the spike showed (2026-12-19)

Run against a real Uvicorn and in a real browser, on throwaway code:

- The password gate covers the stream: 303 without a session, 404 for an unknown salon, and no subscriber in either case.
- A closed tab leaves no subscriber: gone within 0.02 s.
- `Last-Event-ID` and an `after` number both replay exactly what was missed.
- **The htmx extension loses its place.** After a refused reconnect it opens the page's first URL again, without `Last-Event-ID`, and messages appear twice. Replacing `htmx.createEventSource` with one that puts the last number seen in the URL cures it: nothing lost, nothing twice.
- **An open page blocks shutdown for good.** Uvicorn waits for every open connection; the stream never ends by itself. With a limit it stops on time.

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/facts/enums.py` | domain | `PauseReason` |
| `src/causeurs/facts/records.py` | domain | `ReactionFacts`, `MessageView`, `ChangeView`, `Seat`, `SalonView` |
| `src/causeurs/rules/emoji.py` (new) | domain | `is_emoji_only` |
| `src/causeurs/texts/salon.py` (new) | domain | `PAUSE_TEXTS` |
| `src/causeurs/texts/toasts.py` | domain | Four messages |
| `src/causeurs/store/salon.py` | infrastructure | `salons_of` |
| `src/causeurs/store/views.py` (new) | infrastructure | The salon's tables read for the browser |
| `src/causeurs/engine/recorder.py`, `orders.py`, `salon_engine.py` | application | The reason, `settle`, the floor, no call left behind |
| `src/causeurs/services/agents.py` | application | The name lock |
| `src/causeurs/services/watch.py` (new) | application | `Watch`, `watching` |
| `src/causeurs/services/salons.py` | application | `view`, `seats`, `entry`, `watch`: the screens' contract |
| `Dockerfile`, `causeurs.sh` | — | The limit on shutdown |

## Review Focus

1. **Every pause notes its own reason.** Tests in Task 1. Guards: the `PauseReason` at each of the six calls.
2. **No agent is left composing, and no call outlives its engine.** Tests in Task 1. Guards: `settle()` in `_run`'s `finally`, after the three fields are cleared, and for every salon in `pause_running_salons`; the wait for every speaker.
3. **A given floor is taken, or refused with the true reason.** Tests in Task 2. Guards: the waking and the two refusals in `_give_floor`, the floor check in `_engage`.
4. **A name cannot change under a salon's messages, by a save or a reset, and nothing else is locked.** Tests in Task 3. Guards: the lock in `save`, the check in `reset`, the condition on a beat or a message, `SalonState.PAUSED` in `OPEN_STATES`.
5. **A long conversation takes no more queries than a short one.** Test in Task 4. Guards: the reads for all messages at once in `store/views.py`.
6. **Following a salon loses nothing and repeats nothing.** Tests in Task 5. Guards: subscribing before reading, and the comparison with the last number.
7. **A browser that goes away leaves no subscriber.** Test in Task 5. Guards: `unsubscribe` in the `finally` of `watching`.

---

### Task 1: Why a salon paused, and nobody left composing

**Files:**
- Create: `src/causeurs/texts/salon.py`
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/orders.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_recorder.py`, `tests/test_engine.py`, `tests/test_services.py`

**Interfaces:**
- `facts/enums.py`, before `AgentState`: `class PauseReason(StrEnum)` with `CHAIR = "chair"`, `SALON_CAP = "salon_cap"`, `BUDGET = "budget"`, `ERROR = "error"`, `RESTART = "restart"`, `BEATS_DONE = "beats_done"`.
- `engine/recorder.py`:
  - `set_salon_state(self, state: SalonState, reason: PauseReason | None = None) -> None`, docstring `Store the salon's state, and why it paused when that is known.` With a reason, both the stream entry and the status update carry `{"state": …, "reason": reason.value}`; without one, `{"state": …}` as today.
  - `settle(self) -> None`, docstring `Set every agent left composing back to listening: its call is gone.` It goes through `set_agent_state`, for members whose state is `AgentState.COMPOSING` only.
- The six calls that store `SalonState.PAUSED`: `_pause` in `orders.py` (`CHAIR`); `_pause_on_budget` (`BUDGET`) and `_pause_at_cap` (`SALON_CAP`) in `salon_engine.py`; in `services/salons.py`, `pause_running_salons` (`RESTART`) and `_run` after an error (`ERROR`) and after the last beat (`BEATS_DONE`).
- `services/salons.py`: `pause_running_salons`, after its loop, settles every salon there is (`all_salons`), whatever its state: the process may have been killed while the last calls of a paused or closed salon were in flight. `_run` settles in its `finally`, whatever ended the engine, and last: first `_engine`, `_running` and `_task` are cleared as today, so that an error in `settle` (a full disk) does not leave the app thinking a salon runs.
- `services/salons.py`, `_run` after an error: the log line as today; the pause, its reason and the toast only when the salon is still in `RUNNING_STATES`.
- `engine/salon_engine.py`: the two places in the beat that gather `_speak` calls wait for all of them, then raise the first error, if any (`asyncio.gather(..., return_exceptions=True)`, in one helper). Today `gather` raises at once and leaves the other calls running.
- `services/salons.py`: `start` and `send` raise `SalonNotFound` for an id no salon has (`self._salon(salon_id)`), before anything else.
- `texts/salon.py`, module docstring `What the salon page says about the salon itself.`:

```python
PAUSE_TEXTS: Mapping[PauseReason, str] = {
    PauseReason.CHAIR: "Paused by you.",
    PauseReason.SALON_CAP: "Paused: the salon's token cap is reached.",
    PauseReason.BUDGET: "Paused: the model endpoint says the budget is spent.",
    PauseReason.ERROR: "Paused: something went wrong. The app's log has the details.",
    PauseReason.RESTART: "Paused: the app restarted while the salon was running.",
}
```

- [ ] **Step 1: Write the tests.**
  - `tests/test_engine.py`, `test_a_pause_by_the_engine_notes_its_reason` (RF 1): one salon built and run as in `test_reaching_the_salon_cap_pauses_the_salon`, another whose client raises `ModelCallError("HTTP 402 (budget)", budget=True)` at its first call. The newest `StreamKind.SALON_STATE` entry (`entries_of_kind`) of the first is `{"state": "paused", "reason": "salon_cap"}`, of the second `{"state": "paused", "reason": "budget"}`.
  - `tests/test_services.py`:
    - `test_each_pause_notes_its_reason` (RF 1), four salons in turn: paused by the Chair while running (`PausingClient`), stopped by a `RuntimeError` from the client, started with `max_beats=1`, and stored as running (`set_state`) before `pause_running_salons()`. Their newest entries: reasons `"chair"`, `"error"`, `"beats_done"`, `"restart"`, each with `"state": "paused"`.
    - `test_no_agent_is_left_composing` (RF 2): two salons, one stored as running and one as paused, each with its agent stored as composing (`set_agent_state`), then `pause_running_salons()`; and a third salon started with a client that raises `RuntimeError`, then `wait()`. All three agents are `AgentState.LISTENING` in `cast`.
    - `test_an_error_while_settling_frees_the_running_salon` (RF 2): `Recorder.settle` made to raise `RuntimeError` (`monkeypatch`); a salon started with `max_beats=1`. `wait()` raises it, and `running_salon_id() is None`.
    - `test_no_call_outlives_an_engine_stopped_by_an_error` (RF 2): one beat with two speakers (`ScriptedDirector([[sally.id, tom.id]])`) and a client whose first call raises `RuntimeError` at once, while its others first do `await asyncio.sleep(0)` 50 times. When `wait()` returns, the salon is paused and Tom's message is stored.
    - `test_an_error_after_a_close_leaves_the_salon_closed`: a client that, in its call, sends `Close()` through the service and then raises `RuntimeError`. After `wait()` the salon is `CLOSED` and no toast was published.
    - `test_an_unknown_salon_is_not_started_or_sent_orders`: `start(99)` and `send(99, Pause())` raise `SalonNotFound`.
  - `tests/test_recorder.py`, `test_settle_returns_the_composing_to_listening`: of two agents, one composing and one spent, the first is listening after `settle()` and the second still spent.
- [ ] **Step 2: Run** them. Expected: FAIL (`PauseReason` is not there, entries without a reason, `settle` missing; `start(99)` raises Peewee's `DoesNotExist`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; `test_salon_state_floor_and_beat` passes unchanged. Prove, logged: RF 1 (the reason removed at each of the six calls, one at a time) and RF 2 (one at a time: each `settle()` removed; the `settle()` in `_run` moved before the three fields are cleared; `return_exceptions=True` in the new helper made `False`).
- [ ] **Step 5: Commit** `git commit -m "Note why a salon paused and leave nobody composing"`.

---

### Task 2: A given floor is taken

**Files:**
- Modify: `src/causeurs/engine/orders.py`, `src/causeurs/engine/salon_engine.py`, `src/causeurs/texts/toasts.py`
- Test: `tests/test_orders.py`, `tests/test_listening.py`

**Interfaces:**
- `texts/toasts.py`, before `NOT_IN_THIS_SALON`: `FLOOR_SPENT = "{name} is spent: raise the agent's token cap first."`
- `_give_floor` in `orders.py` (it needs the salon and its label, as `_pause` gets them), in this order:
  - a closed salon: `OrderResult(False, SALON_CLOSED)`, the floor unchanged;
  - an agent not in the salon, or snoozed: refused as today;
  - an agent whose `agent_tokens` in this salon are at or above its `token_cap`: `OrderResult(False, FLOOR_SPENT)`, the floor unchanged. The tokens decide, not the stored state: `SPENT` is only refreshed at the start of a beat, so in a paused salon it outlives a raised cap;
  - an agent whose state is `DOZING`: its engagement becomes `START_ENGAGEMENT` (`causeurs.facts.records`) and its low streak 0 (`set_engagement`);
  - an agent whose state is `DOZING` or `SPENT`: its state becomes `LISTENING`, through the recorder;
  - then the floor is given as today.
- `_engage` in `salon_engine.py`: the agent that is the salon's `floor_agent_id` does not doze; it gets its awake state instead. (An agent may be given the floor while it listens, and would otherwise doze when that call lands.)

- [ ] **Step 1: Write the tests** (RF 3). In `tests/test_orders.py`:
  - `test_the_floor_wakes_a_dozing_agent`: an agent with engagement 0.5 and low streak 3, dozing. The result is `OrderResult(True, "Tom Berg has the floor next.")`; its state is `LISTENING`, its engagement `START_ENGAGEMENT`, its low streak 0; `floor_agent_id` is its id.
  - `test_the_floor_is_not_given_to_a_spent_agent`: an agent with usage of its whole `token_cap` recorded (`record_usage`), state `SPENT`: `OrderResult(False, "Tom Berg is spent: raise the agent's token cap first.")` and `floor_agent_id is None`.
  - `test_a_raised_cap_lets_a_spent_agent_take_the_floor`: an agent with state `SPENT` and no usage: the floor is given and its state is `LISTENING`.
  - `test_the_floor_is_not_given_in_a_closed_salon`: `OrderResult(False, "The triangle of meaning is closed.")` and `floor_agent_id is None`.

  In `tests/test_listening.py`, `test_the_agent_with_the_floor_does_not_doze`: as `test_low_relevance_puts_an_agent_to_doze`, with the salon's `floor_agent_id` set to Ida's id from the start. After the four beats Ida's state is not `DOZING`.
- [ ] **Step 2: Run** them. Expected: FAIL (the agent still dozes, and so does the one with the floor; the spent agent and the closed salon get the floor; the agent with the raised cap stays spent).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 3, logged, one at a time: the waking of a dozing agent, the waking of a spent one, the refusal at the cap, the refusal in a closed salon, the check in `_engage`. Each removed fails a test of this task.
- [ ] **Step 5: Commit** `git commit -m "Make sure a given floor is taken"`.

---

### Task 3: A name is locked while its salon is open

**Files:**
- Modify: `src/causeurs/store/salon.py`, `src/causeurs/services/agents.py`, `src/causeurs/texts/toasts.py`
- Test: `tests/test_agent_service.py`

**Interfaces:**
- `store/salon.py`, after `salon_ids_in_states`: `salons_of(agent_id: int, states: Collection[SalonState]) -> list[SalonFacts]`, docstring `The salons in those states that the agent is invited to, by id.`
- `texts/toasts.py`:
  - after `AGENT_SAVED`: `AGENT_SAVED_LIVE = "{name} is saved. The change applies from the next call."`
  - after `NAME_TAKEN`:

```python
NAME_LOCKED = "The name is locked while {label} is open: its messages carry it. Close it first."
RESET_NAME_LOCKED = "{name} is not reset: the first record has another name. Close {label} first."
```

- `services/agents.py`:
  - `RUNNING_STATES = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)` and `OPEN_STATES = (*RUNNING_STATES, SalonState.PAUSED)`.
  - `name_lock(self, agent_id: int) -> str | None`, docstring `Why the agent cannot be renamed now, or None: an open salon has started.` `NAME_LOCKED` with the label (`toasts.salon_label`) of the first salon of the agent's, by id, that is in `OPEN_STATES` and has had a beat (`beat > 0`) or a message (`last_seq(salon.id) > 0`); else None.
  - `save`: when the name would change, is not refused already, and `name_lock` gives a text, `errors["name"]` is that text. Nothing is stored, as for any refused field. Saving other fields with the same name works. When another field is refused in the same save, the lock is not reported until that one is right: `apply_fields` returns the stored blueprint then.
  - `save`: the toast is `AGENT_SAVED_LIVE` when the agent is in a salon in `RUNNING_STATES`, else `AGENT_SAVED`. `AGENT_UNCHANGED` stays as it is.
  - `reset`: after the check that there is something to reset, when the first record's name differs from the current one and the name is locked: `OrderResult(False, RESET_NAME_LOCKED)`, `{name}` the current name, nothing stored.

- [ ] **Step 1: Write the tests** in `tests/test_agent_service.py`, over `rig()`, with a salon "Rivers" of Hana and Tom made by `create_salon` (it starts paused) and a message sent with `parts.salons.send(salon.id, Post("Welcome."))`:
  - `test_the_name_is_locked_while_a_salon_with_messages_is_open` (RF 4): before the message, `name_lock(hana.id) is None`. After it, `name_lock` is `"The name is locked while Rivers is open: its messages carry it. Close it first."`; saving `HANA_FIELDS` with the name "Hana Sato" is refused with that text under `name` as its only error, and the stored name is unchanged; saving `HANA_FIELDS` itself is ok. After `close`, `name_lock` is None and the rename is ok.
  - `test_the_name_is_locked_from_the_first_beat` (RF 4): after `start_beat(salon.id)` and no message, `name_lock(hana.id) is not None`.
  - `test_a_reset_that_would_rename_is_refused_while_the_name_is_locked` (RF 4): Hana renamed to "Hana Sato" and Tom given other fields under his own name, both before the message. `reset(hana.id) == OrderResult(False, "Hana Sato is not reset: the first record has another name. Close Rivers first.")`, the name unchanged; `reset(tom.id).ok`.
  - `test_saving_in_a_running_salon_says_when_it_applies`: with the salon paused, the toast is `"Hana Okafor is saved."`; with it stored as `RUNNING_UNATTENDED` (`set_state`) and another role, `"Hana Okafor is saved. The change applies from the next call."`
- [ ] **Step 2: Run** them. Expected: FAIL (no `name_lock`; the reset goes through; the toast is the old one).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 4, logged, one at a time: the lock in `save` removed; the check in `reset` removed; the condition on a beat or a message removed, and each half of it; `PAUSED` taken out of `OPEN_STATES`. Each fails a test of this task.
- [ ] **Step 5: Commit** `git commit -m "Lock an agent's name while its salon is open"`.

---

### Task 4: What the salon page shows

**Files:**
- Create: `src/causeurs/rules/emoji.py`, `src/causeurs/store/views.py`
- Modify: `src/causeurs/facts/records.py`, `src/causeurs/services/salons.py`
- Test: `tests/test_emoji.py` (new), `tests/test_salon_view.py` (new)

**Interfaces:**
- `rules/emoji.py`, module docstring `Whether a message is emoji only, so the browser shows it larger.`: `is_emoji_only(text: str) -> bool`, docstring `At least one emoji, and nothing else but spaces and what joins emoji together.` Spaces, U+200D and U+FE0F are left out of account; at least one character must remain, and each must lie in one of these blocks, held in a named constant: U+2300–23FF, U+2600–27BF, U+2B00–2BFF, U+1F000–1FAFF.
- `facts/records.py`, at the end, frozen dataclasses with these docstrings:

```python
class ReactionFacts:
    """One emoji on a message, and who gave it, in order."""

    emoji: str
    names: tuple[str, ...]


class MessageView:
    """A message as the salon page shows it."""

    message: MessageFacts
    at: datetime
    quote: MessageFacts | None
    reactions: tuple[ReactionFacts, ...]
    emoji_only: bool


class ChangeView:
    """A change to the salon, as a line in the conversation."""

    seq: int
    change: SalonChange
    value: str
    at: datetime


class Seat:
    """An agent in the Side bar: its place in the cast, and its tokens in this salon by kind."""

    member: CastMember
    tokens: Mapping[UsageKind, int]


class SalonView:
    """Everything the salon page shows, as of one moment."""

    summary: SalonSummary
    last_event: int
    conversation: tuple[MessageView | ChangeView, ...]
    seats: tuple[Seat, ...]
    pause_reason: PauseReason | None
    gives_floor: bool
```

  `ChangeView.seq` is the salon event's number; `MessageFacts.seq` stays the message's. A quote that is not found is None. Reactions: one entry per emoji, in the order the emoji first came, its names in the order they came.
- `store/views.py`, module docstring `The salon's tables read for the browser: messages with their quotes and reactions, and the conversation in order.`:
  - `conversation(salon_id: int) -> list[MessageView | ChangeView]`: every message and every change to the salon, in the order of their salon events. Reactions are not entries of their own: they show on their message.
  - `entry(salon_id: int, event_seq: int) -> MessageView | ChangeView | None`: what that event shows now: its message, the message it reacts to (with all its reactions), or its change; None when there is no such event.
  - `last_event(salon_id: int) -> int`: the highest event number, 0 when there is none.
  - `tokens_by_agent(salon_id: int) -> dict[int, dict[UsageKind, int]]`: prompt plus completion tokens, every kind named, one query; an agent without a call is left out.
  - The number of queries does not grow with the number of messages (RF 5): quotes, mentions, reactions and names are each read for all of them at once.
- `services/salons.py`, after `summary`:
  - `view(self, salon_id: int) -> SalonView`, docstring `Everything the salon page shows; SalonNotFound when no salon has the id.` Its `seats` come from `seats`. `pause_reason`: the `reason` of the newest `StreamKind.SALON_STATE` entry, or None when it has none or there is no entry. `gives_floor`: whether the mode's preset (from the current options) has a `floor_rule` other than `"score"`.
  - `seats(self, salon_id: int) -> tuple[Seat, ...]`, docstring `The Side bar's agents, without reading the conversation.` The whole cast in `cast`'s order, snoozed ones included, with every kind at 0 for an agent without a call. (The Side bar is drawn again at every state and token count; the conversation is long.)
  - `entry(self, salon_id: int, event_seq: int) -> MessageView | ChangeView | None`, docstring `What one salon event shows in the conversation, as it is now.`

- [ ] **Step 1: Write the tests.**
  - `tests/test_emoji.py`, parametrized. `test_emoji_only`: `"🔥"`, `"👏👏 🎉"`, `"❤️"`, `"👍🏽"`, `"👩‍🔬"`, `"🇳🇴"`, `"☀"`. `test_not_emoji_only`: `""`, `"  "`, `"Yes 🔥"`, `"1"`, `"#"`, `"!"`, `"\u200d"`, `"©"`, `"→"`, `"───"`.
  - `tests/test_salon_view.py`, over a `SalonService` with a `RecordingHub` and an empty `ScriptedDirector`; messages, reactions and changes written straight in the store at `T0 + timedelta(minutes=5)`:
    - `test_the_conversation_is_in_order_with_quotes_and_reactions`: Sally says "Rivers own themselves."; the topic changes to "Who owns a river?"; Tom reacts 👏, Sally 🔥, then Sally 👏, all on message 1; Tom answers "🔥" quoting 1; the Chair says "Go on.". The conversation is message, `ChangeView(2, SalonChange.TOPIC, "Who owns a river?", <the time>)`, message, message. The first has its author's name, its time, no quote, and reactions `(ReactionFacts("👏", ("Tom Berg", "Sally Fisher")), ReactionFacts("🔥", ("Sally Fisher",)))`; the second quotes the first's `message`; `emoji_only` is False, True, False; the last is the Chair's; `last_event == 7`.
    - `test_an_entry_is_what_its_event_shows_now`: a message, a 👏 on it and a new goal are events 1, 2 and 3. `entry` 1 carries the reaction; `entry` 2 equals `entry` 1; `entry` 3 is the `ChangeView`; `entry` 4 is None.
    - `test_the_cast_with_its_tokens_by_kind`: two speaking calls (100 and 50 prompt tokens, 1 completion token each) and one guard call (7 and 1) of Sally's: her seat from `seats` has 152 speaking, 0 listening, 8 guard; Tom's are all 0; `view(...).seats` equals `seats(...)`.
    - `test_a_long_conversation_takes_no_more_queries` (RF 5): `database.execute_sql` (`causeurs.store.db`) wrapped by `monkeypatch` to count. `views.conversation` takes as many queries with 2 messages, a quote and a reaction as with 29 messages, each but the first quoting and each but the second reacted to.
    - `test_why_a_salon_paused`: `pause_reason` is `SALON_CAP` after `set_salon_state(PAUSED, PauseReason.SALON_CAP)`, None after `RUNNING`, and None after `PAUSED` without a reason.
    - `test_a_new_salon_has_no_pause_reason`: a paused salon with no entries: `(pause_reason, last_event, conversation) == (None, 0, ())`.
    - `test_where_the_chair_gives_the_floor`, parametrized: True for Town hall and Chair-led, False for Babylon, Free floor and Montaigne.
    - `test_an_unknown_salon_has_no_view`: `view(99)` raises `SalonNotFound`.
- [ ] **Step 2: Run** them. Expected: FAIL (`causeurs.rules.emoji` and `causeurs.store.views` cannot be imported).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 5, logged: the mentions read per message instead of all at once fails the query test.
- [ ] **Step 5: Commit** `git commit -m "Gather what the salon page shows"`.

---

### Task 5: Follow a salon, and stop on time

**Files:**
- Create: `src/causeurs/services/watch.py`
- Modify: `src/causeurs/services/salons.py`, `causeurs.sh`, `Dockerfile`
- Test: `tests/test_watch.py` (new), `tests/test_causeurs_sh.py`

**Interfaces:**
- `services/watch.py`. The order matters and the spike proved it, so here is the code:

```python
"""Following a running salon: what a browser missed, then everything as it happens."""

import asyncio
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager

from causeurs.hub import Hub, HubItem, SalonUpdate, Toast
from causeurs.store import salon as salon_store


class Watch:
    """One browser's view of one salon: every salon event once, in order, then live."""

    def __init__(self, salon_id: int, queue: asyncio.Queue[HubItem], after: int) -> None:
        self._salon_id = salon_id
        self._queue = queue
        self._last = after
        self._missed = deque(
            SalonUpdate(salon_id, event.seq, event.kind.value, dict(event.data))
            for event in salon_store.events_from(salon_id, after + 1)
        )

    async def next(self) -> HubItem:
        """The next item of this salon, or a toast; waits until there is one."""
        while True:
            item = self._missed.popleft() if self._missed else await self._queue.get()
            if isinstance(item, Toast):
                return item
            if item.salon_id != self._salon_id:
                continue
            if isinstance(item, SalonUpdate):
                if item.seq <= self._last:
                    continue
                self._last = item.seq
            return item


@contextmanager
def watching(hub: Hub, salon_id: int, after: int) -> Iterator[Watch]:
    """Subscribe first, then read what was missed, so nothing falls between the two."""
    queue = hub.subscribe()
    try:
        yield Watch(salon_id, queue, after)
    finally:
        hub.unsubscribe(queue)
```

- `services/salons.py`, after `entry`: `watch(self, salon_id: int, after: int) -> AbstractContextManager[Watch]`, docstring `Follow the salon: the events after that number, then everything as it happens.` It raises `SalonNotFound` when called, before anyone subscribes.
- `causeurs.sh` (`dev`) and `Dockerfile` (`CMD`): Uvicorn gets `--timeout-graceful-shutdown 3`. Without it an open salon page keeps the app from stopping.

- [ ] **Step 1: Write the tests.**
  - `tests/test_watch.py`, with a hub that counts and one helper to store a topic change and return it as it would be published:

```python
class CountingHub(Hub):
    """A hub that knows how many are subscribed."""

    def __init__(self) -> None:
        super().__init__()
        self.subscribed = 0

    def subscribe(self) -> asyncio.Queue[HubItem]:
        self.subscribed += 1
        return super().subscribe()

    def unsubscribe(self, queue: asyncio.Queue[HubItem]) -> None:
        self.subscribed -= 1
        super().unsubscribe(queue)


def change(salon: Salon, value: str) -> SalonUpdate:
    """Store a topic change and return it as it would be published."""
    event = add_salon_change(salon.id, SalonChange.TOPIC, value, T0)
    return SalonUpdate(salon.id, event.seq, event.kind.value, dict(event.data))
```

    Every `watch.next()` in a test is awaited through `asyncio.wait_for`, so a missing item fails the test instead of hanging it.
    - `test_what_was_missed_comes_first_and_once` (RF 6): three changes stored; inside `watch(salon.id, after=1)` the third is published again, then a fourth is stored and published. The next three items are exactly the second, the third and the fourth.
    - `test_an_event_stored_while_connecting_is_not_lost` (RF 6), with a hub of its own inside the test:

```python
    class StoringHub(CountingHub):
        """Stores and publishes an event just before somebody's queue is there."""

        def subscribe(self) -> asyncio.Queue[HubItem]:
            self.publish(change(salon, "just now"))
            return super().subscribe()
```

      Inside `watch(salon.id, after=0)` the first item is that event, and waiting 0.01 s for another raises `TimeoutError`.
    - `test_only_this_salon_and_toasts_come_through`: published in turn: a change and a status of another salon, a status of this one, a toast. The next two items are the last two.
    - `test_a_watcher_that_goes_away_leaves_no_subscriber` (RF 7): a task that awaits `watch.next()` inside `with salons.watch(...)`. After one `asyncio.sleep(0)`, `hub.subscribed == 1`; after the task is cancelled and awaited, 0.
    - `test_an_unknown_salon_cannot_be_watched`: `watch(99, after=0)` raises `SalonNotFound` without entering it, and `hub.subscribed == 0`.
  - `tests/test_causeurs_sh.py`, `test_an_open_page_does_not_keep_the_app_from_stopping`: `--timeout-graceful-shutdown` is in the text of both `causeurs.sh` and `Dockerfile`, followed by `3` (in the Dockerfile as the next quoted item).
- [ ] **Step 2: Run** them. Expected: FAIL (no `watch`; the option is in neither file).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 6 (the comparison `item.seq <= self._last` removed fails the first test; the missed events read before `hub.subscribe()` fails the second) and RF 7 (`unsubscribe` removed fails its test).
- [ ] **Step 5: Commit** `git commit -m "Follow a salon without losing or repeating anything"`.
- [ ] **Step 6: Report** on the note board: "Phase 4a: built", with the head commit and the last check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

Not the builder's. Listed so the phase is whole, and so the services above are known to suffice.

**One page, five states.** `GET /salons/{id}` renders `view()`. "Not started" is a paused salon at beat 0; if it has a pause reason (an error before the first beat), the reason shows there too.

| State | Conversation | Side bar | Main button | "More" menu |
|---|---|---|---|---|
| Not started | "Nobody has spoken yet." | the cast, nothing moving | Start | Close, Delete |
| Running | live, with the typing line | live states and tokens | Pause | Leave or Return, Close |
| Paused | everything so far, and the reason | the cast and its tokens, at rest | Resume | Close, Delete |
| Closed | all of it, to read | the cast and its tokens, at rest | Archive | Delete |
| Archived | all of it, to read, with today's read-only notice | the cast and its tokens, at rest | Restore | Delete |

- **Routes.** `PUT /salons/{id}/state` gains `running` (start, resume and return), `running_unattended` (leave) and `paused`. `PUT /salons/{id}/floor` takes an agent's id. `GET /salons/{id}/events?after=N` is the stream. All are `async`, so they run on the engine's event loop (decision 17). `GET /salons/{id}` becomes `async` too: on a worker thread an event could land between reading the last number and reading the messages, and show twice.
- **The stream**, in `web/live.py`: the start is `Last-Event-ID`, else `after`. It opens with the Side bar, the header and the typing line as they are now, so states and counters missed while away are right again; then one named fragment per item of `watch`. The Side bar is drawn from `seats()`, the header's counter from `summary()`; `view()`, which reads the whole conversation, only at the start of a page or a stream and when the salon's state changes. A message or a change is rendered from `entry()` and appended; a reaction re-renders its message in place. A comment line now and then keeps proxies from closing a quiet stream. Headers: `Cache-Control: no-store`, `X-Accel-Buffering: no`.
- **Reconnecting:** `app.js` sets `htmx.createEventSource` so a fresh connection carries the last number seen. While the connection is down the page says so.
- **Messages:** the author's hue, avatar, name and role, the time, the quote as a block that leads to its message, reactions with who gave them, emoji-only messages larger, a remark as the Rapporteur's, a change to the salon as a quiet line. Text is escaped. New messages scroll into view only when the reader is already at the end; otherwise a "New messages" button.
- **The Side bar:** per agent its avatar, name, state with icon and colour, a raised hand, its listening and speaking tokens, and Give the floor where `gives_floor` says so; below, the Rapporteur and the Chair. An offcanvas on a phone. No activity states when the salon is not running.
- **The typing line** names who is composing, with the pen stroke in their hues; still when the system asks for reduced motion.
- **Toasts** from the stream use the kinds the page knows: `success` becomes `ok`.
- **The agent builder** shows a locked name as read-only, with `name_lock`'s text.
- **The Close dialog:** "Nobody speaks in “…” again. If you may want to continue it, pause it instead. Reopening a closed salon comes in a later version."
- **Web tests:** every new route behind the gate (`GATED`); each state's buttons, and no others; a whole run with the fake client read from the stream; replay by `Last-Event-ID` and by `after`; escaping of message text, names and quotes; refusals as warning toasts. The design scan clean. Browser checks by the reviewer, then the owner, on phone and desktop widths, in both themes, and with the connection cut.
- **Docs:** the roadmap (*Now*, 4a done).
- **The container on the host:** secrets moved to the secret store command first; then `./causeurs.sh up`, a short salon with real models (the owner), pause, resume, leave, close; `./causeurs.sh down` with the page open ends within seconds.

**Left for 4b's plan:** a salon's token cap cannot be raised after it is created, so a salon paused at its cap pauses again as soon as it is resumed.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: Why a salon paused, and nobody left composing

- Built `PauseReason`, `texts/salon.py` `PAUSE_TEXTS`, `Recorder.set_salon_state(state, reason)` and `Recorder.settle()`, the six pause reasons, `settle()` in `pause_running_salons` for every salon and last in `_run`'s `finally` after the three fields are cleared, the error pause/toast only when still running, `_speak_all` waiting for every speaker, and `SalonNotFound` in `start`/`send`.
- Tests: `test_a_pause_by_the_engine_notes_its_reason`, `test_each_pause_notes_its_reason`, `test_no_agent_is_left_composing`, `test_an_error_while_settling_frees_the_running_salon`, `test_no_call_outlives_an_engine_stopped_by_an_error`, `test_an_error_after_a_close_leaves_the_salon_closed`, `test_an_unknown_salon_is_not_started_or_sent_orders`, `test_settle_returns_the_composing_to_listening`. No existing test changed.
- Commit: `Note why a salon paused and leave nobody composing`.
- Check: `./causeurs.sh check` exit=0 (770 passed); the golden test unchanged; catalogue at 198 settings.
- RF 1: fails with the reason removed at each call, one at a time: chair, budget, salon_cap, restart, error, beats_done. All restored.
- RF 2: fails with `settle()` removed from `_run`'s `finally`; fails with the start-up settle of every salon removed; fails with `settle()` moved before the three fields are cleared; fails with `return_exceptions=False` in `_speak_all`. All restored.
- Deviations: none. Open questions: none.

### Task 2: A given floor is taken

- Built `FLOOR_SPENT`; `_give_floor` takes the salon and its label, refuses a closed salon, refuses at the agent's token cap, resets a dozing agent's engagement and low streak, wakes a dozing or spent agent, then gives the floor; `_engage` keeps the floor agent awake.
- Tests: `test_the_floor_wakes_a_dozing_agent`, `test_the_floor_is_not_given_to_a_spent_agent`, `test_a_raised_cap_lets_a_spent_agent_take_the_floor`, `test_the_floor_is_not_given_in_a_closed_salon` in `tests/test_orders.py`; `test_the_agent_with_the_floor_does_not_doze` in `tests/test_listening.py`. No existing test changed.
- Commit: `Make sure a given floor is taken`.
- Check: `./causeurs.sh check` exit=0 (775 passed); the golden test unchanged; catalogue at 198 settings.
- RF 3: fails one at a time with the waking of a dozing agent removed (engagement reset), the waking of a spent one removed, the refusal at the cap removed, the refusal in a closed salon removed, the floor check in `_engage` removed. All restored.
- Deviations: none. Open questions: none.

### Task 3: A name is locked while its salon is open

- Built `salons_of`; `AGENT_SAVED_LIVE`, `NAME_LOCKED`, `RESET_NAME_LOCKED`; `RUNNING_STATES`/`OPEN_STATES`, `name_lock` with a private `_locked_salon`, the lock in `save` after the taken-name refusal, the live toast, and the rename check in `reset`.
- Tests: `test_the_name_is_locked_while_a_salon_with_messages_is_open`, `test_the_name_is_locked_from_the_first_beat`, `test_a_reset_that_would_rename_is_refused_while_the_name_is_locked`, `test_saving_in_a_running_salon_says_when_it_applies` in `tests/test_agent_service.py`. No existing test changed.
- Commit: `Lock an agent's name while its salon is open`.
- Check: `./causeurs.sh check` exit=0 (779 passed); the golden test unchanged; catalogue at 198 settings.
- RF 4: fails one at a time with the lock in `save` removed, the check in `reset` removed, the beat-or-message condition removed, the beat half removed, the message half removed, `PAUSED` taken out of `OPEN_STATES`. All restored.
- Deviations: none. Open questions: none.

### Task 4: What the salon page shows

- Built `rules/emoji.py` (`EMOJI_BLOCKS`, `is_emoji_only`); `ReactionFacts`, `MessageView`, `ChangeView`, `Seat`, `SalonView`; `store/views.py` (`conversation`, `entry`, `last_event`, `tokens_by_agent`); `SalonService.view`, `seats`, `entry`, with `_pause_reason`.
- Tests: `tests/test_emoji.py`; `test_the_conversation_is_in_order_with_quotes_and_reactions`, `test_an_entry_is_what_its_event_shows_now`, `test_the_cast_with_its_tokens_by_kind`, `test_a_long_conversation_takes_no_more_queries`, `test_why_a_salon_paused`, `test_a_new_salon_has_no_pause_reason`, `test_where_the_chair_gives_the_floor`, `test_an_unknown_salon_has_no_view` in `tests/test_salon_view.py`. No existing test changed.
- Commit: `Gather what the salon page shows`.
- Check: `./causeurs.sh check` exit=0 (808 passed); the golden test unchanged; catalogue at 198 settings.
- RF 5: fails with the mentions read per message instead of all at once. Restored.
- Deviations: none. Open questions: none.

### Task 5: Follow a salon, and stop on time

- Built `services/watch.py` as the plan's proven code; `SalonService.watch` checks the salon before returning `watching`; `--timeout-graceful-shutdown 3` in `causeurs.sh` (`dev`) and `Dockerfile` (`CMD`).
- Tests: `test_what_was_missed_comes_first_and_once`, `test_an_event_stored_while_connecting_is_not_lost`, `test_only_this_salon_and_toasts_come_through`, `test_a_watcher_that_goes_away_leaves_no_subscriber`, `test_an_unknown_salon_cannot_be_watched` in `tests/test_watch.py`; `test_an_open_page_does_not_keep_the_app_from_stopping` in `tests/test_causeurs_sh.py`. No existing test changed.
- Commit: `Follow a salon without losing or repeating anything`.
- Check: `./causeurs.sh check` exit=0 (814 passed); the golden test unchanged; catalogue at 198 settings.
- RF 6: fails with `item.seq <= self._last` removed; fails with the missed events read before `hub.subscribe()`. RF 7: fails with `hub.unsubscribe(queue)` removed. All restored.
- Deviations: none. Open questions: none.

### Review fixes: the guards the review found unproven

- Added tests only, no production changes: `test_two_salons_stay_apart`, `test_a_message_view_carries_its_mentions`, `test_the_chair_is_named_in_the_view`; `test_an_agent_outside_the_open_salon_is_not_locked`, `test_the_name_lock_names_the_first_open_salon_by_id`, `test_a_taken_name_wins_over_the_name_lock`; `test_an_unknown_salon_is_not_found_while_another_runs`; `test_a_failed_speaker_raises_after_the_slow_speaker_lands`; `test_a_failed_cut_in_raises_after_the_slow_cut_in_lands`; `test_a_pause_reason_is_published`; `"⌚"` and `"⭐"` in `test_emoji_only`. No existing assertion weakened.
- Commit: `Test the guards the review found unproven`.
- Check: `./causeurs.sh check` exit=0 (853 passed).
- Mutations, one at a time, all restored: removing the salon condition in `conversation`, `entry`, `last_event`, `tokens_by_agent`, and `_message_views`'s Message query each fails `test_two_salons_stay_apart`; `mention_ids=()` fails the mentions test; another Chair name fails the Chair test; dropping the agent condition in `salons_of` fails the outside-agent test; ordering `salons_of` by id descending fails the first-salon test; dropping `"name" not in errors` fails the taken-name test; looking up the salon after the running check fails the unknown-salon test; removing `raise outcome` fails the failed-speaker test (DID NOT RAISE, no hang); plain `asyncio.gather` for the second `_speak_all` fails the failed-cut-in test (slow message not stored, no hang); omitting the pause reason fails the recorder test; removing the U+2300 and U+2B00 blocks one at a time each fails `test_emoji_only`.
- Deviations: none. Open questions: none.
