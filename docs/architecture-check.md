# The architecture check

The code of `main` at 4185aa3, read against the architecture's principles and decisions (`docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`), and for duplicates, workarounds and leftovers. Rules a scan can check are tests in `tests/test_code_rules.py`; their known breaches are findings here too. The owner settles each finding: fix, leave (with the reason), or *Later*.

## Principles

### Principle 1. Public, and works anywhere

Read: the whole repository except `uv.lock`, `.venv/` and `src/causeurs/static/vendor/`, grepped for personal paths, hosts, IP addresses, e-mail addresses, keys and names of other projects.

Nothing found.

### Principle 2. The database is the truth

Read: `engine/` and `services/` for state the screen or the engine needs that lives only in memory, and for anything published before it is stored.

Nothing found.

### Principle 3. Reuse before build

Read: every module under `src/` for code that repeats the standard library or a declared dependency, and `pyproject.toml` against the dependencies the plans name.

- **F1** `pyproject.toml:11` — `jinja2` is a dependency that no plan in `docs/superpowers/plans/` names. Hard rule 11.
  Owner: leave. Jinja2 is in the architecture's baseline and renders every page; no plan named it because it came with the baseline.
- **F2** `pyproject.toml:73` — `shellcheck-py` is a dev dependency that no plan in `docs/superpowers/plans/` names; the plans name only the `shellcheck` command. Hard rule 11.
  Owner: leave. It is how `uv sync` installs the shellcheck that decision 13 puts in the check; it came with the repository's set-up.

### Principle 4. Behaviour is rules and values, not machinery

Read: `engine/`, `services/`, `actions/`, `rules/` and `prompts/` for numbers that should be settings and for code that branches on the mode.

Nothing found.

### Principle 5. Layers, each part behind its interface

Read: every module under `src/` for private names used across modules and for owners handing out their rows or mutable collections.

Nothing found.

### Principle 6. Modular, and ready where growth is expected

Read: every module under `src/` for more than one concern, and every module over 500 lines (`wc -l`).

- `src/causeurs/engine/salon_engine.py` (994 lines): the beat loop, speaking turns and guards, listening loops, outbursts, arc measurement, rapporteur remarks, and cap and budget control.
- `src/causeurs/store/salon.py` (931 lines): the salon owner's tables and their queries.
- `src/causeurs/services/stream_lines.py` (571 lines): turning salon events and stream entries into display lines.
- `src/causeurs/cli/simulate.py` (528 lines): the stand-in model, floor statistics, argument parsing, the simulation run and report formatting.
- `src/causeurs/cli/design.py` (523 lines): the design scan for values outside the tokens.

- **F3** `src/causeurs/engine/salon_engine.py:148` — `SalonEngine` holds the beat loop, speaking turns and guards, listening loops, outbursts, arc measurement, rapporteur remarks, and cap and budget control. That is more than one concern in one module.
  Owner: fix, in a plan of its own before phase 5 (*The engine split* in the roadmap): the behaviour stays, the golden test does not move.
- **F4** `src/causeurs/cli/simulate.py:94` — the module holds a stand-in model client, floor statistics, argument parsing, the simulation run and report formatting. That is more than one concern in one module. (unsure)
  Owner: fix (*The architecture fixes* in the roadmap).

### Principle 7. Test-first, and testable by design

Read: every public function and module under `src/` against the tests, and every real clock, sleep or random source outside the entry points.

- **F5** `src/causeurs/store/migrations.py:214` — `_step_3` calls `datetime.now` on the real clock outside the entry points. Listed in `KNOWN_CLOCK_BREACHES`.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F6** `src/causeurs/web/live.py:327` — `_next` waits with `asyncio.wait_for` on real time outside the entry points. Listed in `KNOWN_CLOCK_BREACHES`.
  Owner: fix (*The architecture fixes* in the roadmap).

### Principle 8. The GUI follows the design profile

Read: `web/` for colours, sizes, spacing and timing written in Python that reach the HTML.

Nothing found.

## Constraints

### Private by default

Read: `docker-compose.yml`, `causeurs.sh`, `web/`, `engine/`, `services/` and `llm/` for the bind address, the routes open without the password, what goes to a model, and every `logger.` call.

Nothing found.

## Decisions

### Decision 1. The engine runs in the web process

Read: `services/`, `engine/`, `wiring.py` and `web/app.py` for an engine built anywhere but the salon service, and for a way to run two salons at once.

Nothing found.

