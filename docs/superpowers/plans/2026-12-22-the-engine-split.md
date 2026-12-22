# The Engine Split — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First check that your copy of `main` is at the commit the start note on the note board names, then create the branch: `git fetch origin`, then `git switch --no-track -c engine-split origin/main`. Do Tasks 1 to 7 in order, one commit each. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit adds this file too. Report the check's exit code (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop.

**Goal:** `engine/salon_engine.py` (993 lines, one class with six jobs) becomes one module per job, before phase 5 adds to it. No feature, no change in how a salon behaves (finding F3).

**Architecture:** The parts share one `SalonContext` and are built by `SalonEngine`, which keeps the beat loop and stays the only way in. Speaking and listening need each other, so the engine hands each a function; neither imports the other.

**Tech Stack:** Python 3.11, asyncio, Peewee, pytest. No new dependency.

**Spec:** `docs/architecture-check.md` (F3), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (principles 5 to 7; decisions 6, 13, 15), `docs/roadmap.md` (*Between 4c and 5 — The engine split*).

## Settled with the owner (2026-12-22)

1. **The seven modules** in *File structure*, and what each holds.
2. **Three things written three times become one each:** making a call within the budget, what an action needs, what a prompt needs.
3. **Nothing old stays.** No method that only passes a call on, no second name for a thing that moved, no import kept for an old path. What a task moves, it removes from `salon_engine.py` in the same commit.
4. **The behaviour stays.** The golden test and the prompt tests do not change.

## The reviewer's calls (the owner may veto)

- **Thirteen lines in five test modules change,** because they look inside the engine: its private fields, its options and recorder, its logger's name, an import. Each is listed in its task. What they assert stays. (The first estimate, seven, missed six.)
- **Pin first, then move.** Breaking the seams of the trial showed seven behaviours no test held, and the plan's reader an eighth. Task 1 pins them on today's engine.
- **`context` and `listening` are public on the engine; the other parts are private.** Tests and the loop read the first two; nobody outside needs the rest.
- **One method only passes a call on:** `SalonEngine._wake_listeners` (Task 7). `Speaking` is built before the `Listening` it wakes, so something must stand between them.
- **A test holds the split** (`test_the_engines_parts_import_only_what_they_stand_on`, Task 7): the imports between the engine's modules are exactly those listed. A new edge is then a decision, not an accident.
- **Two orders inside the engine shift, unseen by a salon.** What a listen call cost is recorded just before its slot is given back, not just after: nothing awaits in between. An outburst reads its length limit once, together with its request, so a setting changed during the call reaches the next outburst, not half of this one.

## What the spike showed (2026-12-22)

The whole split was built on throwaway code against `main`. All 1,155 tests pass with the thirteen lines changed, and mypy and ruff are clean. 27 breaks at the seams: 18 fail an existing test, 7 fail only Task 1's tests, and 2 change nothing (with no guardrail on, the guard's reservation is 0; a listening prompt never shows the withheld note). The fresh reader of this plan found one more that no test held: an outburst told one length and held to another. Task 1 pins it too.

Lines after the split, as a measure and not a target: `context` 153, `budget` 139, `guarding` 119, `measuring` 100, `speaking` 183, `listening` 301, `salon_engine` 175.

## Global Constraints

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency.
- **The golden test (`tests/test_floor_golden.py`) and the prompt tests (`tests/test_prompt.py`, `tests/test_prompt_growth.py`, `tests/test_conversation.py`) do not change,** neither their files nor their results. Nor does `tests/test_engine_seams.py` after Task 1.
- **Move, do not rewrite.** A method's body moves as it is, apart from how it reaches the shared parts and where a task says otherwise. Its docstring, its comments, its log lines and its toasts keep their characters. A merged or new method has its docstring in *The new docstrings*; one that is not there needs none.
- Tests change only where a task names the line.
- Nothing outside `engine/` and `tests/` changes, except this file. `services/`, `web/` and `cli/` do not notice.
- Every module has `logger = logging.getLogger(__name__)` if it logs, and none if it does not.
- `Budget`, `Guard`, `Measuring`, `Speaking` and `Listening` store what they are given as `self._context`, `self._budget` and so on, and create nothing the engine could hand them. `SalonContext` makes the recorder and the ceiling, as the engine does today.

