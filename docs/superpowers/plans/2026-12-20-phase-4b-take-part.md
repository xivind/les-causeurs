# Phase 4b: Take Part — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First create the branch `phase-4b-take-part` from `main` (`git switch -c phase-4b-take-part`). Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. You build Tasks 1 to 6 only: everything under *The screens* is the reviewer's.

**Goal:** The Chair takes part from the salon page: posts, mentions, quotes and reacts, changes the topic, goal and mode, invites, snoozes and wakes agents, and raises the salon's limits, also while the salon runs. Below the screens, what this plan has the builder build: the missing orders, the Chair's reactions in the database, a cast that can change without breaking any agent's cached prompt, and an engine that lets a snoozed agent rest.

**Architecture:** Every move is an order (decision 17), applied by `engine/orders.py` whether an engine runs or not. A change to the cast reaches the agents as an entry in the conversation; the salon section of the prompt keeps naming the cast as it was when the stretch began (decision 6), so the stretch now stores who was there. Which agents a text mentions is a pure rule, `rules/mentions.py`, shared by the order and by the screen that highlights them.

**Tech Stack:** Python 3.11, Peewee 4, pytest with pytest-asyncio (auto mode). No new dependency. One migration step.

**Spec:** `docs/superpowers/specs/2026-12-04-les-causeurs-design.md` (*Salons and their lifecycle*, *Agents*, *The Chair*), `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (decisions 6, 15, 16, 17), `docs/style-guide.md`, `docs/roadmap.md` (*Phase 4*), `CLAUDE.md`.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency. One migration step: `SCHEMA_VERSION` goes from 5 to 6 in Task 1 and stays there.
- No test calls a real model. Tests use `FakeModelClient`, `FakeClock`, `ScriptedDirector`, a seeded `random.Random`.
- The layers (decision 15) as `tests/test_layers.py` enforces them. Only `causeurs.store` imports `peewee`. Imports inside `causeurs` are absolute. No new top-level package.
- **The golden test** (`tests/test_floor_golden.py`) does not change in any task, and the catalogue keeps its 198 settings. If either moves, stop and log it.
- **Every number is a named field or constant**, never a literal in the logic (ruff PLR2004).
- Exact texts (messages, keys, docstrings given here) are exact, character for character.
- Every function, tests included, has type hints; a docstring for every module and for any function whose purpose is not obvious from its name. At most 5 parameters per function (not counting `self`), 12 branches and 6 returns (ruff).
- `# type: ignore` and `# noqa` only with a reason on the same line.
- Tests import helpers as `from fakes import ...` and `from factories import ...`; a test module never imports from another test module.
- **Existing tests change only where a task names them.** If any other existing test fails, stop and log it.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, remove for a moment the code its Review Focus line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … removed". A Review Focus test that still passes with its code removed tests nothing: stop and log it.
- No new command in `cli/`; the existing `python -m` tests keep passing. Nothing in `web/` changes.

## Settled with the owner (2026-12-20)