### Decision 2. Persistence: SQLite with Peewee

Read: every module under `src/` for anything written to disk other than the database and the backup.

- **F7** `src/causeurs/cli/tokens.py:185` — the `css` command writes the generated `tokens.css` to disk, which is neither the database nor a backup. (unsure)
  Owner: leave. `tokens.css` is a source file the developer's command writes from `tokens.json`, not the app's data, which is what decision 2 is about.

### Decision 3. The live salon: htmx and server-sent events

Read: every route under `web/` for its method and path, listed here; and the repository for a Node or build step (hard rule 12).

- `GET /` (`web/session.py:45`)
- `POST /session` (`web/session.py:52`)
- `DELETE /session` (`web/session.py:69`)
- `GET /agents` (`web/agents.py:119`)
- `GET /agents/new` (`web/agents.py:124`)
- `POST /agents` (`web/agents.py:132`)
- `GET /agents/{agent_id}` (`web/agents.py:148`)
- `PUT /agents/{agent_id}` (`web/agents.py:158`)
- `POST /agents/{agent_id}/copies` (`web/agents.py:175`)
- `DELETE /agents/{agent_id}` (`web/agents.py:187`)
- `GET /agents/{agent_id}/log` (`web/agents.py:221`)
- `POST /agents/{agent_id}/reset` (`web/agents.py:226`)
- `GET /salons` (`web/salons.py:136`)
- `GET /salons/new` (`web/salons.py:141`)
- `POST /salons` (`web/salons.py:154`)
- `GET /salons/{salon_id}` (`web/salons.py:169`)
- `PUT /salons/{salon_id}/state` (`web/salons.py:209`)
- `PUT /salons/{salon_id}/floor` (`web/salons.py:226`)
- `POST /salons/{salon_id}/messages` (`web/salons.py:236`)
- `POST /salons/{salon_id}/messages/{seq}/reactions` (`web/salons.py:248`)
- `PUT /salons/{salon_id}/settings/{name}` (`web/salons.py:272`)
- `GET /salons/{salon_id}/cast` (`web/salons.py:289`)
- `POST /salons/{salon_id}/cast` (`web/salons.py:298`)
- `PUT /salons/{salon_id}/cast/{agent_id}` (`web/salons.py:307`)
- `DELETE /salons/{salon_id}` (`web/salons.py:318`)
- `GET /salons/{salon_id}/dashboard` (`web/dashboard.py:206`)
- `GET /salons/{salon_id}/figures` (`web/dashboard.py:219`)
- `GET /salons/{salon_id}/stream` (`web/dashboard.py:226`)
- `GET /salons/{salon_id}/events` (`web/live.py:353`)
- `GET /settings` (`web/settings.py:319`)
- `GET /settings/modes` (`web/settings.py:324`)
- `GET /settings/modes/{mode}` (`web/settings.py:329`)
- `POST /settings/modes/{mode}/reset` (`web/settings.py:334`)
- `GET /settings/{section}` (`web/settings.py:342`)
- `PUT /settings/rapporteur/model` (`web/settings.py:349`)
- `PUT /settings/values/{key}` (`web/settings.py:358`)
- `DELETE /settings/values/{key}` (`web/settings.py:378`)
- `GET /health` (`web/app.py:35`)
- `GET /favicon.svg` (`web/app.py:39`)
- `GET /apple-touch-icon.png` (`web/app.py:43`)

- **F8** `src/causeurs/web/agents.py:226` — `POST /agents/{agent_id}/reset` names an action instead of a thing and uses POST where PUT, PATCH or DELETE belongs. Decision 3.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F9** `src/causeurs/web/settings.py:334` — `POST /settings/modes/{mode}/reset` names an action instead of a thing and uses POST where PUT, PATCH or DELETE belongs. Decision 3.
  Owner: fix (*The architecture fixes* in the roadmap).

### Decision 4. Admin feedback is toasts, kept apart from the salon

Read: `engine/recorder.py`, `services/`, `texts/toasts.py` and `services/stream_lines.py` for a salon event that carries admin feedback, and for a toast or Salon stream line that carries what a model or the Chair wrote.

Nothing found.

### Decision 5. Bootstrap, Lucide icons, design tokens

Read: `web/` and its templates for an emoji in the interface other than the reactions.

Nothing found.

### Decision 6. Model calls

Read: `llm/`, `engine/`, `services/` and `prompts/` for a model call made other than through the one client, a retry outside its rule, a price, cost or currency (hard rule 9), every `logger.` call, and the prompt order (hard rule 7).