## Review Focus

Prove each by breaking, for a moment, the code it names, and log "RF n: fails with … changed". All tests are in `tests/test_engine_seams.py` unless another module is named.

1. **A turn's end wakes the listeners.** `test_a_message_is_heard_while_another_agent_still_writes`. Break: the call of `wake_listeners` in `Speaking.turn`.
2. **So does an outburst's.** `test_an_outburst_is_heard_while_another_agent_still_listens`. Break: the same call in `Speaking.burst_out`.
3. **A turn answers only what it had read, and the Chair is heard at once.** `test_the_chairs_message_is_heard_at_once_and_answered_later`. Break: `set_turn` given the newest number instead of `read_seq`; then the `listening.start()` in `SalonEngine.apply`.
4. **Every reservation is given back.** `test_reservations_are_released` and `test_a_turn_without_a_guard_call_releases_its_guard_part` (`tests/test_engine.py`). Break: the `release` in `Budget.verdict`; then the first one in `Guard.check`.
5. **New settings reach every part.** `test_speakers_are_told_the_ceiling_in_force` (`tests/test_arc_in_the_engine.py`) and `test_new_options_keep_the_ceiling` (`tests/test_engine.py`). Break: a `use_options` that does nothing; then one that takes the new options whole, ceiling included.
6. **A beat keeps the mode it began in.** `test_a_beat_keeps_the_mode_it_began_in`. Break: the turn (`_speak` in Task 2, `Speaking.turn` in Task 6) taking the preset from the context instead of its argument.
7. **An outburst is held to the length it was told, by the guard too.** `test_the_guard_is_not_asked_about_an_overlong_outburst` and `test_a_waiting_outburst_is_told_the_length_it_is_held_to`. Break: `agent.max_tokens` as the limit given to `Guard.check`; then the limit read before the slot.
8. **The hand reaches the prompts.** `test_a_raised_hand_is_told_until_the_floor_is_given`. Break: `hand_raised=False` in `SalonContext.prompt_input`.

## File structure

All in `src/causeurs/engine/`.

| Module | Holds | Imports from `engine/` |
|---|---|---|
| `context.py` (new) | `EngineDeps`, `EngineOptions`, `SalonContext`: what the parts share about one salon | `ceiling`, `recorder` |
| `budget.py` (new) | `Budget`: the token caps, the reservations, the calls and what they cost | `context`, `reply` |
| `guarding.py` (new) | `Withheld`, `Guard`: asks about a message, and keeps one out | `budget`, `context`, `reply` |
| `measuring.py` (new) | `Measuring`: the state per message, and the remark that is due | `context` |
| `speaking.py` (new) | `Speaking`: a turn, an interjection or an outburst, from prompt to stored message | `budget`, `ceiling`, `context`, `guarding`, `reply` |
| `listening.py` (new) | `Listening`: the listeners, engagement, dozing and waking | `budget`, `ceiling`, `context`, `reply` |
| `salon_engine.py` | `SalonEngine`: the beat loop, the stretch, the Chair's orders | all of the above but `ceiling` and `reply`, and `orders` |
| `ceiling.py`, `orders.py`, `recorder.py`, `reply.py` | Unchanged | |

## The new docstrings

| Method | Docstring |
|---|---|
| `SalonContext.prompt_input` | `What a prompt for the agent is built from: the salon as it is now. The rest of the cast is as the stretch began: later changes are in the conversation.` |
| `SalonContext.action_context` | `What the agent's actions are applied to: the salon and its awake cast as they are now.` |
| `Budget.reply` | `Make an agent's call, give its reservation back, and record what it cost and said.` |
| `Budget.verdict` | `Make a guard call about an agent's message, on the same terms.` |
| `Speaking.turn` | `One speaking turn: the salon as it is now, ended by the turn it is given.` |
| `Speaking.burst_out` | `_burst_out`'s own |
| `Speaking._compose` | `Make the call and ask the guard about its message; None when the call must not start. The request holds messages to read_seq.` |

Break a line where 100 characters ask for it.

---

### Task 1: Pin what holds between the parts