- **An agent invited late, or woken from snooze, reads what everyone else reads:** the conversation from the stretch's start, as part of its first call, at most about 7,000 tokens. It makes no calls to catch up. Today a woken agent would first listen to the last five messages it missed.
- It usually speaks next, since the Director counts the messages it has not spoken in. Kept: it works as an entrance.
- **The agent limit counts the agents awake.** The setting called *Most agents* until now is renamed *Agent limit* wherever the Chair sees it; in the code it stays `max_agents`. Inviting past it, or waking one past it, is refused until the Chair raises it, in the same place as the token cap.
- **Every one of these moves works in a paused salon;** none calls a model until it resumes. (Changed after the owner's run: posting and reacting need a running salon.) A closed salon refuses them all.
- **One Salon settings panel**, opened from More: topic, goal, mode, agent limit, token cap. The cast is handled in the Side bar.
- **An agent snoozed while it writes finishes that message**, then rests. Its hand goes down, and a floor given to it is taken back.
- **A reaction cannot be taken back:** the agents may have read it.
- **Snoozing may leave fewer than two agents awake:** a warning, not a refusal.
- **Changes before the first Start are not announced** in the conversation: they are how the salon begins.
- The builder builds the services (Tasks 1 to 6), the reviewer the screens.

**Calls the reviewer made inside those** (the owner may veto in review):

1. "Before the first Start" means: paused, no beat, no message. Once the Chair has posted, a change is announced.
2. The token cap may be lowered too, but not to what the salon has already used or less.
3. The agent limit may be lowered, but not below the number awake.
4. A snoozed agent that was dozing wakes refreshed, as one given the floor does. One that had spent its own cap wakes still spent.
5. An empty topic is allowed, and the agents are told it was cleared, as with the goal.
6. @-mentions in the Chair's message are read from its text: `@` and a full or first name, case ignored. When two agents share the first name, it means both, as for the agents. A snoozed agent is not mentioned.
7. The Chair may react to any message, its own too, and give one message several emoji, each once.
8. Raising a limit does not resume a paused salon; the Chair presses Resume.
9. Pausing and resuming brings the salon section up to date, as it does today for the topic and the goal, so a cast changed in between costs each agent one prompt read without the cache. Only a change while the salon runs costs nothing.
10. When the cap is lowered, calls already in flight may land a little above the new one; nothing new starts.
11. A limit that is not a number, or out of bounds, is refused for that reason in any salon, a closed one too. The page offers no limits there.

## What the spike showed (2026-12-20)

On throwaway code, against the whole test suite:

- **Today a cast change breaks every agent's cached prompt.** The salon section names the cast, and it stands before the conversation. With the cast stored in the stretch, each prompt still starts with the one before across an invitation, a snooze and a waking.
- What one call reads, by the app's own prompt builder (six agents, messages of about 110 tokens): 2,400 tokens after 10 messages, 5,900 after 40, at most 7,000 at 49, and 4,200 once the older part is dropped.
- Peewee's `drop_not_null` leaves the table's SQL a space different from a fresh one, and `test_migrating_an_empty_database_matches_the_tables` fails. Step 6 is frozen SQL, given in Task 1.
- An agent can be snoozed at five moments that matter: while its call waits for a slot, while it writes, while it listens, between its outburst being granted and starting, and between being picked to cut in and cutting in. Each needs its own guard (Task 6).

## File structure

| Path | Layer | Responsibility |
|---|---|---|
| `src/causeurs/store/migrations.py` | infrastructure | Step 6 |
| `src/causeurs/store/salon.py` | infrastructure | The Chair's reactions; `stretch_cast`; the limits; snoozing; hearing never taken back |
| `src/causeurs/store/views.py` | infrastructure | The Chair's name on a reaction |
| `src/causeurs/facts/enums.py`, `records.py` | domain | Three `SalonChange` values; `Stretch.cast_ids` |
| `src/causeurs/rules/mentions.py` (new) | domain | `MentionSpan`, `find_mentions` |
| `src/causeurs/texts/prompt.py`, `toasts.py`, `settings.py` | domain | The texts |
| `src/causeurs/prompts/builder.py`, `conversation.py` | domain | `introduced`; the new entries |
| `src/causeurs/engine/orders.py` | application | The orders |
| `src/causeurs/engine/recorder.py` | application | `invite`, `set_snoozed`, `settings_changed` |
| `src/causeurs/engine/salon_engine.py` | application | The cast of the stretch; a snoozed agent rests |
| `src/causeurs/services/salons.py` | application | `invitable`, `set_token_cap`, `set_max_agents` |
| `tests/test_taking_part.py` (new) | — | The orders and services of Tasks 1 to 4 |
| `tests/test_cast_changes.py` (new) | — | The running engine, Tasks 5 and 6 |

## Review Focus

1. **The Chair's reactions are stored once, shown with the agents', and no old reaction is lost.** Tests in Task 1. Guards: the copy of the rows in step 6, the null comparison in `add_reaction`, the outer join in `views.py`.
2. **A closed salon refuses every move, before any other reason.** Test in Task 2. Guard: the one check in `apply_order`.
3. **A change is announced once the salon has started, and never before.** Test in Task 2. Guards: each of the three conditions in `_announce`.
4. **The limits hold: nobody joins or wakes past the agent limit, and no cap is set at or below what is spent.** Tests in Tasks 3 and 4. Guards: the two uses of the cast check, `_awake` leaving out the snoozed, the two comparisons.
5. **Two salons are kept apart.** Tests in Tasks 1, 3 and 4. Guards: the salon condition in every new update of `store/salon.py`.
6. **No cast change breaks a cached prompt.** Tests in Task 5. Guards: `_others` reading the stretch, `cast_ids` holding the agents awake.
7. **Nobody catches up.** Tests in Tasks 4, 5 and 6. Guards: `set_heard` in `_wake`, the condition on `heard_seq` in `set_heard`.
8. **A snoozed agent starts nothing.** Tests in Task 6. Guards: the seven named there.

---

### Task 1: The Chair reacts

**Files:**
- Create: `tests/test_taking_part.py`
- Modify: `src/causeurs/store/migrations.py`, `src/causeurs/store/salon.py`, `src/causeurs/store/views.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/orders.py`, `src/causeurs/texts/toasts.py`
- Test: `tests/test_taking_part.py`, `tests/test_migrations.py`

**Interfaces:**
- `store/salon.py`: `Reaction.author` becomes `ForeignKeyField(Agent, null=True)`; `Salon` gains, last, `stretch_cast = TextField(default="[]")` (used from Task 5). `add_reaction(..., author: AgentFacts | None, ...)`: None is the Chair. The event's data then has `"author_id": None` and `"author_name": CHAIR_NAME`. SQLite's unique index does not see two nulls as equal, so the check for an existing reaction must ask for a null author itself (`Reaction.author.is_null()`).
- `store/views.py`: the reactions of a message include the Chair's, under the name `CHAIR_NAME`, in the order they were given.
- `engine/recorder.py`: `add_reaction(self, message_seq: int, author: AgentFacts | None, emoji: str) -> bool`.
- `engine/orders.py`: frozen dataclass `React` with `message_seq: int` and `emoji: str`, in `Order`. The emoji is stripped. Refused, in this order: a message this salon does not have, `MESSAGE_UNKNOWN`; text that `is_emoji` (`causeurs.actions.reactions`) does not accept, `NOT_AN_EMOJI`; an emoji the Chair already gave that message, `ALREADY_REACTED`. Else `OrderResult(True, REACTED)`.
- `texts/toasts.py`, after `WRITE_FIRST`:

```python
REACTED = "Your reaction is added."
ALREADY_REACTED = "You already gave that message {emoji}."
NOT_AN_EMOJI = "Pick an emoji."
MESSAGE_UNKNOWN = "That message is not in this salon."
```

- `store/migrations.py`: `_step_6` runs `STEP_6_SQL`, then adds the column `stretch_cast` to `salon` with `migrator.add_column` and `TextField(default="[]")`. The SQL, proven in the spike:

```python
STEP_6_SQL: tuple[str, ...] = (
    (
        'CREATE TABLE "reaction_new" ("id" INTEGER NOT NULL PRIMARY KEY, '
        '"message_id" INTEGER NOT NULL, "author_id" INTEGER, '
        '"emoji" VARCHAR(255) NOT NULL, "created_at" TEXT NOT NULL, '
        'FOREIGN KEY ("message_id") REFERENCES "message" ("id") ON DELETE CASCADE, '
        'FOREIGN KEY ("author_id") REFERENCES "agent" ("id"))'
    ),
    (
        'INSERT INTO "reaction_new" ("id", "message_id", "author_id", "emoji", "created_at") '
        'SELECT "id", "message_id", "author_id", "emoji", "created_at" FROM "reaction"'
    ),
    ('DROP TABLE "reaction"'),
    ('ALTER TABLE "reaction_new" RENAME TO "reaction"'),
    ('CREATE INDEX "reaction_message_id" ON "reaction" ("message_id")'),
    ('CREATE INDEX "reaction_author_id" ON "reaction" ("author_id")'),
    (
        'CREATE UNIQUE INDEX "reaction_message_id_author_id_emoji" ON "reaction" '
        '("message_id", "author_id", "emoji")'
    ),
)
```

- [ ] **Step 1: Write the tests.**
  - `tests/test_migrations.py`, **existing tests that change**, in their numbers only: `test_step_4_adds_the_arcstate_table`, `test_step_5_gives_members_a_hue_and_a_first_record`, `test_step_5_matches_the_blueprint` and `test_step_3_adds_settings_max_agents_and_the_built_in_agents` expect `migrate(db) == 6`; `test_a_newer_database_is_refused` stores version 7 and expects `"The database is at schema version 7, newer than this app (6). Use a newer version of the app."`
  - `tests/test_migrations.py`, `test_step_6_keeps_reactions_and_lets_the_chair_react` (RF 1): `_a_version_4_database()` brought to version 5 (`STEPS[:5]`, as the helpers do), with a message 1 by agent 1 in salon 1 and a reaction with id 7 by agent 9, "👏". With foreign keys on, `migrate(db) == 6`. `SELECT * FROM reaction` is that one row, unchanged; `stretch_cast` of the salon is `"[]"`; a reaction with a null author is accepted; deleting the message deletes both.
  - `tests/test_taking_part.py`, module docstring `The Chair takes part: reactions, mentions in the text, the cast and the limits, as orders.` A helper `send(salon, order)` that applies the order with `apply_order`, a `Recorder` over a `RecordingHub` and `PRESETS`, and returns the result and the hub.
    - `test_the_chair_reacts` (RF 1, RF 5), parametrized over a running and a paused salon: two salons with the same agent, one message in each, and the agent's own "👏" on the first. `React(1, " 👏 ")` gives `OrderResult(True, "Your reaction is added.")` and publishes one `SalonUpdate` of kind `"reaction"`. `SalonService.view` shows `ReactionFacts("👏", ("Sally Fisher", "The Chair"))` on the first salon's message and no reactions on the other's. The same again: `OrderResult(False, "You already gave that message 👏.")`; "🔥" is ok; `React(1, "yes")`: `OrderResult(False, "Pick an emoji.")`; `React(9, "yes")`: `OrderResult(False, "That message is not in this salon.")`.
- [ ] **Step 2: Run** them. Expected: FAIL (no `React`; the version is 5).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; `test_migrating_an_empty_database_matches_the_tables` passes unchanged. Prove RF 1, logged, one at a time: the `INSERT … SELECT` removed from step 6; the null comparison replaced by `Reaction.author == -1`; the outer join made an inner one.
- [ ] **Step 5: Commit** `git commit -m "Let the Chair react"`.

---

### Task 2: The Chair's moves, closed and not yet started

**Files:**
- Create: `src/causeurs/rules/mentions.py`
- Modify: `src/causeurs/engine/orders.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/prompts/conversation.py`, `src/causeurs/texts/prompt.py`, `src/causeurs/texts/toasts.py`
- Test: `tests/test_taking_part.py`, `tests/test_conversation.py`

**Interfaces:**
- `rules/mentions.py`, module docstring `Which agents a text addresses with @, and where.`:
  - frozen dataclass `MentionSpan`, docstring `Where a text names agents with @: text[start:end], and the agents it may mean.`: `start: int`, `end: int`, `agent_ids: tuple[int, ...]`.
  - `find_mentions(text: str, agents: Sequence[AgentFacts]) -> list[MentionSpan]`, docstring `Every @ followed by a full name or a first name, ignoring case; a full name goes first.` A first name is the name up to its first space. No letter, digit or underscore stands right before the `@` or right after the name. The longest name that fits wins. `agent_ids` holds every agent whose full name or first name that is, in the order given: with the agents "Ida" and "Ida Holm", `@Ida` may mean both. Build the pattern from the names as written and look the match up by `casefold()`: a pattern of folded names never finds "Groß". The span covers the `@` and the name.
- `engine/orders.py`:
  - `apply_order`: `Pause`, `Close`, `Leave` and `Return` as today. Every other order in a closed salon: `OrderResult(False, SALON_CLOSED)` with the label, before anything else is looked at, nothing stored or published; the check in `_give_floor` goes. (ruff allows 12 branches and 6 returns: split the dispatch into private functions by kind of move.)
  - `_post`: the mentioned agents are those `find_mentions` finds in the text among the cast that is not snoozed, and those `order.mentions` names as today, each once, in the cast's order.
  - `_announce(recorder: Recorder, salon: SalonFacts, change: SalonChange, value: str) -> None`, docstring `Tell the agents of a change; before the salon has started there is nobody to tell.` It writes the salon change when the salon is in `RUNNING_STATES`, or has had a beat (`beat > 0`), or has a message (`last_seq > 0`). `_set_topic`, `_set_mode` and `_set_goal` use it.
  - `_set_topic` to an empty topic: `OrderResult(True, TOPIC_CLEARED_RESULT)`.
  - `_set_topic`, `_set_mode` and `_set_goal` store the value, then call `recorder.settings_changed()`, then `_announce`: the status goes out whether the change is announced or not.
- `engine/recorder.py`: `settings_changed(self) -> None`, docstring `Tell the screens that the salon's topic, goal, mode or limits are new.` It publishes `StatusUpdate(salon_id, "settings", {})`.
- `texts/toasts.py`, after `TOPIC_SAME`: `TOPIC_CLEARED_RESULT = "The topic is cleared."`
- `texts/prompt.py`, after `GOAL_CLEARED`: `TOPIC_CLEARED = "(The Chair cleared the topic.)"`; `render_entry` uses it for a topic change with an empty value.

- [ ] **Step 1: Write the tests.** In `tests/test_taking_part.py`:
  - `test_a_closed_salon_refuses_every_move` (RF 2): a closed salon. Each order is one that another reason would refuse too, or nearly: `Post("")`, `React(9, "x")`, `SetTopic` with the topic it has, `SetMode` with the mode it has, `SetGoal("")`, `GiveFloor(99)`. Each gives `OrderResult(False, "The triangle of meaning is closed.")` and publishes nothing; the salon has no events. Tasks 3 and 4 add their orders to the list.
  - `test_before_the_start_nothing_is_announced` (RF 3): a paused salon at beat 0. `SetTopic("Rivers")`, `SetGoal("A map")`, `SetMode(Mode.MONTAIGNE)`: each is ok and publishes something, and the salon has no events. Then `Post("Welcome.")` and `SetTopic("Lakes")`: the topic is announced. In another paused salon with `beat=1` and no message, `SetTopic("Seas")` is announced. (That a running salon at beat 0 announces is in `tests/test_orders.py` today.)
  - `test_the_topic_is_cleared`: `SetTopic("  ")` gives `OrderResult(True, "The topic is cleared.")` and one change, topic, with the value `""`.
  - `test_mentions_are_read_from_the_text`: Sally, Tom and Ida, Ida's invitation stored as snoozed. `Post("@tom berg, and @Ida: what does @Sally, think?")` mentions Sally and Tom, in that order.
  - `test_find_mentions`, parametrized, with the agents Eva Lindqvist, Eva Holm, Tom Berg, Åse Dahl, Jan Groß, Ida and Ida Holm; each case gives the text of each span and how many agents it may mean: `"@Eva, you?"` → `@Eva`, 2; `"ask @EVA LINDQVIST now"` → `@EVA LINDQVIST`, 1; `"@Evangeline"` → none; `"mail me@Tom.example"` → none; `"@Tom's and @tom."` → `@Tom`, 1 and `@tom`, 1; `"@Åse!"` → `@Åse`, 1; `"@JAN GROß?"` → `@JAN GROß`, 1; `"@Ida"` → `@Ida`, 2; `"@Nobody"` → none; `"Eva"` → none. With no agents: none.

  In `tests/test_conversation.py`, `test_a_cleared_topic_is_said_as_such`: a topic change with the value `""` renders as `"(The Chair cleared the topic.)"`.
- [ ] **Step 2: Run** them. Expected: FAIL (a closed salon takes the post; changes are announced; no `rules.mentions`).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; `tests/test_orders.py` and `test_send_without_an_engine_uses_the_store` pass unchanged. Prove, logged, one at a time: RF 2 (the check removed); RF 3 (the beat condition, the message condition, then the whole condition removed; the running condition removed fails a test in `tests/test_orders.py`).
- [ ] **Step 5: Commit** `git commit -m "Refuse moves in a closed salon and read mentions from the text"`.

---

### Task 3: The salon's limits

**Files:**
- Modify: `src/causeurs/store/salon.py`, `src/causeurs/engine/orders.py`, `src/causeurs/services/salons.py`, `src/causeurs/texts/toasts.py`, `src/causeurs/texts/settings.py`
- Test: `tests/test_taking_part.py`, `tests/test_services.py`

**Interfaces:**
- `store/salon.py`, after `set_goal`: `set_token_cap(salon_id: int, token_cap: int) -> None` and `set_max_agents(salon_id: int, max_agents: int) -> None`.
- `engine/orders.py`: frozen dataclasses `SetTokenCap` (`token_cap: int`) and `SetMaxAgents` (`max_agents: int`), in `Order`. `_awake(salon_id: int) -> int`, docstring `How many of the cast are not snoozed: what the salon's agent limit counts.` Refusals, in this order; then the value is stored, `settings_changed()` is called, and nothing is announced: agents never see their limits.
  - `SetTokenCap`: the cap it has, `TOKEN_CAP_SAME`; a cap at or below the salon's tokens (`salon_tokens`), `TOKEN_CAP_SPENT`; else `TOKEN_CAP_SET`. `{tokens}` and `{cap}` with thousands commas.
  - `SetMaxAgents`: the number it has, `MAX_AGENTS_SAME`; a number below `_awake`, `MAX_AGENTS_FEWER`; else `MAX_AGENTS_SET`.
- `texts/toasts.py`, after `MODE_SAME`:

```python
TOKEN_CAP_SET = "{label} may now use {cap} tokens."
TOKEN_CAP_SAME = "{label} already has that token cap."
TOKEN_CAP_SPENT = "{label} has already used {tokens} tokens. Set a higher cap."
MAX_AGENTS_SET = "{label} now takes at most {max_agents} agents awake."
MAX_AGENTS_SAME = "{label} already has that agent limit."
MAX_AGENTS_FEWER = "{label} has {count} agents awake. Snooze some first."
```

- `texts/settings.py`: the label of `salon.max_agents` becomes `"Agent limit"`, and its help `"The most agents awake in a new salon; each one adds a listen call to every message."`
- `services/salons.py`, before `retune`:
  - `set_token_cap(self, salon_id: int, text: str) -> OrderResult`, docstring `Change the salon's token cap to what the Chair typed.`
  - `set_max_agents(self, salon_id: int, text: str) -> OrderResult`, docstring `Change the salon's agent limit to what the Chair typed.`
  - Both: an unknown salon raises `SalonNotFound` first; the text goes through `check_value` with `salon.token_cap` or `salon.max_agents`, and a `SettingRefused` becomes `OrderResult(False, str(refused))`; else the order goes through `send`.

- [ ] **Step 1: Write the tests** in `tests/test_taking_part.py`:
  - `test_the_limits_change` (RF 4, RF 5): a salon of Sally, Tom and Ida, Ida stored as snoozed, with 20,000 tokens recorded; another salon with 90,000. In this order: `SetTokenCap(20_001)` → `OrderResult(True, "The triangle of meaning may now use 20,001 tokens.")`, its status updates exactly `("settings", {})`; the same again → `OrderResult(False, "The triangle of meaning already has that token cap.")`; `SetTokenCap(20_000)` → `OrderResult(False, "The triangle of meaning has already used 20,000 tokens. Set a higher cap.")`; `SetMaxAgents(2)` → `OrderResult(True, "The triangle of meaning now takes at most 2 agents awake.")`; the same again → `OrderResult(False, "The triangle of meaning already has that agent limit.")`; `SetMaxAgents(1)` → `OrderResult(False, "The triangle of meaning has 2 agents awake. Snooze some first.")`. The salon stores 20,001 and 2, the other still 500,000 and 6; no change is announced.
  - `test_the_limits_as_typed`: through the service, `" 600000 "` and `"8"` are ok and stored. The cap `"lots"` gives `OrderResult(False, "Salon token cap must be a whole number.")`; the cap `"9999"` and the number `"21"` are refused. For salon 99 and the text `"lots"`, both raise `SalonNotFound`.
  - `tests/test_services.py`, **one existing test changes**, in one text: `test_refused_fields_store_nothing` expects `"Agent limit must be from 2 to 20."`
  - `SetTokenCap(500_000)` and `SetMaxAgents(6)`, the values the salon has, join the list in `test_a_closed_salon_refuses_every_move`.
- [ ] **Step 2: Run** them. Expected: FAIL (no such orders).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; 198 settings. Prove, logged, one at a time: RF 4 (`<=` made `<` for the cap; `<` made `<=` for the agent limit; `_awake` counting the snoozed) and RF 5 (the salon condition removed from each of the two updates).
- [ ] **Step 5: Commit** `git commit -m "Let the Chair change a salon's limits"`.

---

### Task 4: Invite, snooze, wake

**Files:**
- Modify: `src/causeurs/facts/enums.py`, `src/causeurs/store/salon.py`, `src/causeurs/engine/recorder.py`, `src/causeurs/engine/orders.py`, `src/causeurs/prompts/builder.py`, `src/causeurs/prompts/conversation.py`, `src/causeurs/services/salons.py`, `src/causeurs/texts/prompt.py`, `src/causeurs/texts/toasts.py`
- Test: `tests/test_taking_part.py`, `tests/test_conversation.py`

**Interfaces:**
- `facts/enums.py`: `SalonChange` gains, last, `INVITED = "invited"`, `SNOOZED = "snoozed"`, `WOKEN = "woken"`.
- `texts/prompt.py`, in `CHANGE_TEXTS`: `INVITED: "(The Chair invited {value}.)"`, `SNOOZED: "({value} is sitting out for now.)"`, `WOKEN: "({value} is back.)"`. `render_entry` fills in the value.
- `prompts/builder.py`: `introduced(agent: AgentFacts) -> str`, docstring `The agent as the others know it: its name, and its role when it has one.`: `"Tom Berg (teacher)"` or `"Tom Berg"`. `salon_section` uses it, its output unchanged.
- `store/salon.py`: `set_snoozed(salon_id: int, agent_id: int, snoozed: bool) -> None`.
- `engine/recorder.py`:
  - `invite(self, agent: AgentFacts) -> None`, docstring `The agent joins the cast; it has heard everything already said.`
  - `set_snoozed(self, agent: AgentFacts, snoozed: bool) -> None`, docstring `Bench the agent in this salon, or bring it back.`
  - Both store first, then publish `StatusUpdate(salon_id, "cast", {"agent_id": …, "agent_name": …, "change": …})`, the change being the `SalonChange` value.
- `engine/orders.py`:
  - `OrderResult` gains, last, `warning: bool = False`; its docstring becomes `Whether the order took effect, the words the Chair sees either way, and whether an order that took effect deserves a warning.`
  - frozen dataclasses `Invite`, `Snooze` (docstring `Bench an agent in this salon.`) and `Wake` (docstring `Bring a snoozed agent back.`), each with `agent_id: int`, in `Order`.
  - `Invite`, refused in this order: no member has that id (`find_member`; the built-in agents are not members), `AGENT_GONE`; already in the cast, snoozed or not, `ALREADY_INVITED`; `_awake` at `max_agents` or more, `CAST_FULL`. Else the agent is invited, the change announced with `introduced(agent)`, `INVITED`.
  - `Snooze`, refused: not in the cast, `NOT_IN_THIS_SALON`; `ALREADY_SNOOZED`. Else, in this order: its hand is lowered, the floor is cleared if it was given to this agent, it is snoozed, the change announced with its name. With fewer than `SALON_MIN_AGENTS` awake after it, `OrderResult(True, SNOOZED_FEW, warning=True)`; else `SNOOZED`.
  - `Wake`, refused: `NOT_IN_THIS_SALON`; `NOT_SNOOZED`; `CAST_FULL` as for an invitation. Else it has heard everything (`set_heard` with `last_seq`); a dozing one goes back to listening with `START_ENGAGEMENT` and low streak 0, as in `_give_floor` (share that code); a spent one stays spent, since waking does not raise its cap, and `_refresh_spent` brings it back once the cap is raised; it is no longer snoozed; the change announced with its name; `WOKEN`.
- `services/salons.py`, before `set_token_cap`: `invitable(self, salon_id: int) -> list[AgentFacts]`, docstring `The agents not yet in the salon, by name: whom the Chair may invite.` The order is `members()`'s; an unknown salon raises `SalonNotFound`.
- `texts/toasts.py`, after `MESSAGE_UNKNOWN`:

```python
INVITED = "{name} is invited."
AGENT_GONE = "That agent no longer exists."
ALREADY_INVITED = "{name} is already in {label}."
CAST_FULL = "{label} takes at most {max_agents} agents awake. Raise the agent limit, or snooze one."
SNOOZED = "{name} is snoozed."
SNOOZED_FEW = "{name} is snoozed. {label} now has fewer than {minimum} agents awake."
ALREADY_SNOOZED = "{name} is already snoozed."
WOKEN = "{name} is awake again."
NOT_SNOOZED = "{name} is not snoozed."
```

- [ ] **Step 1: Write the tests.** In `tests/test_taking_part.py`:
  - `test_the_chair_invites` (RF 5, RF 7): two salons of Sally, a message in the first. `Invite(tom.id)` there gives `OrderResult(True, "Tom Berg is invited.")`; his `heard_seq` is 1; the changes are `[("invited", "Tom Berg (semiotician)")]`; the status updates exactly `[("cast", {"agent_id": tom.id, "agent_name": "Tom Berg", "change": "invited"})]`; the other salon's cast is Sally alone.
  - `test_invitations_refused` (RF 4): a salon of Sally and Tom with `max_agents=2`, and Ida outside. `Invite(999)` and the Rapporteur's id (`built_in(AgentKind.RAPPORTEUR).id`): `OrderResult(False, "That agent no longer exists.")`. `Invite(tom.id)`: `OrderResult(False, "Tom Berg is already in The triangle of meaning.")`, though the salon is full too. `Invite(ida.id)`: `OrderResult(False, "The triangle of meaning takes at most 2 agents awake. Raise the agent limit, or snooze one.")`. No change announced. After `Snooze(tom.id)`, `Invite(ida.id)` is ok; then `Wake(tom.id)` is refused with that same text, and Tom is still snoozed.
  - `test_the_chair_snoozes_and_wakes` (RF 5, RF 7): two salons of Sally, Tom and Ida, each with one message, Tom's hand up, and then the floor given to him. `Snooze(tom.id)` in the first: `OrderResult(True, "Tom Berg is snoozed.")`; snoozed, his hand down, nobody has the floor; the status updates' kinds exactly `["hand", "floor", "cast"]`. In the other salon he is awake, his hand up, with the floor. Again: `OrderResult(False, "Tom Berg is already snoozed.")`; `Snooze(99)`: `OrderResult(False, "That agent is not in this salon.")`; `Snooze(ida.id)`: `OrderResult(True, "Ida Holm is snoozed. The triangle of meaning now has fewer than 2 agents awake.", warning=True)`. `Wake(tom.id)`: `OrderResult(True, "Tom Berg is awake again.")`, his `heard_seq` 1, Ida still snoozed; again: `OrderResult(False, "Tom Berg is not snoozed.")`; `Wake(99)`: not in this salon. The changes: snoozed Tom Berg, snoozed Ida Holm, woken Tom Berg.
  - `test_a_dozing_agent_wakes_refreshed`: an agent dozing with engagement 0.5 and low streak 3, snoozed, then woken: `LISTENING`, `START_ENGAGEMENT`, 0.
  - `test_a_spent_agent_wakes_still_spent`: an agent whose recorded tokens equal its cap, stored as `SPENT`, snoozed, then woken: still `SPENT`.
  - `test_snoozing_another_keeps_the_floor`: the floor given to Tom, Ida snoozed: Tom still has it.
  - `test_whom_the_chair_may_invite`: Sally in the salon, "tom Berg" and Ida Holm in another: the names are `["Ida Holm", "tom Berg"]`; salon 99 raises `SalonNotFound`.
  - `Invite`, `Snooze(99)` and `Wake(99)` join the list in `test_a_closed_salon_refuses_every_move` (the invited agent one who could be invited), and an invitation, a snooze and a waking the list in `test_before_the_start_nothing_is_announced`.

  In `tests/test_conversation.py`, `test_cast_changes_are_entries`: the three changes with the value `"Tom Berg"` render as `"(The Chair invited Tom Berg.)"`, `"(Tom Berg is sitting out for now.)"` and `"(Tom Berg is back.)"`.
- [ ] **Step 2: Run** them. Expected: FAIL (no such orders).
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; `tests/test_prompt.py` unchanged. Prove, logged, one at a time: RF 4 (the cast check removed from `Invite`, then from `Wake`; its comparison off by one), RF 5 (the salon condition removed from `set_snoozed`), RF 7 (`set_heard` removed from the waking). Also: the hand not lowered, the floor not cleared, the floor cleared whoever has it, a spent agent woken to listening.
- [ ] **Step 5: Commit** `git commit -m "Invite, snooze and wake agents in a salon"`.

---

### Task 5: The cast changes, the prompts do not break

**Files:**
- Create: `tests/test_cast_changes.py`
- Modify: `src/causeurs/facts/records.py`, `src/causeurs/store/salon.py`, `src/causeurs/engine/salon_engine.py`, `tests/factories.py`
- Test: `tests/test_cast_changes.py`

**Interfaces:**
- `facts/records.py`: `Stretch` gains, last, `cast_ids: tuple[int, ...] = ()`: the agents awake when the stretch began. `store/salon.py` keeps it in `stretch_cast` as a JSON list (`salon_facts`, `set_stretch`).
- `engine/salon_engine.py`:
  - The two places that build a `Stretch` (the jump in `run_beat`, `refresh_stretch`) share one private method, so both store the topic, the mode, the Chair's presence, the goal and the ids of the cast not snoozed, as they are now.
  - `_others(self, salon: SalonFacts, agent: AgentFacts) -> tuple[AgentFacts, ...]`, docstring `The rest of the cast as the stretch began: later changes are in the conversation.` The cast's agents whose ids are in `salon.stretch.cast_ids`, without the agent itself, in the cast's order, snoozed since or not. The three `PromptInput(...)` calls use it for `others`. Mentions still resolve against the cast as it is.
- `tests/factories.py`, the one change to a shared helper: `make_salon` sets `stretch_cast` by default to the JSON list of the given agents' ids. No service needs this: `SalonService.start` refreshes the stretch before any call, also for salons from before step 6.

- [ ] **Step 1: Write the tests** in `tests/test_cast_changes.py`, module docstring `The cast changes while the salon runs: prompts, calls and the floor.`, with a `rig` and a `member` like those in `tests/test_listening.py`, and `calls_of(client, agent)`: that agent's speaking and listening requests in order (`client.all_requests`, `agent_name`).
  - `test_a_cast_change_leaves_every_prompt_growing_at_the_end` (RF 6): Sally and Tom in the salon, `EveryoneDirector`. A beat; `Invite(ida.id)`; a beat; `Snooze(tom.id)`; a beat; `Wake(tom.id)`; a beat, the orders through `engine.apply`. For each of the three, over all its requests in order: at least one is a listen request, the system message never changes, and each conversation starts with the one before. Sally's last request still says `"In the salon: Tom Berg (semiotician), and you."`, and its conversation has the lines `"(The Chair invited Ida Holm (semiotician).)"`, `"(Tom Berg is sitting out for now.)"` and `"(Tom Berg is back.)"`.
  - `test_a_new_stretch_names_the_cast_as_it_is` (RF 6): Sally and Tom; Ida invited, Tom snoozed, `refresh_stretch()`, a beat. Sally's first request says `"In the salon: Ida Holm (semiotician), and you."`
  - `test_a_jump_names_the_cast_as_it_is` (RF 6): as `test_a_jump_restarts_the_prompt_once` in `tests/test_prompt_growth.py` (the same small `PromptSettings`), with Ida invited after the first beat and no refresh; run until the stretch's start has moved. Then `cast_ids` of the stored stretch holds all three.
  - `test_an_invited_agent_reads_everything_and_catches_up_on_nothing` (RF 7): three messages by Sally, then `Invite(ida.id)` and a beat that picks Ida. Her first request is not a listen request, and its conversation holds messages #1, #2 and #3.
  - `test_a_woken_agent_catches_up_on_nothing` (RF 7): Ida snoozed, three messages by Sally: Ida made no call. `Wake(ida.id)`, a beat that picks Ida: her first request is not a listen request.
- [ ] **Step 2: Run** them. Expected: the first and the third FAIL (the system message changes with the cast; `cast_ids` is not there). The other three pass already: today's prompt reads the cast live, and Task 4 sets what a late agent has heard. They guard what Step 3 could break: prove them in Step 4.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0; `tests/test_prompt_growth.py` unchanged. Prove, logged, one at a time: RF 6 (`_others` reading the cast not snoozed, as today; the snoozed included in what a new stretch stores; the cast left out at the jump) and RF 7 (`set_heard` removed from `_wake`; the invitation's `heard_seq` left 0).
- [ ] **Step 5: Commit** `git commit -m "Keep every cached prompt when the cast changes"`.

