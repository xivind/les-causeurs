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
  Owner:
- **F2** `pyproject.toml:73` — `shellcheck-py` is a dev dependency that no plan in `docs/superpowers/plans/` names; the plans name only the `shellcheck` command. Hard rule 11.
  Owner:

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
  Owner:
- **F4** `src/causeurs/cli/simulate.py:94` — the module holds a stand-in model client, floor statistics, argument parsing, the simulation run and report formatting. That is more than one concern in one module. (unsure)
  Owner:

### Principle 7. Test-first, and testable by design

Read: every public function and module under `src/` against the tests, and every real clock, sleep or random source outside the entry points.

- **F5** `src/causeurs/store/migrations.py:214` — `_step_3` calls `datetime.now` on the real clock outside the entry points. Listed in `KNOWN_CLOCK_BREACHES`.
  Owner:
- **F6** `src/causeurs/web/live.py:327` — `_next` waits with `asyncio.wait_for` on real time outside the entry points. Listed in `KNOWN_CLOCK_BREACHES`.
  Owner:

### Principle 8. The GUI follows the design profile

Read: `web/` for colours, sizes, spacing and timing written in Python that reach the HTML.

Nothing found.

## Constraints

### Private by default

Read: `docker-compose.yml`, `causeurs.sh`, `web/`, `engine/`, `services/` and `llm/` for the bind address, the routes open without the password, what goes to a model, and every `logger.` call.

Nothing found.