**Files:** new `tests/test_engine_seams.py`. No other file.

- [ ] Write the module exactly as below. All seven tests **pass** on today's engine: they pin what is there. If one fails, stop.
- [ ] Prove them on today's engine by breaking, for a moment: `self._kick()` in `_turn`, then in `_burst_out`, then in `apply`; `read_seq` in `_turn`'s `set_turn` (give it `salon_store.last_seq(self.salon_id)`); `hand_raised=False` in `_outburst_request`; `agent.max_tokens` as the limit in `_burst_out`'s call of `_check`; in `_speak`, `self.options.presets[salon.mode]` in place of `preset` in the `ActionContext`; in `_burst_out`, `outburst_max_tokens` read once before the slot and used for the guard's part, its check and `_land`. Each fails exactly one test. Log them.
- [ ] Check, log, commit: `Pin what holds between the engine's parts`.

```python
"""What holds between the engine's parts: who is woken when, and what a turn was given."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from factories import T0, make_agent, make_salon, member
from fakes import (
    FakeModelClient,
    ScriptedDirector,
    agent_name,
    is_listen_request,
    is_outburst_request,
)
from peewee import SqliteDatabase
from rigs import rig, with_director

from causeurs.engine.orders import Post, SetMode
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import Mode
from causeurs.prompts.settings import PromptSettings
from causeurs.store.salon import messages, set_hand
from causeurs.texts.prompt import HAND_UP


class HeldClient(FakeModelClient):
    """Holds the first call that fits: does something, lets everyone else go on, and notes who
    had listened by the time it answers."""

    def __init__(
        self,
        *args: Any,
        when: Callable[[ChatRequest], bool],
        act: Callable[[], object] = lambda: None,
        **more: Any,
    ) -> None:
        super().__init__(*args, **more)
        self._when, self._act, self._held = when, act, False
        self.listened: list[str] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not self._held and self._when(request):
            self._held = True
            self._act()
            for _ in range(50):
                await asyncio.sleep(0)
            self.listened = [agent_name(heard) for heard in self.listen_requests]
        return await super().chat(request)


def speaks(name: str) -> Callable[[ChatRequest], bool]:
    return lambda request: agent_name(request) == name and not is_listen_request(request)


def listens(name: str) -> Callable[[ChatRequest], bool]:
    return lambda request: agent_name(request) == name and is_listen_request(request)


def provoked(seq: int) -> str:
    """A listen reply whose report says the message challenged the agent."""
    report = {
        "message": seq,
        "relevance": 9,
        "challenged": True,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    return json.dumps({"reports": [report]})


async def test_a_message_is_heard_while_another_agent_still_writes(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(when=speaks("Tom Berg"))
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]]))

    await r.engine.run_beat()

    assert client.listened == ["Ida Holm"]


async def test_an_outburst_is_heard_while_another_agent_still_listens(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(when=listens("Ida Holm"), listen_scripts={"Tom Berg": [provoked(1)]})
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert client.listened == ["Tom Berg", "Sally Fisher"]


async def test_the_chairs_message_is_heard_at_once_and_answered_later(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = HeldClient(
        when=speaks("Sally Fisher"), act=lambda: r.engine.apply(Post("And @Sally?"))
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert [message.author_id for message in messages(salon.id)] == [None, sally.id]
    assert client.listened == ["Tom Berg"]
    assert member(salon.id, sally).turn_seq == 0


async def test_a_raised_hand_is_told_until_the_floor_is_given(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    for agent in (sally, tom):
        set_hand(salon.id, agent.id, T0)
    client = FakeModelClient(listen_scripts={"Tom Berg": [provoked(1)]})
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    turn, outburst = client.requests
    listening = next(item for item in client.listen_requests if agent_name(item) == "Tom Berg")
    assert is_outburst_request(outburst)
    assert HAND_UP not in turn.messages[2].content
    assert HAND_UP in listening.messages[2].content
    assert HAND_UP in outburst.messages[2].content


async def test_the_guard_is_not_asked_about_an_overlong_outburst(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', json.dumps({"message": "x" * 400})],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert len(client.requests) == 2
    assert len(client.guard_requests) == 1


async def test_a_waiting_outburst_is_told_the_length_it_is_held_to(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    options = replace(with_director(outburst_max=1), ceiling=1)
    longer = replace(options, prompt=PromptSettings(outburst_max_tokens=200))
    text = "x" * 400
    client = HeldClient(
        ['{"message": "First point."}', json.dumps({"message": text})],
        when=listens("Ida Holm"),
        act=lambda: r.engine.use_options(longer),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options)

    await r.engine.run(max_beats=1)

    assert "200 tokens" in client.requests[1].messages[2].content
    assert messages(salon.id)[-1].text == text


async def test_a_beat_keeps_the_mode_it_began_in(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(
        [
            '{"message": "First point."}',
            '{"message": "Second point."}',
            '{"message": "No, @Sally.", "mentions": ["Sally Fisher"]}',
        ],
        when=speaks("Ida Holm"),
        act=lambda: r.engine.apply(SetMode(Mode.CHAIR_LED)),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    options = with_director(interjection_max=1, outburst_max=0)
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [ida.id]]), options)

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id, tom.id]
    assert messages(salon.id)[-1].mention_ids == (sally.id,)
    assert member(salon.id, sally).hand_raised_at is None
```