---

### Task 6: A snoozed agent rests

**Files:**
- Modify: `src/causeurs/engine/salon_engine.py`, `src/causeurs/store/salon.py`
- Test: `tests/test_cast_changes.py`

**Interfaces:** An order is applied between the engine's awaits, so an agent may be snoozed at any of them. A call already in flight lands and is counted; nothing new starts. Seven guards:

1. `_turn`, inside the slot and before the reservation: a snoozed agent makes no call; it gets its awake state back, as when the cap refuses the call.
2. `_burst_out`, inside the slot: the same.
3. `run_beat`, after the speakers have landed: an agent picked to cut in and snoozed since does not. It is neither marked as picked nor noted as interjecting, it is no longer busy, and it is not in the returned ids.
4. `_heard`, after `_engage`: a snoozed agent bursts out at nothing. Its reports and its engagement count as ever, since it did listen.
5. `_kick`: a snoozed agent is skipped before anything else, so that a dozing one is not woken by words.
6. `store.set_hand`: a snoozed agent's hand does not go up, by its own reply or by a mention in Chair-led; it returns False. Docstring: `Set the hand; False when nothing changed. A snoozed agent's hand stays down.`
7. `store.set_heard`: never moves `heard_seq` back. Docstring: `Note what the agent has heard; what it has heard is never taken back.` (An agent snoozed and woken while its listen call is out would otherwise hear old messages again when the call lands.)

- [ ] **Step 1: Write the tests** (RF 8; the last is RF 7) in `tests/test_cast_changes.py`. They need a client that does something once, just before it answers the first request that fits:

```python
class ActingClient(FakeModelClient):
    """Does something once, during the first call that fits, before it answers."""

    def __init__(
        self,
        *args: Any,
        when: Callable[[ChatRequest], bool],
        act: Callable[[], object],
        **more: Any,
    ) -> None:
        super().__init__(*args, **more)
        self._when, self._act, self._done = when, act, False

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not self._done and self._when(request):
            self._done = True
            self._act()
        return await super().chat(request)
