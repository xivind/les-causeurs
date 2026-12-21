# The Architecture Check — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **For the builder (opencode):** you follow `CLAUDE.md`, sections *Who builds what* and *How the builder works*. First check that your copy of `main` is at the commit the start note on the note board names (that commit holds this plan and the architecture's new sentence on texts in decision 15), then create the branch `architecture-check` from it: `git fetch origin`, then `git switch --no-track -c architecture-check origin/main`. Do the tasks in order, one commit each, on that branch. After each task's check passes and before its commit, append the task's entry to the *Progress log* at the end of this file; every commit step adds this file too. Report the check's exit code in each entry (`./causeurs.sh check; echo "exit=$?"`). If a step fails in a way this plan does not describe, write it in the log and stop. **Nothing under `src/` changes in this plan**: you write tests and a document. A breach you find is listed, never fixed.

**Goal:** The code of `main` is checked against the architecture before phase 5 adds more. Rules a scan can check become tests that fail on any new breach; the rest is read, one principle and decision at a time, and written down as findings for the owner to settle.

**Architecture:** One new test module, `tests/test_code_rules.py`, scans the source with Python's `ast` and `tokenize`. Each scan is a private function that takes the sources as a mapping from path to text, so a test can feed it a few lines of made-up code and prove what it catches, and another test runs it on the repository. A breach the owner has not settled yet is listed by name in the test, so the test passes today, fails on a new breach, and fails when a listed breach is fixed until it is struck off. The findings go in a new document, `docs/architecture-check.md`.

**Tech Stack:** Python 3.11, pytest, the standard library's `ast`, `tokenize`, `re`. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md` (*Principles* 1 to 8, *Constraints*, *Decisions* 1 to 17), `CLAUDE.md` (*Hard rules*), `docs/roadmap.md` (*Between 4c and 5 — The architecture check*).

## Settled with the owner (2026-12-21)

- **Texts (decision 15).** Every word a Python module shows lives in `texts/`, in any layer: the names of states and modes, the lines for changes, titles, messages. The icons and CSS classes beside them stay with the screen. A template's own fixed words (its headings, labels and buttons) stay in the template. Decision 15 says so since 2026-12-21. So `STATES`, `MODE_LINES`, the words in `SEAT_LOOKS`, `CAP_REACHED`, `HAND_UP` and `SNOOZED`, `CHANGE_TEXTS` and `CLEARED_TEXTS` (`web/live.py`), `FLOOR_RULES` and the titles and lines in `SECTIONS` (`web/settings.py`), `NOT_FOUND` (`web/agents.py`, `web/salons.py`, `web/settings.py`) and `WRONG_PASSWORD` (`web/session.py`) are findings, and so is any other word of that kind you find.
- **Time and chance are injected in the whole app** (principle 7), not only in the engine and the Director: this widens CLAUDE.md's hard rule 4 by the owner's decision, and is no contradiction of it. A module may read the real clock, sleep on real time, or make a random source only in `wiring.py`, `clock.py` and the commands (`cli/`), which are entry points. Using `random.Random` as a type is fine.
- **Six rules become tests:** each table read and written by its owner only; time and chance injected; every `# type: ignore` and `# noqa` says why; every command runs as `python -m`; one Uvicorn worker; raw HTML only where the reviewer has read it.
- **The reading adds a category of its own:** anything that duplicates, works around, or is left over, which can become legacy debt.
- **Known breaches are listed, not fixed.** The owner goes through the findings afterwards: fix, leave (with the reason written down), or *Later*. Fixes get a plan of their own.

## What the spike showed (2026-12-21)

The reviewer ran every test of Tasks 1 to 3 on throwaway code against `main` after the 4c merge. Each passes with exactly the known lists below, and each made-up case gives exactly the breaches written here.

- Tables: two breaches, both reading the agents owner's `Agent` table from the salon owner: `cast` in `store/salon.py` and `_message_views` in `store/views.py`. Ten foreign keys cross owners (listed in Task 5); a foreign key is allowed, but reading through one is not, and no scan can see that.
- Time and chance: two breaches, `datetime.now` in `_step_3` of `store/migrations.py`, and `asyncio.wait_for` in `_next` of `web/live.py`, a wait of `QUIET_SECONDS` (15) on the real clock, which the tests get around by patching the constant.
- Silenced checks: 54 `# noqa` and `# type: ignore` comments in `src/` and `tests/`, each with its reason.
- Commands: `cli/design.py` has no `__main__` block and no `python -m` test. It is the scan behind `python -m causeurs.cli.tokens scan`, not a command of its own, and `cli/tokens.py` imports it inside a function to dodge an import cycle.
- Raw HTML: `Markup(` is called once in `web/render.py`, 12 times in `web/live.py` and 4 times in `web/dashboard.py`. The reviewer read each: our own icons, tags around text that is escaped, names escaped before they are marked. No template uses `|safe` or turns autoescape off; the template environment escapes `.html`. The test counts calls per module, so a changed call where one already was passes unseen: a limit the owner accepts, since a new place is what matters.
- Found by the fresh reader of this plan: `_step_2` of `store/migrations.py` queries through the table classes `Invitation` and `Message`, which decision 16 forbids; `SalonService.running_salon_id` (`services/salons.py:396`) and `create_agent` (`store/agents.py:71`) are used only by tests.
- One worker: the Dockerfile passes `"--workers", "1"`; `causeurs.sh dev` runs Uvicorn with `--reload`, which is one process.