### Task 2: What the parts share (`context.py`)

**Files:** new `engine/context.py`; `engine/salon_engine.py`, `engine/__init__.py`. Tests: `test_dashboard.py`, `test_engine.py`, `test_cast_changes.py`, `test_interruptions_in_the_engine.py`.

**Produces**, in `engine/context.py` (docstring: `What the engine's parts share about one salon: its facts as they are now, and who is busy.`):
- `EngineDeps` and `EngineOptions`, moved as they are. `engine/__init__.py` imports them from here, and `SalonEngine` from `salon_engine`.
- `SalonContext(salon_id: int, deps: EngineDeps, options: EngineOptions)`, docstring `One salon as the engine's parts see it. Its options may be replaced while it runs, so no part keeps a copy.` Attributes: `salon_id`, `deps`, `options`, `recorder` (a `Recorder`), `ceiling` (a `PriorityCeiling` of `options.ceiling`), `busy: set[int]`. Methods:

| Method | Is |
|---|---|
| `salon() -> SalonFacts` | `get_salon(self.salon_id)`; every `get_salon(self.salon_id)` of the engine becomes this, and every test of the state against `RUNNING_STATES` in `run` becomes `running()` |
| `running() -> bool` | `_running` |
| `member(agent_id: int) -> CastMember \| None` | `_member` |
| `awake_members() -> list[CastMember]` | the cast without the snoozed, written five times today |
| `preset(salon: SalonFacts) -> ModePreset` | `self.options.presets[salon.mode]` |
| `awake_state(agent_id: int) -> AgentState` | `_awake_state` |
| `length_limit(limit: int) -> int` | `_length_limit` |
| `prompt_input(agent: AgentFacts, withheld: GuardCategory \| None = None) -> PromptInput` | the three `PromptInput(...)`, with `_others` inside it: the salon as it is now, and the rest of the cast as the stretch began |
| `action_context(agent: AgentFacts, beat: int, preset: ModePreset, heard: Sequence[int] = ()) -> ActionContext` | the three `ActionContext(...)`: the salon and its awake cast as they are now |

- `engine/__init__.py`'s docstring becomes `The salon's engine: the beat loop, its parts, and the Chair's orders.`
- `SalonEngine` keeps `self.salon_id` (the services read it) and gains `self.context`. Its `options`, `recorder`, `deps`, `_ceiling` and `_busy` go. `use_options` replaces `self.context.options`, keeping the ceiling as today.
- `prompt_input` takes the hand from `member(agent.id)`. In `_speak` it came from the awake members; the two agree, since snoozing lowers the hand.
- In `_speak`, the `ActionContext` takes the `beat` and `preset` it was given, not the salon's own (RF 6).