Nothing found.

### Decision 7. An agent acts through one structured reply

Read: `actions/`, `engine/` and `prompts/` for an action's logic or texts outside its module in `actions/`.

Nothing found.

### Decision 8. Agents are independent loops; the beat governs only the floor

Read: `engine/` and `prompts/` for a listen call made otherwise than with the speaking prompt, a listen ending and lowered effort.

Nothing found.

### Decision 9. The Director

Read: `rules/` and `engine/` for a model picking the speaker, the Rapporteur or the auto Chair as a candidate, or a branch on the mode.

Nothing found.

### Decision 10. Models with fixed jobs live in global settings

Read: everything under `src/` for a model name written in the code.

Nothing found.

### Decision 11. Files, drawings and avatars

Read: `web/` for model-written SVG or HTML shown anywhere. Of this decision only the avatar initials helper exists (`web/render.py:43`), which takes initials from an agent's name and shows no model-written SVG; files, documents, the Whiteboard and the Workspace are not built yet.

Nothing found.

### Decision 12. The container

Read: `Dockerfile`, `docker-compose.yml`, `causeurs.sh`, `scripts/lib.sh` and `config/` for the image, the compose file, the health check, the logs and the secrets.

Nothing found.

### Decision 13. Testing and quality

Read: `tests/` for a test that calls a real endpoint without the `live` mark, and for a test that sleeps on real time beyond a yield.

Nothing found.

### Decision 14. Reasoning models

Read: `engine/`, `prompts/` and `services/` for reasoning text sent back in a prompt or shown to another agent.

Nothing found.

### Decision 15. Modules, layers and kinds of agent

Read: everything under `src/` for words shown that sit in Python outside `texts/`, texts written in two places, reads of another owner's table through a foreign key, Peewee rows passed out of `store/`, a publish before its store, and the Rapporteur or auto Chair treated as a member. The foreign keys that cross owners:

- `store/evolution.py` `AgentChange` → `Salon`
- `store/salon.py` `Invitation`, `Mention`, `Message`, `Reaction`, `Report`, `Salon`, `TokenUsage` → `Agent`
- `store/streams.py` `StreamEntry` → `Agent`, `Salon`

- **F10** `src/causeurs/web/live.py:52` — `STATES` holds the state names the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F11** `src/causeurs/web/live.py:59` — `MODE_LINES` holds the mode names and lines the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F12** `src/causeurs/web/live.py:69` — `CAP_REACHED` holds the words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F13** `src/causeurs/web/live.py:70` — the words in `SEAT_LOOKS` are the state names the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F14** `src/causeurs/web/live.py:78` — `HAND_UP` holds the words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F15** `src/causeurs/web/live.py:79` — `SNOOZED` holds the words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F16** `src/causeurs/web/live.py:81` — `CHANGE_TEXTS` holds the change lines the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F17** `src/causeurs/web/live.py:91` — `CLEARED_TEXTS` holds the change lines the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F18** `src/causeurs/web/live.py:193` — `called` returns `"You"`, a word the user sees in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F19** `src/causeurs/web/live.py:202` — `limits` builds the phrase `"{low} to {high}"` the user sees in form help and setting hints, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F20** `src/causeurs/web/live.py:220` — the fallback salon label `f"Salon {salon.id}"` is a word the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F21** `src/causeurs/web/settings.py:33` — `FLOOR_RULES` holds the floor rule names the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F22** `src/causeurs/web/settings.py:80` — the titles and lines in `SECTIONS` are words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F23** `src/causeurs/web/settings.py:25` — the three `NOT_FOUND` messages (`web/settings.py:25`, `web/agents.py:22`, `web/salons.py:48`) are messages the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F24** `src/causeurs/web/settings.py:127` — more words the user sees sit in Python outside `texts/`: `"All settings"` (:127), the hints in `_hint` (:151–155), the Rapporteur row's label and explanation (:195–197), the mode panels' titles and notes (:219–224) and the section panels' titles (:239–248). Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F25** `src/causeurs/web/agents.py:115` — `"All agents"` is a label the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F26** `src/causeurs/web/salons.py:125` — `"All salons"` (:125) and the toast title `"Done"` (:205) are words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F27** `src/causeurs/web/salons.py:96` — the form help `f"{limits(key)}. Default {value}."` is words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F28** `src/causeurs/web/session.py:13` — `WRONG_PASSWORD` is a message the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F29** `src/causeurs/services/stream_lines.py:123` — `_name_atom` writes `"You"` and `"you"` for the Chair, words the user sees in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F30** `src/causeurs/web/app.py:27` — the app title `"Les Causeurs"` is a title in Python outside `texts/`; the templates carry the same name as their own fixed words. (unsure)
  Owner: fix. Not seen by anyone, since the API documentation pages are off: the title is a leftover, and goes.