## Global Constraints

Every task's requirements include these. Values are exact.

- `./causeurs.sh check` passes before every commit (exit code 0). No new dependency.
- **No file under `src/` changes.** No existing test changes. If a step seems to need either, stop and log it.
- Every name, text and value given here is exact, character for character: the test names, the constants and their contents, the headings of the document. A docstring may be wrapped across lines to stay within the line length; its words stay as given.
- Every function in the tests has type hints. ruff's limits hold (at most 12 branches, 6 returns and 5 parameters per function; one condition per `assert`): split a scan into helpers where it needs to. No `# noqa` to get past a limit.
- Paths in a breach are relative, with `/`: to `src/causeurs/` for the scans of Tasks 1 to 3 except the silenced checks, which are relative to the repository's root (they scan `tests/` too).
- **A known list is the whole truth.** A scan of the repository is compared with `==` to its known list, never with `<=` or `in`. If the scan finds anything else today, or misses an entry listed here, stop and log what it found: this plan's lists came from the spike, and a difference means the spike or the code changed.
- **Review Focus tests are proven by breaking the code they guard.** After each such test passes, change for a moment the code its line names, run the test, see it fail, restore the code. Log it: "RF n: fails with … changed". A test that still passes tests nothing: stop and log it.
- The findings in Tasks 4 to 6 report what is wrong; they never fix it, and never suggest more than one sentence of fix. Each says where (`path:line`), which rule, and what is wrong. A rule with nothing wrong says `Nothing found.` A finding you are unsure of is written, marked `(unsure)`, never left out.

## File structure

| Path | Responsibility |
|---|---|
| `tests/test_code_rules.py` (new) | The six scans and their tests: Tasks 1 to 3 |
| `docs/architecture-check.md` (new) | The findings: Tasks 4 to 6 |

## Review Focus

1. **A table read by another owner fails the test; a foreign key does not.** Test `test_another_owners_table_is_a_breach` (Task 1). Guards: the skipping of a `ForeignKeyField`'s first argument; the check that the table's owner is another.
2. **Real time and chance outside the entry points fail the test; `random.Random` as a type does not.** Test `test_a_real_clock_or_chance_is_a_breach` (Task 2). Guards: the skipping of `wiring.py`, `clock.py` and `cli/`; that only calls count, not annotations.
3. **A silenced check without a reason fails the test, and a `# noqa` inside a string does not.** Test `test_a_silenced_check_needs_its_reason` (Task 3). Guards: the search after the directive's end; reading comment tokens only.
4. **The known lists are compared whole.** Tests `test_the_tables_keep_their_owners`, `test_time_and_chance_are_injected`, `test_every_command_runs_as_python_m` (Tasks 1 to 3). Guard: the `==`.
5. **The findings cover every principle and decision**, each with what was read, and the known breaches are among them (Tasks 4 to 6). Checked by the reviewer, not by a test.

---

### Task 1: Each table has one owner

**Files:**
- Create: `tests/test_code_rules.py`

**Interfaces:**
- Module docstring: `Rules of the architecture and CLAUDE.md that a scan of the code can check. A breach the owner has not settled is listed by name, so a new one fails and a fixed one must be struck off.`
- `ROOT = Path(__file__).resolve().parents[1]`, `SRC = ROOT / "src" / "causeurs"`.
- `_sources(root: Path, base: Path) -> dict[str, str]`: every `*.py` file under `root`, sorted, keyed by its path relative to `base` as POSIX text, valued by its text read as UTF-8.
- `_where(node: ast.AST, parents: Mapping[ast.AST, ast.AST]) -> str`: the name of the nearest enclosing `def`, `async def` or `class`, or `"<module>"`. `parents` maps each node to its parent (build it once per module with `ast.walk` and `ast.iter_child_nodes`).
- Constants, exact:

```python
OWNERS: Mapping[str, str] = {
    "store/agents.py": "agents",
    "store/evolution.py": "agents",
    "store/salon.py": "salon",
    "store/views.py": "salon",
    "store/streams.py": "streams",
    "store/settings.py": "settings",
}
NO_OWNER = frozenset(
    {
        "store/__init__.py",
        "store/db.py",
        "store/schema.py",
        "store/migrations.py",
        "store/backup.py",
    }
)
KNOWN_OWNER_BREACHES = frozenset(
    {("store/salon.py", "cast", "Agent"), ("store/views.py", "_message_views", "Agent")}
)
```

- `_owner_breaches(sources: Mapping[str, str]) -> set[tuple[str, str, str]]`, each breach `(path, where, table)`. It decides so:
  - **A table** is a class defined at the top of a module in `OWNERS` with the plain name `BaseModel` among its bases. Its owner is that module's owner.
  - **In a module of `OWNERS`**, a breach is each use of another owner's table: a load of a name that a `from causeurs.store... import` bound to that table (under its alias, if any), or an attribute `<module>.<Table>` on a name that such an import bound to a module (`from causeurs.store import agents`). Not a breach: the first positional argument of a call to `ForeignKeyField`; the import statement itself; the module's own tables. The breach names the table by its class name, not its alias, and `where` is `_where` of the use.
  - **Outside `store/`**, a breach is each table a `from causeurs.store... import` names, with `where` `"<import>"`; and each attribute `<module>.<Table>` on a name that such an import bound to a module (`from causeurs.store import salon as salon_store`, then `salon_store.Message`), with `where` from `_where`.
  - Modules in `NO_OWNER` are not scanned: they see every table by design (the schema, the migrations, the backup).