- [ ] Change these test lines, and no others: in `test_dashboard.py`, `EngineOptions` is imported from `causeurs.engine` (it moves above the `causeurs.engine.orders` import; it already works, but mypy refuses the old path once the class has moved); in `test_engine.py`, `engine.options.` becomes `engine.context.options.` (2 lines); in `test_cast_changes.py`, `r.engine.recorder` becomes `r.engine.context.recorder` (2) and `engine._busy` becomes `engine.context.busy` (1); in `test_interruptions_in_the_engine.py`, `engine._busy` becomes `engine.context.busy` (1). See them fail, all but the import.
- [ ] Make the changes. Check, prove RF 5, 6 and 8, log, commit: `Give the engine's parts one view of their salon`.

### Task 3: The budget (`budget.py`)

**Files:** new `engine/budget.py`; `engine/salon_engine.py`.

**Produces** `Budget(context: SalonContext)` (module docstring: `What the salon's calls may spend: the token caps, the reservations, and what each call cost.`; class docstring: `Keeps one salon and its agents under their token caps, calls in flight included.`):

| Method | Is |
|---|---|
| `should_stop() -> bool`, `may_start(amount: int) -> bool`, `release(amount: int) -> None` | as today, without the underscore |
| `async reply(agent: AgentFacts, kind: UsageKind, request: ChatRequest, reserved: int) -> ReplyOutcome` | the clock, `get_reply`, the clock, `release(reserved)`, then `_after_call`, in that order |
| `async verdict(agent: AgentFacts, request: ChatRequest, reserved: int) -> VerdictOutcome` | the same around `get_verdict`: usage as `UsageKind.GUARD`, and the pause on a budget error |
| `at_cap(agent: AgentFacts) -> bool` | the comparison written three times today |
| `make_spent(agent: AgentFacts) -> None`, `refresh_spent() -> None` | as today, without the underscore |
| `_pause_at_cap(salon)`, `_pause_on_error(detail)` | `_pause_at_cap`, `_pause_on_budget` |

- The reservation count and the `RepairBudget` live in it. `_after_call` is gone: its lines are in `reply`, and what the two calls share in recording usage (nothing when all three counts are 0) is written once.
- `_turn`, `_burst_out`, `_listen_loop` and `_check` call it. `_heard` loses its `seconds` parameter, and its docstring becomes `Take in what the listen call said; return the message to burst out at, if any.`
- `SalonEngine` holds `self._budget`.

- [ ] Make the change; no test changes. Check, prove the first half of RF 4, log, commit: `Give the engine's token budget a module`.

### Task 4: The guard (`guarding.py`)

**Files:** new `engine/guarding.py`; `engine/salon_engine.py`.

**Produces** (module docstring: `The guard: asks about a message before it shows, and keeps out the one that breaks a rule.`):
- `Withheld`: `_Withheld` as it is, without the underscore.
- `Guard(context: SalonContext, budget: Budget)`, docstring `Checks one salon's messages against the guardrails that are on.` Methods: `part(limit: int) -> int` (`_guard_part`); `async check(agent, outcome, limit, reserved) -> Withheld | None` (`_check`); `withhold(agent, withheld) -> None` (`_withhold`); `note(agent) -> GuardCategory | None` (`_withheld_note`). Types as today.

- [ ] Make the change; no test changes. Check, prove the second half of RF 4, log, commit: `Give the guard a module`.

### Task 5: The measures (`measuring.py`)

**Files:** new `engine/measuring.py`; `engine/salon_engine.py`.

**Produces** `Measuring(context: SalonContext)` (module docstring: `The arc: measures the salon after each message, and makes the remark that is due.`; class docstring: `Keeps one salon's state per message, and the Rapporteur's remarks on it.`) with `measure() -> int | None` (`_measure`) and `take_stock() -> bool` (`_take_stock`).

The method and the rule it calls share a name, `measure`; inside the method, `measure(...)` is the rule.

- [ ] Make the change; no test changes. Check, log, commit: `Give the arc's measures a module`.

### Task 6: Speaking (`speaking.py`)

**Files:** new `engine/speaking.py`; `engine/salon_engine.py`.

**Produces** `Speaking(context: SalonContext, budget: Budget, guard: Guard, wake_listeners: Callable[[], None])` (module docstring: `Speaking: a turn, an interjection or an outburst, from the prompt to the stored message.`; class docstring: `Makes one salon's speaking calls. Whoever may have something new to hear is woken after.`):