- **F31** `src/causeurs/cli/simulate.py:50` — `MODE_NAMES` holds mode names the user sees, in Python outside `texts/`; it is a second copy of `texts/prompt.py:121`, with different capitalisation. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F32** `src/causeurs/cli/simulate.py:307` — the argparse help (:307–338), the `"Simulation"` salon topic (:414) and the report headings and labels (:464, :469, :474, :479–516) are words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F33** `src/causeurs/cli/demo.py:32` — the demo's topic and personas (:32–66), argparse help (:69–81), printed lines (:121–187, :232–240, :254) and `"Stopped."` (:259) are words the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F34** `src/causeurs/prompts/builder.py:116` — the section headings, labels and trait names (:116–120, :126–134, :142, :151, :180–184) are words an agent sees, in Python outside `texts/`; the trait names repeat `texts/agents.py`'s labels and `texts/prompt.py`'s `TRAIT_TEXTS` keys. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F35** `src/causeurs/prompts/reply.py:10` — `REPAIR_TEXT` is a message an agent sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F36** `src/causeurs/prompts/conversation.py:35` — the quoting and reaction words at :35 and :40 are words an agent sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F37** `src/causeurs/services/backup.py:19` — the error message `no database at {path}` is a message the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F38** `src/causeurs/cli/backup.py:25` — the error prefix `causeurs backup: ` is a word the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F39** `src/causeurs/settings.py:36` — the startup error messages at :36, :39, :42, :45 and :48 are messages the user sees, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F40** `src/causeurs/store/migrations.py:385` — the `MigrationError` messages at :385, :395 and :407 are messages the user sees at startup, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F41** `src/causeurs/llm/client.py:130` — the `ModelCallError` messages `"timed out"` (:130, :163), `f"HTTP {status}"` (:132, :167, :175) and `f"connection failed ({reason})"` (:136, :179) are shown to the user as the reason in `MODELS_UNAVAILABLE`, in Python outside `texts/`. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F42** `src/causeurs/store/salon.py:399` — `cast` joins and reads the agents owner's `Agent` table from the salon owner. Listed in `KNOWN_OWNER_BREACHES`.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F43** `src/causeurs/store/views.py:99` — `_message_views` joins and reads the agents owner's `Agent` table from the salon owner. Listed in `KNOWN_OWNER_BREACHES`.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F44** `src/causeurs/store/salon.py:253` — `author_name` reads `Agent` through `message.author`, another owner's table. Decision 15.
  Owner: fix (*The architecture fixes* in the roadmap).

Nothing found for write first, then publish, or for kinds.

### Decision 16. Migrations

Read: `store/migrations.py` for a step that uses the table classes instead of frozen SQL or `playhouse.migrate`.

- **F45** `src/causeurs/store/migrations.py:168` — `_step_2` queries through the table classes `Invitation` and `Message` (:182–186), imported at the top of the module, which change with the code instead of frozen SQL or `playhouse.migrate`. Decision 16.
  Owner: fix (*The architecture fixes* in the roadmap).

### Decision 17. Orders to the running engine

Read: `services/` and `engine/orders.py` for a service that writes a running salon's state itself instead of sending an order.

Nothing found.

## Duplicates, workarounds and leftovers

### Duplicates

Read: every module under `src/` and `tests/` for two ways of doing one thing, the same value, text, query or helper written in two places, and two names for one thing.