```

  - `test_an_agent_snoozed_before_its_call_starts_makes_none` (guard 1): Sally and Tom picked together, `EngineOptions(ceiling=1)`; Tom is snoozed during Sally's call. Tom made no call, and his state is `LISTENING`.
  - `test_an_agent_snoozed_while_writing_finishes_and_rests` (guard 6): Sally replies `{"message": "My last word.", "hand": "up"}` and is snoozed during that call; Tom speaks in beat 2. Message 1 is "My last word."; Sally is snoozed, her hand down, `LISTENING`, and made that one call.
  - `test_an_agent_snoozed_before_it_cuts_in_stays_silent` (guard 3): Tom (politeness 2, contrarianism 8, intensity 1) reports message 1 as challenging, with relevance 9 and *disagree*; in beat 2 Ida speaks and Tom is to cut in, and is snoozed during Ida's call. Tom made no speaking call, has no `INTERJECTED` entry, and `tom.id not in engine._busy`.
  - `test_an_agent_snoozed_while_listening_does_not_burst_out` (guard 4): Tom (intensity 9) gives the same report, and is snoozed during that listen call. No `BURST_OUT` entry and no outburst request.
  - `test_an_outburst_waiting_for_a_slot_is_dropped_when_snoozed` (guard 2): the same Tom, not snoozed while listening. `engine.recorder.burst_out` is replaced (`monkeypatch.setattr`) by a function that calls the original and then applies `Snooze(tom.id)`. A `BURST_OUT` entry, no outburst request, and his state is not `COMPOSING`.
  - `test_a_snoozed_dozing_agent_is_not_woken_by_words` (guard 5): Ida, "primary school teacher", stored as dozing, snoozed; `Post("The primary school down the road.")` and a beat that picks nobody. Still `DOZING`, with no `WOKE` entry.
  - `test_a_mention_of_an_agent_snoozed_meanwhile_raises_no_hand` (guard 6): Chair-led; Sally's reply mentions Tom, who is snoozed during her call. His hand is down.
  - `test_everyone_snoozed_makes_no_calls_and_ends`: both agents snoozed, `run(max_beats=3)` under `asyncio.wait_for`: no request at all.
  - `test_hearing_is_never_taken_back` (guard 7): during Tom's listen call on message 1: `Snooze(tom.id)`, two posts, `Wake(tom.id)`. Tom made exactly one listen call, and his `heard_seq` is 3.
- [ ] **Step 2: Run** them. Expected: FAIL, all but `test_everyone_snoozed_makes_no_calls_and_ends`.
- [ ] **Step 3: Write the code.**
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove RF 8 and RF 7, logged: each of the seven guards removed, one at a time, fails its test; in guard 3 the release of the busy agent apart too.
- [ ] **Step 5: Commit** `git commit -m "Let a snoozed agent rest"`.
- [ ] **Step 6: Report** on the note board: "Phase 4b: built", with the head commit and the last check's exit code.

---

## The screens (the reviewer, after the builder's tasks are reviewed)

Not the builder's. Listed so the phase is whole, and so the services above are known to suffice. The owner sees sketches of the message box, the Salon settings panel and the cast menu before they are built.

| On the page | Route | Service |
|---|---|---|
| The message box | `POST /salons/{id}/messages` (`text`, `quote`) | `send(Post(text, quote_seq))` |
| React, or press a reaction | `POST /salons/{id}/messages/{seq}/reactions` (`emoji`) | `send(React(seq, emoji))` |
| Salon settings | `PUT /salons/{id}/settings/{name}` (`value`) | `send(SetTopic)`, `SetGoal`, `SetMode`; `set_token_cap`, `set_max_agents` |
| Invite | `GET` and `POST /salons/{id}/cast` (`agent_id`) | `invitable`, `send(Invite)` |
| Snooze, Wake | `PUT /salons/{id}/cast/{agent_id}` (`snoozed`) | `send(Snooze)`, `send(Wake)` |

- **The message box**, in every salon not closed or archived: grows with the text; Enter sends and Shift+Enter makes a new line, on a phone the button sends; typing `@` offers the agents awake. Reply puts the quoted message above the box, with a way to drop it. What is being written survives every redraw of the stream, and a refusal. A post shows itself, so it has no toast.
- **Under a message:** Reply and React, always there on a phone, on hover and focus on desktop. React offers a few emoji and a field for any other. The Chair's own reaction is marked.
- **Agent limit:** the pages take the label from `texts/settings.py`; the docstring in `web/salons.py` that says "Most agents" follows.
- **Salon settings**, from More: each field saved on leaving it, as in Settings. A salon paused at its cap says so in its notice, with a button that opens the panel.
- **The Side bar:** Invite beside the heading; on each agent a menu with Snooze or Wake. A result with `warning` is a warning toast.
- **The stream:** status updates of the kinds `settings` and `cast` redraw the header and the Side bar, so a second open page keeps up; the three new changes and a cleared topic have their own lines in the conversation (`change_text` in `web/live.py` raises `KeyError` on them until then, so these texts come before the routes). A reaction's names are cut to the first word: the Chair's must not read "The".
- **In messages:** @-mentions in the agent's hue (`find_mentions` over the cast, snoozed ones too), `*word*` in italics, both over escaped text; `short()` gives "10k", never "10.0k".
- **Web tests:** every new route behind the gate (`GATED`); each form's refusals as toasts; nothing offered in a closed salon; escaping around mentions and italics; two salons kept apart. Every guard of the reviewer's own screens broken once too. Browser checks by the reviewer, then the owner, at phone and desktop widths, in both themes.
- **Docs:** the style guide (the panel, the actions under a message), the roadmap (*Now*, 4b done).
- **On the host (the owner):** the container on the real database (migration step 6), a salon with real models: post, quote, react, invite one late and look at its first call's tokens, snooze and wake one, raise the cap of a salon paused at it, and look at the cached tokens after a cast change made while the salon runs.

---

## Progress log

*The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, any deviation from the plan and why, anything left undone, open questions, and each Review Focus test's mutation check.*

### Task 1: The Chair reacts
- Done: migration step 6 (`STEP_6_SQL`, `_step_6`, `SCHEMA_VERSION` 6), nullable `Reaction.author`, `Salon.stretch_cast`, Chair reactions in `store/salon.py` and `store/views.py`, `React` order and its toasts, recorder signature.
- Tests: `test_step_6_keeps_reactions_and_lets_the_chair_react`; `test_the_chair_reacts` (running and paused); the four named migration tests' version numbers and `test_a_newer_database_is_refused` changed as planned.
- Commit: `Let the Chair react`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (866 passed); `test_migrating_an_empty_database_matches_the_tables` unchanged and passing.
- RF 1: fails with the `INSERT … SELECT` removed from step 6 (old reaction lost); fails with the null comparison replaced by `Reaction.author == -1` (duplicate Chair reaction accepted); fails with the outer join made inner (Chair's reaction missing from the view).
- Deviations: none. Left undone: none.

### Task 2: The Chair's moves, closed and not yet started
- Done: `rules/mentions.py` (`MentionSpan`, `find_mentions`); closed-salon refusal in `apply_order`, dispatch split into `_salon_move`/`_chair_move`; `_post` reads text mentions and named mentions once in cast order; `_announce` and `settings_changed`; empty topic clears with `TOPIC_CLEARED_RESULT`; `TOPIC_CLEARED` in `render_entry`.
- Tests: `test_a_closed_salon_refuses_every_move`, `test_before_the_start_nothing_is_announced`, `test_the_topic_is_cleared`, `test_mentions_are_read_from_the_text`, `test_find_mentions`, `test_a_cleared_topic_is_said_as_such`.
- Commit: `Refuse moves in a closed salon and read mentions from the text`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (886 passed); `tests/test_orders.py` and `test_send_without_an_engine_uses_the_store` pass unchanged.
- RF 2: fails with the closed check removed (all six moves accepted; `test_the_floor_is_not_given_in_a_closed_salon` fails).
- RF 3: fails with the beat condition removed (`Seas` not announced); with the message condition removed (`Lakes` not announced); with the whole condition removed (`Rivers` announced before start); with the running condition removed, four tests in `tests/test_orders.py` fail.
- Deviations: none. Left undone: none.

### Task 3: The salon's limits
- Done: `set_token_cap`/`set_max_agents` in `store/salon.py`; `SetTokenCap`/`SetMaxAgents` orders, `_awake`, refusals and `settings_changed()` without an announcement; six toasts; `salon.max_agents` label and help; `set_token_cap`/`set_max_agents` on `SalonService`.
- Tests: `test_the_limits_change` (with `SetTokenCap`/`SetMaxAgents` added to `test_a_closed_salon_refuses_every_move`), `test_the_limits_as_typed`; `test_refused_fields_store_nothing` expects `"Agent limit must be from 2 to 20."`.
- Commit: `Let the Chair change a salon's limits`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (890 passed); 198 settings unchanged.
- RF 4: fails with `<=` made `<` for the cap; with `<` made `<=` for the agent limit; with `_awake` counting the snoozed.
- RF 5: fails with the salon condition removed from `set_token_cap` (other salon's cap changed); from `set_max_agents` (other salon's limit changed).
- Deviations: none. Left undone: none.