- `async turn(agent: AgentFacts, beat: int, preset: ModePreset, cut_in_on: Sequence[int] = ()) -> None`: `_speak` and `_turn` in one. The request, the action context and `read_seq` are taken before the agent waits for its slot, as today, and **before the `try`**, which begins at the state `COMPOSING`: an error in the prompt neither empties `busy` nor wakes anyone, as today.
- `async burst_out(agent: AgentFacts, seq: int) -> None`: `_burst_out`, with `_outburst_request` inside it. The request, `read_seq` and `outburst_max_tokens` are read **inside** the slot, together, the last one once; the action context after the call. The `try` begins after the state `COMPOSING`, as today.
- `async _compose(agent, request, read_seq, limit) -> tuple[ReplyOutcome, Withheld | None] | None`: what the two share inside the slot, in this order: a snoozed agent, or a call the budget refuses, is set awake and the answer is None; else the call, `set_turn(..., read_seq)`, the guard's check. An outburst's request is thereby built before its snooze check; building it changes nothing.
- `_land(ctx, composed, limit, *, outburst)` and `_turn_failed`, as today; `composed` is the pair from `_compose`.
- `busy` is emptied by `turn` only: an outburst's agent stays busy until its listener ends.
- `SalonEngine` holds `self._speaking`; `_speak_all` stays in it. Until Task 7 it hands over `self._kick`; `_listen_loop` calls `self._speaking.burst_out`.

- [ ] Make the change; no test changes. Check, prove RF 1, 2, 6, 7 and the first half of 3, log, commit: `Give speaking a module`.

### Task 7: Listening (`listening.py`), and the split held by a test

**Files:** new `engine/listening.py`; `engine/salon_engine.py`. Tests: `test_layers.py`, `test_listening.py`, `test_interruptions_in_the_engine.py`.

**Produces** `Listening(context: SalonContext, budget: Budget, burst_out: Callable[[AgentFacts, int], Awaitable[None]])` (module docstring: `Listening: each awake member hears every message, and may doze, wake or burst out over it.`; class docstring: `Runs one salon's listeners, one task per member with something new to hear.`):
- `tasks: dict[int, asyncio.Task[None]]` (`_listeners`); `start() -> None` (`_kick`); `async wait() -> None` (`_wait_for_listeners`); `async finish() -> None`: the `if` and the `gather(..., return_exceptions=True)` at the end of `run`, docstring `Let the calls in flight end, whatever becomes of them.`
- Private, as today: `_wake_or_skip`, `_loop` (`_listen_loop`), `_heard`, `_outburst_target`, `_engage`, `_request` (`_listen_request`), `_unheard`, `_should_listen`.

`SalonEngine` then holds, and only holds: `salon_id`, `context`, `listening`, `_budget`, `_measuring`, `_speaking`; `use_options`, `run`, `run_beat`, `_speak_all`, `_cut_ins`, `_stretch`, `refresh_stretch`, `apply`; and `_wake_listeners`, one line that calls `self.listening.start()`. It is handed to `Speaking`, which is built before `Listening` is (a lambda would say the same, but ruff refuses it, PLW0108). The guard is a local name in `__init__`.

- [ ] Add the test below to the end of `tests/test_layers.py`, and see it fail.
- [ ] Change these test lines, and no others: in `test_listening.py`, `engine._listeners` becomes `engine.listening.tasks` (3 lines) and `logger="causeurs.engine.salon_engine"` becomes `logger="causeurs.engine.listening"` (2); in `test_interruptions_in_the_engine.py`, `engine._listeners` becomes `engine.listening.tasks` (1).
- [ ] Make the change. `git diff --stat origin/main -- src tests` names only `engine/` and the test modules this plan names. `salon_engine.py` has no logger, and no import it does not use.
- [ ] Check, prove the second half of RF 3, log, commit: `Give listening a module, and hold the engine's split by a test`.