- [ ] **Step 1: Write the tests.**
  - `test_every_store_module_has_an_owner_or_none`: the paths of `_sources(SRC, SRC)` that start with `store/` equal `set(OWNERS) | NO_OWNER`.
  - `test_another_owners_table_is_a_breach` (RF 1): `_owner_breaches` of these five made-up modules equals exactly `{("store/salon.py", "names", "Agent"), ("store/salon.py", "first", "Agent"), ("services/x.py", "<import>", "Message"), ("services/y.py", "rows", "Message")}`:

```python
{
    "store/agents.py": "class Agent(BaseModel):\n    name = CharField()\n",
    "store/salon.py": (
        "from causeurs.store.agents import Agent as A\n"
        "from causeurs.store import agents\n\n"
        "class Message(BaseModel):\n"
        "    author = ForeignKeyField(A)\n\n"
        "def names():\n"
        "    return Message.select(Message, A).join(A)\n\n"
        "def first():\n"
        "    return agents.Agent.get()\n"
    ),
    "store/views.py": (
        "from causeurs.store.salon import Message\n\ndef rows():\n    return Message.select()\n"
    ),
    "services/x.py": "from causeurs.store.salon import Message\n",
    "services/y.py": (
        "from causeurs.store import salon as salon_store\n\n"
        "def rows():\n"
        "    return salon_store.Message.select()\n"
    ),
}
```

  - `test_the_tables_keep_their_owners` (RF 4): `_owner_breaches(_sources(SRC, SRC)) == KNOWN_OWNER_BREACHES`.
- [ ] **Step 2: Run** `uv run pytest tests/test_code_rules.py -v`. Expected: FAIL (`_owner_breaches` is not defined).
- [ ] **Step 3: Write the scan**, with `KNOWN_OWNER_BREACHES` empty for a moment, and run the tests. Expected: `test_the_tables_keep_their_owners` fails and names exactly the two known breaches; the other two pass. Then fill in the known list as given, and run again. Expected: 3 passed.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 1 (the `ForeignKeyField` skip removed: the made-up case gains `("store/salon.py", "Message", "Agent")`; the owner comparison removed: the case gains `("store/views.py", "rows", "Message")`; the attribute check outside `store/` removed: `("services/y.py", "rows", "Message")` is missed); RF 4 (an extra entry put in `KNOWN_OWNER_BREACHES` for a moment: the test fails, as it must; it would pass with `<=` in place of `==`; take the entry out).
- [ ] **Step 5: Commit** `git commit -m "Test that each table is read by its owner only"`.

---

### Task 2: Time and chance are injected

**Files:**
- Modify: `tests/test_code_rules.py`

**Interfaces:**
- Consumes: `_sources`, `_where`, `SRC` (Task 1).
- Constants, exact:

```python
CLOCK_FREE = frozenset({"wiring.py", "clock.py"})
CLOCK_CALLS = frozenset(
    {
        ("datetime", "now"),
        ("datetime", "utcnow"),
        ("datetime", "today"),
        ("date", "today"),
        ("asyncio", "sleep"),
        ("uuid", "uuid1"),
        ("uuid", "uuid4"),
        ("os", "urandom"),
        ("asyncio", "wait_for"),
        ("asyncio", "timeout"),
    }
)
CHANCE_MODULES = frozenset({"random", "secrets"})
NO_FROM_IMPORT = frozenset({"time", "random", "secrets", "uuid"})
KNOWN_CLOCK_BREACHES = frozenset(
    {
        ("store/migrations.py", "_step_3", "datetime.now"),
        ("web/live.py", "_next", "asyncio.wait_for"),
    }
)
```

- `_clock_breaches(sources: Mapping[str, str]) -> set[tuple[str, str, str]]`, each breach `(path, where, what)`. Modules in `CLOCK_FREE` and under `cli/` are skipped. In every other module, a breach is:
  - `import time` (any `import` naming the module `time`): what `"import time"`;
  - a `from <m> import ...` with `<m>` in `NO_FROM_IMPORT`: what `f"from {m} import"`;
  - a call whose function is an attribute of a plain name, `<name>.<attr>(...)`, where `(name, attr)` is in `CLOCK_CALLS` or `name` is in `CHANCE_MODULES`: what `f"{name}.{attr}"`.
  An annotation such as `rng: random.Random` is no call, so it is no breach. `where` is `_where` of the statement or the call.

- [ ] **Step 1: Write the tests.**
  - `test_a_real_clock_or_chance_is_a_breach` (RF 2): with `code` the text below, `_clock_breaches({"engine/x.py": code, "wiring.py": code, "cli/y.py": code})` equals exactly `{("engine/x.py", "now", "datetime.now"), ("engine/x.py", "wait", "asyncio.sleep"), ("engine/x.py", "make", "random.Random")}`; and `_clock_breaches({"rules/z.py": "import time\nfrom uuid import uuid4\n"})` equals exactly `{("rules/z.py", "<module>", "import time"), ("rules/z.py", "<module>", "from uuid import")}`.