### Task 4: Invite, snooze, wake
- Done: `SalonChange` gains `INVITED`, `SNOOZED`, `WOKEN`; `CHANGE_TEXTS` and `_render_change`; `introduced` used by `salon_section`; `set_snoozed`; `Recorder.invite`/`set_snoozed`; `Invite`/`Snooze`/`Wake`, `OrderResult.warning`, `_member`/`_refresh_dozing` shared with `_give_floor`; `SalonService.invitable`; nine toasts.
- Tests: `test_the_chair_invites`, `test_invitations_refused`, `test_the_chair_snoozes_and_wakes`, `test_a_dozing_agent_wakes_refreshed`, `test_a_spent_agent_wakes_still_spent`, `test_snoozing_another_keeps_the_floor`, `test_whom_the_chair_may_invite`, `test_cast_changes_are_entries`; `Invite`/`Snooze(99)`/`Wake(99)` added to the closed-salon and before-start tests.
- Commit: `Invite, snooze and wake agents in a salon`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (901 passed); `tests/test_prompt.py` unchanged.
- RF 4: fails with the cast check removed from `Invite` (full salon refusal returned first); from `Wake` (woke into a full salon); with `>=` made `>` (invited past the limit).
- RF 5: fails with the salon condition removed from `set_snoozed` (other salon's agent snoozed too).
- RF 7: fails with `set_heard` removed from `_wake` (woken agent's `heard_seq` stayed 0).
- Also proven: hand not lowered fails; floor not cleared fails; floor cleared whoever has it fails `test_snoozing_another_keeps_the_floor`; a spent agent woken to listening fails `test_a_spent_agent_wakes_still_spent`.
- Deviations: extracted `_render_change` from `render_entry` to satisfy PLR0911 (behaviour unchanged). Left undone: none.

### Task 5: The cast changes, the prompts do not break
- Done: `Stretch.cast_ids` stored in `stretch_cast` (`salon_facts`, `set_stretch`); `_stretch` shared by the jump and `refresh_stretch`; `_others` used by the three `PromptInput`s; `make_salon` sets `stretch_cast` by default.
- Tests: `test_a_cast_change_leaves_every_prompt_growing_at_the_end`, `test_a_new_stretch_names_the_cast_as_it_is`, `test_a_jump_names_the_cast_as_it_is`, `test_an_invited_agent_reads_everything_and_catches_up_on_nothing`, `test_a_woken_agent_catches_up_on_nothing` in `tests/test_cast_changes.py`.
- Commit: `Keep every cached prompt when the cast changes`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (906 passed); `tests/test_prompt_growth.py` unchanged.
- RF 6: fails with `_others` reading the cast not snoozed, as today (system message changes); with the snoozed included in a new stretch (Tom named after refresh); with the cast left out at the jump (`cast_ids` empty).
- RF 7: fails with `set_heard` removed from `_wake` (first call is a listen); with the invitation's `heard_seq` left 0 (first call is a listen).
- Deviations: none. Left undone: none.

### Task 6: A snoozed agent rests
- Done: seven guards: snoozed check inside the slot in `_turn` and `_burst_out`; `run_beat` drops a snoozed cut-in (no mark, no interjection, busy released, not returned); `_heard` returns no outburst target for a snoozed member after `_engage`; `_kick` skips snoozed first; `store.set_hand` refuses raising a snoozed agent's hand; `store.set_heard` never lowers `heard_seq`.
- Tests: `ActingClient` and nine tests in `tests/test_cast_changes.py`: `test_an_agent_snoozed_before_its_call_starts_makes_none`, `test_an_agent_snoozed_while_writing_finishes_and_rests`, `test_an_agent_snoozed_before_it_cuts_in_stays_silent`, `test_an_agent_snoozed_while_listening_does_not_burst_out`, `test_an_outburst_waiting_for_a_slot_is_dropped_when_snoozed`, `test_a_snoozed_dozing_agent_is_not_woken_by_words`, `test_a_mention_of_an_agent_snoozed_meanwhile_raises_no_hand`, `test_everyone_snoozed_makes_no_calls_and_ends`, `test_hearing_is_never_taken_back`.
- Commit: `Let a snoozed agent rest`.
- Check: first run exit=1 (ruff format in `tests/test_cast_changes.py`); formatted, reran `./causeurs.sh check; echo "exit=$?"` → exit=0 (915 passed).
- RF 8, one guard removed at a time, each fails its test: `_turn` check; `_burst_out` check; `run_beat` filter (and the busy release apart); `_heard` snoozed check; `_kick` snoozed skip; `set_hand` snoozed refusal (both hand tests fail).
- RF 7: `set_heard` monotonic condition removed → `test_hearing_is_never_taken_back` fails (two listen calls).
- Deviations: none. Left undone: none.

### The review of Tasks 1 to 6 (the reviewer)
- `1f16b93`, caches cleared: exit=0 (915 passed). Exact texts, docstrings, SQL and planned tests compared by script: all as planned. Every Review Focus guard broken again: each fails its test.
- One fault, the plan's: Task 2 asked for a pattern that ignores case and a lookup by `casefold()`. The two differ on the Turkish İ and dotless i, so "@ipek" for İpek raised `KeyError`. Names are now compared the way the pattern does.
- One leftover, the plan's: `Post.mentions`, kept "as today" in Task 2 although the text is read. Removed, with the second name matching in `_post` and the Chair's special case in `resolve_mentions`.
- Tests added for guards the plan had not named: a mention in the text raises the hand in Chair-led; a new agent limit and a waking reach the screens; waking leaves other salons alone; a new stretch takes the topic, the goal and the mode; an outburst after a cast change keeps the cached prompt; a snoozed agent is not mentioned.

### The screens (the reviewer)
- Built as listed, from six sketches the owner approved, with one change asked for: three bold dots after the five emoji, in place of a box with the word "Other". Also asked for: what is locked looks locked (the agent's name is the one locked field today).
- Tests: `tests/test_taking_part_web.py`, additions to `tests/test_live.py`, the six routes in `GATED`. Twenty-four guards of the screens broken one at a time: each fails a test. The notice of a pause at the cap stays until the salon resumes, also once the cap is raised: the engine pauses when the next call would not fit, so the tokens used do not tell whether there is room.
- Found in the browser and fixed: Bootstrap takes Escape in anything with its `dropdown-menu` class, so the new menus have a class of their own (a test keeps them apart). From phase 4a: the browser keeps a page that was left, with its stream open, for about fifteen seconds, and opens six connections at most; after a few salons in a row a reaction waited that long. A page now closes its stream when it is left.
- Looked at with a fake model, at desktop width and 390px, light and dark: posting, replying, @-names, reacting, inviting, snoozing, each setting saved and refused, the cap raised, a salon running and one closing while its page is open.
- Seen once and not explained: the first reply ever tried was sent without its quote. Six more tries, the same steps among them, kept it. To watch for on the host.
- Needs the owner: the list "On the host" above, and a real phone's keyboard (there Enter makes a new line and the button sends).

### After the owner's run on the host (the reviewer)
- Ten remarks, all settled in this phase (listed in the roadmap). Two go against the plan: posting and reacting need a running salon, and the Wake button is under the seat, not in its menu.
- Reactions: the listen prompt says most messages need none, and `run.reaction_rest` (4, editable, *Messages between reactions*) holds whatever the model does: an agent reacts again only after letting that many messages pass, and never twice to one message. An agent reacted to a message while listening and once more while speaking; that is gone too. Fewer reactions also shorten every prompt, since each is a line of the conversation.
- `MessageView` is unchanged: the markdown is drawn in `web/live.py` from our own few tags, after escaping.
- Tests changed because the rule did: the ones that posted in a paused salon now run it first; `199` settings; the words *reached its token cap*.
- The two token checks, on the host: an agent invited late read 3,878 tokens in its first call and made no others; one woken from snooze made one listen call for each new message and none for the three it missed. The others' cache hits varied from call to call, before the invitation too: the prompts only grow at the end (a test pins it), so this is the provider's side.
- The owner's second run: a tagged agent neither answered nor reacted. A fault from phase 2b's settled decision 5 (a mention counts for the next pick only). In Free floor, five agents, 60 runs with a fake model, the tagged agent spoke within three beats in 23% of the runs when it had just spoken and in 16% when it was writing; now 95% and 93%. Migration step 7 adds `invitation.turn_seq`.
- Reactions now follow the agent's own report on the message (`rules/reactions.py`), and the listen prompt asks a named agent to show that it heard.
- Needs the owner: how often agents react with real models, and whether a tagged agent answers.