```python
ENGINE_IMPORTS: dict[str, set[str]] = {
    "ceiling": set(),
    "reply": set(),
    "recorder": {"reply"},
    "orders": {"recorder"},
    "context": {"ceiling", "recorder"},
    "budget": {"context", "reply"},
    "guarding": {"budget", "context", "reply"},
    "measuring": {"context"},
    "speaking": {"budget", "ceiling", "context", "guarding", "reply"},
    "listening": {"budget", "ceiling", "context", "reply"},
    "salon_engine": {
        "budget", "context", "guarding", "listening", "measuring", "orders", "speaking",
    },
}  # fmt: skip


def _names(node: ast.Import | ast.ImportFrom) -> list[str]:
    """The modules an import names, in either of its forms."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    return [node.module] if node.module is not None else []


def test_the_engines_parts_import_only_what_they_stand_on() -> None:
    """Speaking and listening never import each other: the engine hands each what it needs."""
    found: dict[str, set[str]] = {}
    for path in (SRC / "engine").glob("*.py"):
        if path.stem == "__init__":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found[path.stem] = {
            name.removeprefix("causeurs.engine.")
            for node in ast.walk(tree)
            if isinstance(node, ast.Import | ast.ImportFrom)
            for name in _names(node)
            if name.startswith("causeurs.engine")
        }
    assert found == ENGINE_IMPORTS
```

## After Task 7: the reviewer

- The review: `docs/working-method.md`, step 8.
- `docs/architecture-check.md`: F3 is closed. Architecture decision 15: the engine's modules, and the function each of speaking and listening is handed. `docs/roadmap.md`: *Now*.
- The owner runs a salon on the host before the merge: real models, a provoked outburst, a pause and a resume.

## Progress log

### Task 1 — done (2026-12-22)

- Added `tests/test_engine_seams.py` exactly as in the plan; all 7 tests passed on today's engine.
- Breaks each failed exactly one test: `_kick` in `_turn` → `test_a_message_is_heard_while_another_agent_still_writes`; `_kick` in `_burst_out` → `test_an_outburst_is_heard_while_another_agent_still_listens`; `_kick` in `apply` → `test_the_chairs_message_is_heard_at_once_and_answered_later`; newest seq in `_turn`'s `set_turn` → the same Chairs test; `hand_raised=False` in `_outburst_request` → `test_a_raised_hand_is_told_until_the_floor_is_given`; `agent.max_tokens` as the guard limit in `_burst_out` → `test_the_guard_is_not_asked_about_an_overlong_outburst`; preset from the context in `_speak` → `test_a_beat_keeps_the_mode_it_began_in`; `outburst_max_tokens` read once before the slot → `test_a_waiting_outburst_is_told_the_length_it_is_held_to`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1162 passed).
- Commit: `Pin what holds between the engine's parts`.
- Deviation: none. Open questions: none.

### Task 2 — done (2026-12-22)

- Added `engine/context.py` with `EngineDeps`, `EngineOptions`, `SalonContext` (`salon`, `running`, `member`, `awake_members`, `preset`, `awake_state`, `length_limit`, `prompt_input`, `action_context`); removed those from `salon_engine.py` and pointed it at `self.context`; updated `engine/__init__.py`.
- Changed only the named test lines in `test_dashboard.py`, `test_engine.py`, `test_cast_changes.py`, `test_interruptions_in_the_engine.py`; they failed on `engine.context` before the change (the import already worked).
- RF 5: fails with `use_options` doing nothing (`test_speakers_are_told_the_ceiling_in_force`, `test_new_options_keep_the_ceiling`); fails with it taking the new options whole, ceiling included (`test_new_options_keep_the_ceiling`).
- RF 6: fails with `_speak` taking the preset from the context instead of its argument (`test_a_beat_keeps_the_mode_it_began_in`).
- RF 8: fails with `hand_raised=False` in `SalonContext.prompt_input` (`test_a_raised_hand_is_told_until_the_floor_is_given`).
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1162 passed).
- Commit: `Give the engine's parts one view of their salon`.
- Deviation: none. Open questions: none.

### Task 3 — done (2026-12-22)