```python
code = (
    "import asyncio, random\n"
    "from datetime import UTC, datetime\n\n"
    "def pick(rng: random.Random) -> datetime:\n"
    "    return datetime(2026, 1, 1, tzinfo=UTC)\n\n"
    "def now() -> datetime:\n"
    "    return datetime.now(UTC)\n\n"
    "async def wait() -> None:\n"
    "    await asyncio.sleep(0)\n\n"
    "def make() -> random.Random:\n"
    "    return random.Random(3)\n"
)
```

  - `test_time_and_chance_are_injected` (RF 4): `_clock_breaches(_sources(SRC, SRC)) == KNOWN_CLOCK_BREACHES`.
- [ ] **Step 2: Run** `uv run pytest tests/test_code_rules.py -v`. Expected: FAIL (`_clock_breaches` is not defined).
- [ ] **Step 3: Write the scan**, with `KNOWN_CLOCK_BREACHES` empty for a moment, and run the tests. Expected: `test_time_and_chance_are_injected` fails and names exactly the two known breaches. Then fill in the known list, and run again. Expected: 5 passed.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 2 (the `cli/` skip removed: the made-up case gains `cli/y.py`'s three; `CHANCE_MODULES` emptied: `random.Random` is missed).
- [ ] **Step 5: Commit** `git commit -m "Test that time and chance are injected"`.

---

### Task 3: Four rules of CLAUDE.md

**Files:**
- Modify: `tests/test_code_rules.py`

**Interfaces:**
- Consumes: `_sources`, `ROOT`, `SRC` (Task 1).
- **Silenced checks (hard rule 1).** Constants, exact: `DIRECTIVE = re.compile(r"#\s*(?:noqa|type:\s*ignore)\b(?:\[[^\]]*\])?(?::\s*[A-Z0-9, ]+)?")` and `REASON = re.compile(r"#\s*\w")`. `_comment_breaches(sources: Mapping[str, str]) -> set[tuple[str, str]]`, each breach `(path, comment)`: for every comment token (`tokenize.COMMENT`, so strings are never read) that `DIRECTIVE` finds, a breach unless `REASON` finds a match in the comment after the directive's end. `comment` is the token's text, stripped.
- **Commands (CLAUDE.md, *A command is tested as it is run*).** `KNOWN_COMMAND_BREACHES = frozenset({("cli/design.py", "no __main__ block"), ("cli/design.py", "no python -m test")})`. `_command_breaches(commands: Mapping[str, str], tests: Iterable[str]) -> set[tuple[str, str]]`: `commands` maps each `cli/` module's path to its text, `tests` gives the text of each `tests/test_*.py`. For each module except `cli/__init__.py`: `(path, "no __main__ block")` unless a top-level `if` compares the name `__name__` with the constant `"__main__"`; `(path, "no python -m test")` unless some test's text contains `"-m", "causeurs.cli.<stem>"` exactly, with its quotes, `<stem>` the module's file name without `.py`.
- **One Uvicorn worker (hard rule 3).** No scan function; the test reads the files.
- **Raw HTML (hard rule 8).** `MARKUP_READ: Mapping[str, int] = {"web/render.py": 1, "web/live.py": 12, "web/dashboard.py": 4}`: the places the reviewer has read. `_markup_counts(sources: Mapping[str, str]) -> dict[str, int]`: per module, the number of calls whose function is the name `Markup` or an attribute named `Markup`; modules with none left out.

- [ ] **Step 1: Write the tests.**
  - `test_a_silenced_check_needs_its_reason` (RF 3): `_comment_breaches` of these made-up modules equals exactly `{("a.py", "# noqa: E501"), ("d.py", "# type: ignore")}`:

```python
{
    "a.py": "x = 1  # noqa: E501\n",
    "b.py": "x = 1  # noqa: E501  # a long URL\n",
    "c.py": "x = y()  # type: ignore[no-untyped-call]  # Peewee has no hints\n",
    "d.py": "x = y()  # type: ignore\n",
    "e.py": 's = "# noqa"\n',
}
```

  - `test_every_silenced_check_says_why`: `_comment_breaches(_sources(SRC, ROOT) | _sources(ROOT / "tests", ROOT)) == set()`.
  - `test_every_command_runs_as_python_m` (RF 4): with the `cli/` entries of `_sources(SRC, SRC)` and the texts of `sorted((ROOT / "tests").glob("test_*.py"))`, `_command_breaches(...) == KNOWN_COMMAND_BREACHES`.
  - `test_one_uvicorn_worker`: the Dockerfile contains `"--workers", "1"`; `causeurs.sh` contains `uv run uvicorn` exactly once, contains `uvicorn causeurs.web.app:create_app --factory --reload`, and does not contain `--workers`; `docker-compose.yml` does not contain `command:`; none of `Dockerfile`, `causeurs.sh`, `docker-compose.yml`, `scripts/lib.sh` contains `WEB_CONCURRENCY`.
  - `test_raw_html_only_where_it_was_read`: `_markup_counts(_sources(SRC, SRC)) == MARKUP_READ`; every file under `src/causeurs/web/templates/` ends in `.html`, and none matches `\|\s*safe\b` or `autoescape\s+false`; with `autoescape = templates.env.autoescape` (`templates` imported at the top of the module from `causeurs.web.render`), `assert callable(autoescape)`, then `assert autoescape("page.html") is True`: two asserts (ruff PT018), and the `callable` check is what lets mypy accept the call.
- [ ] **Step 2: Run** `uv run pytest tests/test_code_rules.py -v`. Expected: FAIL (the new functions are not defined).
- [ ] **Step 3: Write the scans**, with `KNOWN_COMMAND_BREACHES` empty for a moment, and run the tests. Expected: `test_every_command_runs_as_python_m` fails and names exactly the two known breaches; the other new tests pass. Then fill in the known list, and run again. Expected: 10 passed.
- [ ] **Step 4: Run** `./causeurs.sh check`. Expected: exit 0. Prove, logged: RF 3 (`REASON` searched in the whole comment instead of after the directive: `a.py` is missed; each line searched with `DIRECTIVE` instead of the comment tokens: `e.py` is gained); the worker test (`"--workers", "1"` changed to `"2"` in the Dockerfile for a moment: it fails); the raw HTML test (one `Markup(` added in `web/live.py` for a moment: it fails). Restore every file you changed for a proof, and check with `git status` that nothing under `src/` or the Dockerfile is left changed.
- [ ] **Step 5: Commit** `git commit -m "Test four rules of CLAUDE.md"`.

---

### Task 4: The findings, principles 1 to 8

**Files:**
- Create: `docs/architecture-check.md`

**The document's form**, exact (Tasks 5 and 6 add to it):

```markdown
# The architecture check

The code of `main` at <the commit you branched from, `git rev-parse --short origin/main`>, read against the architecture's principles and decisions (`docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`), and for duplicates, workarounds and leftovers. Rules a scan can check are tests in `tests/test_code_rules.py`; their known breaches are findings here too. The owner settles each finding: fix, leave (with the reason), or *Later*.

## Principles

### Principle 1. Public, and works anywhere

Read: <one line: what you read for this rule>.

- **F1** `path/to/file.py:123` — <what is wrong, one or two sentences>.
  Owner:
```

- One `###` section per rule, in the architecture's order, its heading the rule's number and title as the architecture writes them (`### Principle 4. Behaviour is rules and values, not machinery`, `### Decision 15. Modules, layers and kinds of agent`).
- Under each heading, `Read:` and one line, then the findings, or `Nothing found.` Where a rule asks for a list under `Read:` (the routes of decision 3, the long modules of principle 6), the list follows as bullets.
- Findings are numbered `F1`, `F2`, … through the whole document, in order. Each ends with a line `  Owner:` left empty for the owner.
- A breach a test lists names the test: "Listed in `KNOWN_OWNER_BREACHES`."
- A finding that breaks two rules is written once, under the first, and named under the second: "See F3."

**What to look for**, rule by rule. **Check every bullet of each rule as the architecture writes it.** The tables below only add where to look and the points easiest to miss; a bullet they do not name is checked all the same.

**CLAUDE.md's hard rules** that no test holds are read under the rule they belong to: 2 (no real model calls in tests) under decision 13; 5 (write first, then publish) under decision 15; 6 (salon events and admin feedback apart) under decision 4; 7 (the prompt order) under decision 6; 9 (tokens only, no money) under decision 6; 10 (public repository) under principle 1; 11 (only planned dependencies) under principle 3; 12 (no Node, no build step) under decision 3. Name the hard rule in the finding: "Hard rule 9; decision 6."

| Principle | Look for | Where |
|---|---|---|
| 1. Public | Personal paths (`/home/`, `/mnt/`, `~/`), host names, IP addresses other than `127.0.0.1` and `0.0.0.0`, e-mail addresses, keys; names of other projects (hard rule 10) | The whole repository except `uv.lock`, `.venv/`, `src/causeurs/static/vendor/`; grep |
| 2. The database is the truth | State the screen shows or the engine needs that lives only in memory and would be lost on a restart; anything published before it is stored | `engine/`, `services/` |
| 3. Reuse before build | Code that does what the standard library or a dependency in `pyproject.toml` already does; a dependency in `pyproject.toml` that no plan in `docs/superpowers/plans/` names (hard rule 11) | Everything under `src/`; `pyproject.toml` |
| 4. Rules and values | A number in the logic that should be a setting; code that asks which mode it is in (`Mode.` compared, or a branch on the mode) outside `modes/`, `texts/` and `catalog/` | `engine/`, `services/`, `actions/`, `rules/`, `prompts/` |
| 5. Layers, interfaces | A module that uses another part's private names (`_name`) from outside it; a part that hands out its insides (a Peewee row, a mutable collection it keeps) | Everything under `src/`; the layers themselves are tested |
| 6. Modular | A module that holds more than one concern. For every module over 500 lines (`wc -l`), say in one line under `Read:` what it holds, and write a finding if it is more than one concern | Everything under `src/` |
| 7. Test-first, testable | A public function, or a module, that no test reaches; time and chance outside the entry points (Task 2's breaches). A route counts as reached when a test requests its URL; a hook a framework calls (`db_value`, `python_value`) or a method a `Protocol` names (`now`, `sleep`) is used by design. Grep the other names in `tests/` | Everything under `src/` |
| 8. The design profile | A colour, size, spacing or timing written in Python that ends up in HTML (the CSS and templates are scanned by `tests/test_design_scan.py`) | `web/` |

**Known, to write under principle 7:** `src/causeurs/store/migrations.py`, `_step_3`, `datetime.now`; `src/causeurs/web/live.py`, `_next`, `asyncio.wait_for` (both listed in `KNOWN_CLOCK_BREACHES`).

**Then the Constraints.** After the principles, add `## Constraints` with one section, `### Private by default`, in the same form. Look for: a port published on every address (`0.0.0.0` on the host side in `docker-compose.yml`, or a host with no address); a route a browser reaches without the password, other than the sign-in page, `/health` and static files; anything sent to a model that was not put into the salon; a log line that carries a prompt, a reply or a secret (every `logger.` call). Where: `docker-compose.yml`, `causeurs.sh`, `web/`, `engine/`, `services/`, `llm/`.

- [ ] **Step 1: Read** each principle, then the code the table names, and write its section; then the Constraints.
- [ ] **Step 2: Check** that the document has the eight principles in order and then the Constraints, each with `Read:`, and that every finding has `path:line`.
- [ ] **Step 3: Run** `./causeurs.sh check`. Expected: exit 0 (ruff formats Python blocks inside `docs/*.md`; this document should have none).
- [ ] **Step 4: Commit** `git commit -m "Read the code against the principles"`.

---

### Task 5: The findings, decisions 1 to 17

**Files:**
- Modify: `docs/architecture-check.md`

Add `## Decisions` after the Constraints, one section per decision in the form of Task 4. For a decision whose subject is not built yet (files and the Whiteboard, decision 11, mostly), say what of it exists and read only that.

| Decision | Look for | Where |
|---|---|---|
| 1. Engine in the web process | An engine made anywhere but the salon service; a way to run two salons at once | `services/`, `engine/`, `wiring.py`, `web/app.py` |
| 2. SQLite with Peewee | Anything written to disk but the database and the backup | Everything under `src/` |
| 3. htmx and SSE | Every route: list its method and path under `Read:`, and write a finding for each that names an action instead of a thing, changes something on a GET, or uses POST where the decision says PUT, PATCH or DELETE | `web/` |
| 4. Toasts apart from the salon | A salon event that carries admin feedback; a toast or a Salon stream line that carries what a model or the Chair wrote | `engine/recorder.py`, `services/`, `texts/toasts.py`, `services/stream_lines.py` |
| 5. Bootstrap, Lucide, tokens | An emoji in the interface other than the reactions | `web/`, its templates |
| 6. Model calls | A model call not made through the one client; a retry outside its rule; a price, cost or currency anywhere a user sees (hard rule 9: grep `price`, `cost`, `USD`, `money`, `\$` in `src/` and judge each hit); a log line that carries a prompt, a reply or a secret (every `logger.` call) | `llm/`, `engine/`, `services/` |
| 7. One structured reply | An action's logic or texts outside its module in `actions/` | `actions/`, `engine/`, `prompts/` |
| 8. Independent loops | A listen call made otherwise than the decision says (the speaking prompt with a listen ending, lowered effort) | `engine/`, `prompts/` |
| 9. The Director | A model picking the speaker; the Rapporteur or the auto Chair as a candidate; a branch on the mode | `rules/`, `engine/` |
| 10. Fixed-job models | A model name written in the code | Everything under `src/` |
| 11. Files, drawings, avatars | Model-written SVG or HTML shown anywhere | `web/` |
| 12. The container | What the decision says of the image, the compose file, the health check, the logs, the secrets | `Dockerfile`, `docker-compose.yml`, `causeurs.sh`, `scripts/lib.sh`, `config/` |
| 13. Testing | A test that calls a real endpoint without the `live` mark; a test that sleeps on real time for more than a yield (`asyncio.sleep(0)`) | `tests/` |
| 14. Reasoning models | Reasoning text sent back in a prompt or shown to another agent | `engine/`, `prompts/`, `services/` |
| 15. Modules, layers, kinds | **Texts**: every word a user or an agent sees that sits in Python outside `texts/` (the settled rule above; an action's own texts stay in its module), and every text written in two places. **Owners**: every read of another owner's table through a foreign key (the ten below); a Peewee row passed out of `store/`. **Write first, then publish**: a publish before its store. **Kinds**: a place that treats the Rapporteur or the auto Chair as a member | Everything under `src/` |
| 16. Migrations | A step that uses the table classes (which change) instead of frozen SQL or `playhouse.migrate` | `store/migrations.py` |
| 17. Orders | A service that writes a running salon's state itself instead of sending an order | `services/`, `engine/orders.py` |

**The foreign keys that cross owners**, from the spike. Reading through one (`message.author.name`, `row.agent`) reads the other owner's table:

| Module | Table | Field to |
|---|---|---|
| `store/evolution.py` | `AgentChange` | `Salon` |
| `store/salon.py` | `Invitation`, `Mention`, `Message`, `Reaction`, `Report`, `Salon`, `TokenUsage` | `Agent` |
| `store/streams.py` | `StreamEntry` | `Agent`, `Salon` |

**Known, to write under decision 15:** the texts the settled rule names (each constant once, with its line; the three `NOT_FOUND` as one finding naming all three lines); `cast` in `store/salon.py` and `_message_views` in `store/views.py` (listed in `KNOWN_OWNER_BREACHES`); `author_name` in `store/salon.py`, which reads `Agent` through `message.author`.

**Known, to write under decision 16:** `_step_2` in `store/migrations.py` queries through the table classes `Invitation` and `Message` (imported at the top of the module), which change with the code.

- [ ] **Step 1: Read** each decision, then the code the table names, and write its section.
- [ ] **Step 2: Check** that the document has all seventeen decisions in order, each with `Read:`; that the known findings above are there; that every finding has `path:line`.
- [ ] **Step 3: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 4: Commit** `git commit -m "Read the code against the decisions"`.

---

### Task 6: Duplicates, workarounds and leftovers

**Files:**
- Modify: `docs/architecture-check.md`

Add `## Duplicates, workarounds and leftovers` last, with three sections in the form of Task 4: `### Duplicates`, `### Workarounds`, `### Leftovers`. A finding here names no rule: it says what could become legacy debt and why, in one or two sentences.

| Section | Look for |
|---|---|
| Duplicates | Two ways of doing one thing; the same value, text, query or helper written in two places; two names for one thing |
| Workarounds | An import inside a function to dodge a cycle; a special case for one caller; a `cast()` or `type: ignore` that hides a design problem rather than a library's missing hints; a comment saying *for now*, *TODO*, *hack*, *workaround*, *temporary* or *until* |
| Leftovers | A function, field, parameter, constant, enum value, setting, CSS class or template that nothing in `src/` uses (only tests, or nothing); code that can no longer run |

**Known, to write:** under *Workarounds*, `cli/tokens.py`'s import of `scan` inside `main` to dodge the cycle with `cli/design.py`; under *Leftovers*, `SalonService.running_salon_id` (`services/salons.py:396`) and `create_agent` (`store/agents.py:71`), which only tests use. `cli/design.py`'s two command breaches (listed in `KNOWN_COMMAND_BREACHES`) go under *Workarounds* with it, as one finding: a helper module sitting in `cli/` among the commands.

- [ ] **Step 1: Read** the whole of `src/` and `tests/` for the three kinds, with grep where it helps (`grep -rn "TODO\|for now\|hack\|workaround\|temporary" src/ tests/`; for each public name you suspect, `grep -rn "<name>" src/ tests/`). In `tests/`, look also at `fakes.py` and `factories.py` (a helper no test uses; two helpers for one thing) and at tests of behaviour the code no longer has. Routes, framework hooks and `Protocol` methods count as used, as in principle 7.
- [ ] **Step 2: Check** that every known breach of Tasks 1 to 3 is a finding somewhere in the document: two in `KNOWN_OWNER_BREACHES`, two in `KNOWN_CLOCK_BREACHES`, one finding for `KNOWN_COMMAND_BREACHES`.
- [ ] **Step 3: Run** `./causeurs.sh check`. Expected: exit 0.
- [ ] **Step 4: Commit** `git commit -m "List duplicates, workarounds and leftovers"`.

---

## Progress log

The builder appends one entry per task, at most 15 lines: what was done, the commit, the check's exit code, each Review Focus proof, any deviation from this plan and why, anything left undone, open questions. Tasks 4 to 6 also give the number of findings they added.

### Task 1: Each table has one owner

- Done: `tests/test_code_rules.py` with the module docstring, `ROOT`, `SRC`, `_sources`, `_where`, `OWNERS`, `NO_OWNER`, `KNOWN_OWNER_BREACHES`, `_owner_breaches`; tests `test_every_store_module_has_an_owner_or_none`, `test_another_owners_table_is_a_breach`, `test_the_tables_keep_their_owners`.
- Tests: saw `NameError: name '_owner_breaches' is not defined` first; with an empty known list, `test_the_tables_keep_their_owners` failed naming exactly `("store/salon.py", "cast", "Agent")` and `("store/views.py", "_message_views", "Agent")`; with the list filled in, 3 passed.
- Commit: `Test that each table is read by its owner only`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1125 passed).
- RF 1: fails with the `ForeignKeyField` skip removed, gaining `("store/salon.py", "Message", "Agent")`; fails with the owner comparison removed, gaining `("store/views.py", "rows", "Message")`; fails with the attribute check outside `store/` removed, missing `("services/y.py", "rows", "Message")`.
- RF 4: fails with an extra entry in `KNOWN_OWNER_BREACHES` (the `==` comparison catches it).
- Deviations: the module docstring is wrapped across lines to meet the line length. Left undone: none. Open questions: none.

### Task 2: Time and chance are injected

- Done: `CLOCK_FREE`, `CLOCK_CALLS`, `CHANCE_MODULES`, `NO_FROM_IMPORT`, `KNOWN_CLOCK_BREACHES`; `_clock_import_breaches`, `_clock_call_breaches`, `_clock_breaches`; tests `test_a_real_clock_or_chance_is_a_breach`, `test_time_and_chance_are_injected`.
- Tests: saw `NameError: name '_clock_breaches' is not defined` first; with an empty known list, `test_time_and_chance_are_injected` failed naming exactly `("store/migrations.py", "_step_3", "datetime.now")` and `("web/live.py", "_next", "asyncio.wait_for")`; with the list filled in, 5 passed.
- Commit: `Test that time and chance are injected`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1127 passed).
- RF 2: fails with the `cli/` skip removed, gaining `("cli/y.py", "now", "datetime.now")`, `("cli/y.py", "wait", "asyncio.sleep")` and `("cli/y.py", "make", "random.Random")`; fails with `CHANCE_MODULES` emptied, missing `("engine/x.py", "make", "random.Random")`.
- Deviations: none. Left undone: none. Open questions: none.

### Task 3: Four rules of CLAUDE.md

- Done: `DIRECTIVE`, `REASON`, `KNOWN_COMMAND_BREACHES`, `MARKUP_READ`; `_comment_breaches`, `_is_main_guard`, `_command_breaches`, `_is_markup_call`, `_markup_counts`; tests `test_a_silenced_check_needs_its_reason`, `test_every_silenced_check_says_why`, `test_every_command_runs_as_python_m`, `test_one_uvicorn_worker`, `test_raw_html_only_where_it_was_read`.
- Tests: saw `NameError` for the new functions first; with an empty known list, `test_every_command_runs_as_python_m` failed naming exactly `("cli/design.py", "no __main__ block")` and `("cli/design.py", "no python -m test")`; with the list filled in, 10 passed.
- Commit: `Test four rules of CLAUDE.md`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1132 passed).
- RF 3: fails with `REASON` searched in the whole comment, missing `a.py` and `d.py`; fails with each line searched with `DIRECTIVE` instead of the comment tokens, gaining `e.py` (and reporting whole lines for `a.py` and `d.py`).
- Worker test: fails with `"--workers", "1"` changed to `"2"` in the Dockerfile. Raw HTML test: fails with one `Markup(` added in `web/live.py` (count 13 against 12). Both files restored; `git status` clean under `src/` and the Dockerfile.
- Deviations: none. Left undone: none. Open questions: none.