- **F46** `src/causeurs/engine/orders.py:130` — `RUNNING_STATES` is written out four times with the same value: `engine/orders.py:130`, `engine/salon_engine.py:99`, `services/salons.py:61` and `services/agents.py:36`. A new running state or a changed one must be edited in all four, and one copy can fall behind while the others move on.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F47** `src/causeurs/rules/floor.py:13` — `TRAIT_SCALE = 10` is declared again in `rules/engagement.py:10`. The two modules scale traits by the same constant, so a change to one leaves the other's arithmetic on the old scale.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F48** `src/causeurs/web/agents.py:25` — the `_agents` accessor is copied identically in `web/agents.py:25`, `web/salons.py:60` and `web/settings.py:135`, and `web/dashboard.py:181`'s `_service` is the same accessor as `web/salons.py:55`'s `_salons`. Four copies of how a route reaches a service could drift if that path changes.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F49** `src/causeurs/prompts/guard.py:65` — `_ignores_case` is copied as `_enum_ignores_case` and `_hand_ignores_case` in `prompts/reply.py:35` and `:54`. The same before-validator is written three times, so a change to how model output is folded to case has to be made in three places.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F50** `src/causeurs/store/__init__.py:25` — `_file_version` repeats the `sqlite_master` and `schemaversion` queries of `store/migrations.py:368` and `:376` on its own connection. There are two ways to read the schema version from a file, and a change to how it is stored could be made in one and not the other.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F51** `tests/test_actions.py:29` — the `member` lookup helper is copied into seven test modules (`test_actions.py:29`, `test_cast_changes.py:61`, `test_engine.py:79`, `test_guard.py:161`, `test_interruptions_in_the_engine.py:60`, `test_listening.py:73`, `test_recorder.py:73`), and local fixtures such as `the_parts`, `rig`, `toasts` and `recorder` repeat across test modules. Copies can drift and leave tests setting up different worlds. (unsure)
  Owner: fix (*The architecture fixes* in the roadmap).

### Workarounds

Read: every module under `src/` and `tests/` for imports inside functions, special cases for one caller, casts and silenced checks that hide a design problem, and comments saying *for now*, *TODO*, *hack*, *workaround*, *temporary* or *until*.

- **F52** `src/causeurs/cli/tokens.py:189` — `main` imports `scan` from `cli/design.py` inside the function because `cli/design.py:7` imports `tokens` at its top. The import cycle is dodged by hiding the dependency inside the function, where nothing at module level shows that the two modules depend on each other.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F53** `src/causeurs/cli/design.py:1` — the design scan is the helper behind `python -m causeurs.cli.tokens scan`, not a command, but it sits in `cli/` among the commands with no `__main__` block and no `python -m` test, the two entries of `KNOWN_COMMAND_BREACHES`. A helper living in the commands' package keeps the rule that every module there runs as `python -m` from holding.
  Owner: fix (*The architecture fixes* in the roadmap).

### Leftovers

Read: every public name, field, constant, enum value, setting, CSS class and template under `src/` against its uses in `src/`, and `fakes.py` and `factories.py` against the tests.

- **F54** `src/causeurs/services/salons.py:396` — `SalonService.running_salon_id` is used only by tests; nothing in `src/` calls it. It can fall out of step with how the service actually reports a running engine.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F55** `src/causeurs/store/agents.py:71` — `create_agent` is used only by tests; production creates agents through `AgentService.create` and `evolution_store.add_agent`. The store function writes no evolution change and can drift from the real creation path.
  Owner: fix (*The architecture fixes* in the roadmap).
- **F56** `src/causeurs/store/schema.py:21` — `ALL_TABLES` is used only by `tests/test_migrations.py`; nothing in `src/` creates tables from it. The list of models must be kept by hand beside the migrations, which build the schema from frozen SQL.
  Owner: fix (*The architecture fixes* in the roadmap).

## The review (2026-12-21)

The reviewer checked the findings against the code: F1, F2, F7 and F30 are no breach of a rule, the rest are real; no breach the reviewer looked for was missing. The owner settled every finding the same day: all fixed, except F1, F2 and F7, left for the reasons written under them, since they have no practical effect and add no legacy.

The scans themselves were strengthened in review, in `tests/test_code_rules.py`: made-up cases now prove the owner check on a table reached through its module, the `__main__` check and `Markup` called as an attribute; and the scans now see a store module imported with plain `import`, a clock function imported by name (`from asyncio import sleep`), a module or `datetime`'s classes imported under another name, `datetime.datetime.now()`, and `Markup` imported under another name. What a scan still cannot see is written in the module's docstring.

## Closed (2026-12-22)

Every finding marked *fix* is fixed on the branch `architecture-fixes`, except F3, which has a plan of its own (*The engine split* in the roadmap). The lists of known breaches in `tests/test_code_rules.py` are empty, and a seventh rule holds the words in `texts/`. File and line numbers above are those of 4185aa3.

F3 is closed on the branch `engine-split` (2026-12-22): `engine/salon_engine.py` keeps the beat loop, and each other concern has a module of its own (architecture decision 15). A test in `tests/test_layers.py` holds which of them may import which.