- Added `engine/budget.py` with `Budget` (reservations, `RepairBudget`, `reply`, `verdict`, `at_cap`, `make_spent`, `refresh_spent`, cap pauses); removed the moved methods and `_after_call` from `salon_engine.py`; `SalonEngine` holds `self._budget`; `_heard` lost `seconds` and its docstring changed.
- RF 4 (first half): fails with `release` removed from `Budget.verdict` (`test_reservations_are_released`: `assert 2 == 5`; `test_a_turn_without_a_guard_call_releases_its_guard_part` still passes).
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1162 passed).
- Commit: `Give the engine's token budget a module`.
- Deviation: none. Open questions: none.

### Task 4 — done (2026-12-22)

- Added `engine/guarding.py` with `Withheld` and `Guard` (`part`, `check`, `withhold`, `note`); removed `_Withheld`, `_guard_part`, `_check`, `_withhold`, `_withheld_note` from `salon_engine.py`; `SalonEngine` holds `self._guard`; no test changes.
- RF 4 (second half): fails with the first `release` removed from `Guard.check` (`test_a_turn_without_a_guard_call_releases_its_guard_part` failed; `test_reservations_are_released` still passed).
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1162 passed).
- Commit: `Give the guard a module`.
- Deviation: none. Open questions: none.

### Task 5 — done (2026-12-22)

- Added `engine/measuring.py` with `Measuring` (`measure`, `take_stock`); removed `_measure`, `_take_stock` and the now-unused imports from `salon_engine.py`; `SalonEngine` holds `self._measuring`; no test changes.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1162 passed).
- Commit: `Give the arc's measures a module`.
- Deviation: none. Open questions: none.

### Task 6 — done (2026-12-22)

- Added `engine/speaking.py` with `Speaking` (`turn`, `burst_out`, `_compose`, `_land`, `_turn_failed`, `_outburst_request`); removed `_speak`, `_turn`, `_land`, `_turn_failed`, `_burst_out`, `_outburst_request` and now-unused imports from `salon_engine.py`; `SalonEngine` holds `self._speaking`, still hands over `self._kick`, and `_listen_loop` calls `self._speaking.burst_out`; no test changes.
- RF 1: fails with `wake_listeners()` removed from `Speaking.turn` (`test_a_message_is_heard_while_another_agent_still_writes`).
- RF 2: fails with `wake_listeners()` removed from `Speaking.burst_out` (`test_an_outburst_is_heard_while_another_agent_still_listens`).
- RF 6: fails with `Speaking.turn` taking the preset from the context (`test_a_beat_keeps_the_mode_it_began_in`).
- RF 7: fails with `agent.max_tokens` as the limit given to `Guard.check` (`test_the_guard_is_not_asked_about_an_overlong_outburst`); fails with `outburst_max_tokens` read before the slot (`test_a_waiting_outburst_is_told_the_length_it_is_held_to`).
- RF 3 (first half): fails with `set_turn` given `salon_store.last_seq` instead of `read_seq` (`test_the_chairs_message_is_heard_at_once_and_answered_later`).
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1162 passed).
- Commit: `Give speaking a module`; this log entry landed just after it (staged too late) in `Log the speaking split`.
- Deviation: none. Open questions: none.

### Task 7 — done (2026-12-22)

- Added `engine/listening.py` with `Listening` (`tasks`, `start`, `wait`, `finish`, `_wake_or_skip`, `_loop`, `_heard`, `_outburst_target`, `_engage`, `_request`, `_unheard`, `_should_listen`); removed the listener methods from `salon_engine.py`; `SalonEngine` holds only `salon_id`, `context`, `listening`, `_budget`, `_measuring`, `_speaking`, and its methods; `guard` is a local in `__init__`; `_wake_listeners` is handed to `Speaking`; `listening.start()` is called in `run_beat` and `apply`; no logger in `salon_engine.py`.
- Added `ENGINE_IMPORTS` and `test_the_engines_parts_import_only_what_they_stand_on` to `tests/test_layers.py`; saw it fail before the change; changed only the named lines in `test_listening.py` (3 `tasks`, 2 logger names) and `test_interruptions_in_the_engine.py` (1 `tasks`).
- RF 3 (second half): fails with `self.listening.start()` removed from `SalonEngine.apply` (`test_the_chairs_message_is_heard_at_once_and_answered_later`).
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1163 passed).
- Commit: `Give listening a module, and hold the engine's split by a test`.
- Deviation: none. Open questions: none.