### Task 4: The findings, principles 1 to 8

- Done: `docs/architecture-check.md` with the header, the eight principles in order and the Constraints (`Private by default`), each with `Read:`; 6 findings added (F1–F6).
- Findings: F1 `pyproject.toml:11` (`jinja2` unplanned), F2 `pyproject.toml:73` (`shellcheck-py` unplanned), F3 `src/causeurs/engine/salon_engine.py:148` (more than one concern), F4 `src/causeurs/cli/simulate.py:94` (more than one concern, unsure), F5 `src/causeurs/store/migrations.py:214` (`datetime.now`, listed in `KNOWN_CLOCK_BREACHES`), F6 `src/causeurs/web/live.py:327` (`asyncio.wait_for`, listed in `KNOWN_CLOCK_BREACHES`).
- Long modules under principle 6: `engine/salon_engine.py` (994), `store/salon.py` (931), `services/stream_lines.py` (571), `cli/simulate.py` (528), `cli/design.py` (523).
- Commit: `Read the code against the principles`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1132 passed).
- Deviations: none. Left undone: none. Open questions: none.

### Task 5: The findings, decisions 1 to 17

- Done: `docs/architecture-check.md` with `## Decisions` and all seventeen sections in order, each with `Read:`; 39 findings added (F7–F45).
- Decision 3 lists all 40 routes with method, path and line; F8 and F9 are the two reset routes.
- Decision 15: known texts, the three `NOT_FOUND` as F23, `cast` and `_message_views` as F42–F43, `author_name` as F44, `MODE_NAMES` as F31, plus other words of that kind found (F10–F41).
- Decision 16: `_step_2` as F45. Decision 11 reads only the avatar initials helper.
- Commit: `Read the code against the decisions`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1132 passed).
- Deviations: none. Left undone: none. Open questions: none.

### Task 6: Duplicates, workarounds and leftovers

- Done: `docs/architecture-check.md` with `## Duplicates, workarounds and leftovers` and its three sections, each with `Read:`; 11 findings added (F46–F56).
- Duplicates (F46–F51): four `RUNNING_STATES` copies; two `TRAIT_SCALE` copies; `_agents`/`_service`/`_salons` accessors; three case-folding validators; schema-version queries in `store/__init__.py` and `store/migrations.py`; repeated test helpers (unsure).
- Workarounds (F52–F53): `cli/tokens.py:189` inner `scan` import; `cli/design.py`'s two `KNOWN_COMMAND_BREACHES` as one finding, a helper among the commands.
- Leftovers (F54–F56): `SalonService.running_salon_id`, `create_agent`, `ALL_TABLES` (tests only). `.showing` in `app.css` kept: Bootstrap's offcanvas adds it.
- Commit: `List duplicates, workarounds and leftovers`.
- Check: `./causeurs.sh check; echo "exit=$?"` → exit=0 (1132 passed).
- Deviations: none. Left undone: none. Open questions: none.
