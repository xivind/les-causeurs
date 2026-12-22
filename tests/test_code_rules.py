"""Rules of the architecture and CLAUDE.md that a scan of the code can check.

A breach the owner has not settled is listed by name, so a new one fails and a fixed one must
be struck off. A scan sees how a name is written, not what it holds: after
`loop = asyncio.get_running_loop()`, `loop.time()` passes unseen.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

from causeurs.web.render import templates

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "causeurs"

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
        "store/migrations.py",
        "store/backup.py",
    }
)
KNOWN_OWNER_BREACHES: frozenset[tuple[str, str, str]] = frozenset()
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
KNOWN_CLOCK_BREACHES: frozenset[tuple[str, str, str]] = frozenset()
DIRECTIVE = re.compile(r"#\s*(?:noqa|type:\s*ignore)\b(?:\[[^\]]*\])?(?::\s*[A-Z0-9, ]+)?")
REASON = re.compile(r"#\s*\w")
KNOWN_COMMAND_BREACHES: frozenset[tuple[str, str]] = frozenset()
WORDS = re.compile(r"[a-z]{2,} [A-Za-z(]|^ ?[A-Z][a-z]+[.:]?$|^ [a-z]{2,}")
WORDS_ELSEWHERE = ("texts/", "actions/", "names.py", "store/migrations.py")
WORDS_READ = frozenset(
    {
        ("cli/tokens.py", ": written from tokens.json by python -m causeurs.cli.tokens css */"),
        ("cli/tokens.py", "@media (prefers-color-scheme: dark) {"),
        ("engine/reply.py", "cut off"),
        ("engine/reply.py", "empty response (finish_reason: "),
        ("llm/simulated.py", "You are listening, "),
        ("llm/simulated.py", "You are listening, (.+?)\\. New: ([^.]*)\\."),
        ("llm/simulated.py", "provoked you, "),
        ("web/dashboard.py", '<b class="line-name hue-'),
        ("web/live.py", " hue-"),
        ("web/live.py", ' start="'),
        ("web/live.py", '<span class="mention'),
        ("web/render.py", '<svg class="'),
    }
)
MARKUP_READ: Mapping[str, int] = {"web/render.py": 1, "web/live.py": 12, "web/dashboard.py": 4}

_Bindings = tuple[dict[str, tuple[str, str]], dict[str, str]]


def _sources(root: Path, base: Path) -> dict[str, str]:
    return {
        path.relative_to(base).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(root.rglob("*.py"))
    }


def _parse(text: str) -> tuple[ast.Module, dict[ast.AST, ast.AST]]:
    tree = ast.parse(text)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    return tree, parents


def _where(node: ast.AST, parents: Mapping[ast.AST, ast.AST]) -> str:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return current.name
        current = parents.get(current)
    return "<module>"


def _word_breaches(sources: Mapping[str, str]) -> set[tuple[str, str]]:
    """Every string constant the words pattern finds, outside the places words belong."""
    found: set[tuple[str, str]] = set()
    for path, text in sources.items():
        if path.startswith(WORDS_ELSEWHERE):
            continue
        tree, parents = _parse(text)
        excluded: set[ast.AST] = set()
        for node in ast.walk(tree):
            if (
                (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
                or (
                    isinstance(node, ast.Assign)
                    and any(
                        isinstance(target, ast.Name) and target.id == "__all__"
                        for target in node.targets
                    )
                )
                or (
                    isinstance(node, ast.AnnAssign)
                    and (isinstance(node.target, ast.Name) and node.target.id == "__all__")
                )
            ):
                excluded.add(node)
            elif isinstance(node, ast.Call):
                func = node.func
                logger_call = (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "logger"
                    and func.attr
                    in {"debug", "info", "warning", "error", "critical", "exception", "log"}
                )
                quiet_call = isinstance(func, ast.Name) and func.id in {
                    "TypeVar",
                    "TypeError",
                    "ValueError",
                    "AssertionError",
                }
                if logger_call or quiet_call:
                    excluded.add(node)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if not WORDS.search(node.value):
                continue
            current: ast.AST | None = node
            skipped = False
            while current is not None:
                if current in excluded:
                    skipped = True
                    break
                current = parents.get(current)
            if not skipped:
                found.add((path, node.value))
    return found


def _is_table(node: ast.ClassDef) -> bool:
    return any(isinstance(base, ast.Name) and base.id == "BaseModel" for base in node.bases)


def _tables(sources: Mapping[str, str]) -> dict[tuple[str, str], str]:
    found: dict[tuple[str, str], str] = {}
    for path, owner in OWNERS.items():
        text = sources.get(path)
        if text is None:
            continue
        tree = ast.parse(text)
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and _is_table(node):
                found[(path, node.name)] = owner
    return found


def _dotted(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return None if head is None else f"{head}.{node.attr}"
    return None


def _store_module_path(module: str) -> str | None:
    prefix = "causeurs.store."
    if not module.startswith(prefix):
        return None
    return f"store/{module[len(prefix) :].replace('.', '/')}.py"


def _import_bindings(
    tree: ast.Module, tables: Mapping[tuple[str, str], str], store_modules: set[str]
) -> _Bindings:
    table_bindings: dict[str, tuple[str, str]] = {}
    module_bindings: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = _store_module_path(alias.name)
                if target in store_modules:
                    module_bindings[alias.asname or alias.name] = target
            continue
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        if node.module == "causeurs.store":
            for alias in node.names:
                target = f"store/{alias.name.replace('.', '/')}.py"
                if target in store_modules:
                    module_bindings[alias.asname or alias.name] = target
            continue
        module_path = _store_module_path(node.module)
        if module_path is None:
            continue
        for alias in node.names:
            if (module_path, alias.name) in tables:
                table_bindings[alias.asname or alias.name] = (module_path, alias.name)
    return table_bindings, module_bindings


def _foreign_key_args(tree: ast.Module) -> set[ast.AST]:
    skipped: set[ast.AST] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        is_fk = isinstance(node.func, ast.Name) and node.func.id == "ForeignKeyField"
        if is_fk and node.args:
            skipped.add(node.args[0])
    return skipped


def _owned_use(
    path: str,
    node: ast.AST,
    parents: Mapping[ast.AST, ast.AST],
    tables: Mapping[tuple[str, str], str],
    bindings: _Bindings,
) -> tuple[str, str, str] | None:
    table_bindings, module_bindings = bindings
    own_owner = OWNERS[path]
    if isinstance(node, ast.Name):
        binding = table_bindings.get(node.id)
        if binding is not None and tables[binding] != own_owner:
            return (path, _where(node, parents), binding[1])
        return None
    if isinstance(node, ast.Attribute):
        module_path = module_bindings.get(_dotted(node.value) or "")
        if module_path is None:
            return None
        key = (module_path, node.attr)
        if key in tables and tables[key] != own_owner:
            return (path, _where(node, parents), node.attr)
    return None


def _owned_breaches(
    path: str,
    tree: ast.Module,
    parents: Mapping[ast.AST, ast.AST],
    tables: Mapping[tuple[str, str], str],
    bindings: _Bindings,
) -> set[tuple[str, str, str]]:
    skipped = _foreign_key_args(tree)
    found: set[tuple[str, str, str]] = set()
    for node in ast.walk(tree):
        if node in skipped:
            continue
        breach = _owned_use(path, node, parents, tables, bindings)
        if breach is not None:
            found.add(breach)
    return found


def _outside_breaches(
    path: str,
    tree: ast.Module,
    parents: Mapping[ast.AST, ast.AST],
    tables: Mapping[tuple[str, str], str],
    bindings: _Bindings,
) -> set[tuple[str, str, str]]:
    found = {(path, "<import>", table_name) for _, table_name in bindings[0].values()}
    module_bindings = bindings[1]
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        module_path = module_bindings.get(_dotted(node.value) or "")
        if module_path is not None and (module_path, node.attr) in tables:
            found.add((path, _where(node, parents), node.attr))
    return found


def _owner_breaches(sources: Mapping[str, str]) -> set[tuple[str, str, str]]:
    tables = _tables(sources)
    store_modules = {key for key in sources if key.startswith("store/")}
    breaches: set[tuple[str, str, str]] = set()
    for path, text in sources.items():
        if path in NO_OWNER:
            continue
        tree, parents = _parse(text)
        bindings = _import_bindings(tree, tables, store_modules)
        if path in OWNERS:
            breaches |= _owned_breaches(path, tree, parents, tables, bindings)
        else:
            breaches |= _outside_breaches(path, tree, parents, tables, bindings)
    return breaches


def test_every_store_module_has_an_owner_or_none() -> None:
    store = {path for path in _sources(SRC, SRC) if path.startswith("store/")}
    assert store == set(OWNERS) | NO_OWNER


def test_another_owners_table_is_a_breach() -> None:
    sources = {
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
    assert _owner_breaches(sources) == {
        ("store/salon.py", "names", "Agent"),
        ("store/salon.py", "first", "Agent"),
        ("services/x.py", "<import>", "Message"),
        ("services/y.py", "rows", "Message"),
    }


def test_an_owner_reads_its_own_tables_through_its_module() -> None:
    sources = {
        "store/salon.py": "class Message(BaseModel):\n    text = CharField()\n",
        "store/views.py": (
            "from causeurs.store import salon\n\ndef rows():\n    return salon.Message.select()\n"
        ),
    }
    assert _owner_breaches(sources) == set()


def test_a_plain_import_of_an_owner_is_seen() -> None:
    sources = {
        "store/salon.py": "class Message(BaseModel):\n    text = CharField()\n",
        "services/z.py": (
            "import causeurs.store.salon as s\n"
            "import causeurs.store.salon\n\n"
            "def one():\n"
            "    return s.Message.get()\n\n"
            "def two():\n"
            "    return causeurs.store.salon.Message.get()\n"
        ),
    }
    assert _owner_breaches(sources) == {
        ("services/z.py", "one", "Message"),
        ("services/z.py", "two", "Message"),
    }


def test_the_tables_keep_their_owners() -> None:
    assert _owner_breaches(_sources(SRC, SRC)) == KNOWN_OWNER_BREACHES


def test_a_real_clock_or_chance_is_a_breach() -> None:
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
    assert _clock_breaches({"engine/x.py": code, "wiring.py": code, "cli/y.py": code}) == {
        ("engine/x.py", "now", "datetime.now"),
        ("engine/x.py", "wait", "asyncio.sleep"),
        ("engine/x.py", "make", "random.Random"),
    }
    assert _clock_breaches({"rules/z.py": "import time\nfrom uuid import uuid4\n"}) == {
        ("rules/z.py", "<module>", "import time"),
        ("rules/z.py", "<module>", "from uuid import"),
    }


def test_aliases_and_from_imports_of_the_clock_are_seen() -> None:
    code = (
        "import datetime\n"
        "import datetime as dt\n"
        "import random as r\n"
        "from asyncio import sleep\n"
        "from os import urandom\n"
        "from datetime import datetime as moment\n\n"
        "def a():\n"
        "    return datetime.datetime.now()\n\n"
        "def b():\n"
        "    return dt.date.today()\n\n"
        "def c():\n"
        "    return r.random()\n\n"
        "def d():\n"
        "    return moment.now()\n\n"
        "class K:\n"
        "    def e(self):\n"
        "        return self.random.choice([1])\n"
    )
    assert _clock_breaches({"services/w.py": code}) == {
        ("services/w.py", "<module>", "from asyncio import sleep"),
        ("services/w.py", "<module>", "from os import urandom"),
        ("services/w.py", "a", "datetime.now"),
        ("services/w.py", "b", "date.today"),
        ("services/w.py", "c", "random.random"),
        ("services/w.py", "d", "datetime.now"),
    }


def test_time_and_chance_are_injected() -> None:
    assert _clock_breaches(_sources(SRC, SRC)) == KNOWN_CLOCK_BREACHES


def _clock_import_breaches(
    path: str, tree: ast.Module, parents: Mapping[ast.AST, ast.AST]
) -> set[tuple[str, str, str]]:
    found: set[tuple[str, str, str]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "time" for alias in node.names):
                found.add((path, _where(node, parents), "import time"))
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module in NO_FROM_IMPORT:
                found.add((path, _where(node, parents), f"from {node.module} import"))
                continue
            for alias in node.names:
                if (node.module, alias.name) in CLOCK_CALLS:
                    what = f"from {node.module} import {alias.name}"
                    found.add((path, _where(node, parents), what))
    return found


def _aliases(tree: ast.Module) -> dict[str, str]:
    """Local names for modules, and for datetime's classes, imported under another name."""
    found: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) or (
            isinstance(node, ast.ImportFrom) and node.module == "datetime"
        ):
            found |= {alias.asname: alias.name for alias in node.names if alias.asname}
    return found


def _call_target(node: ast.Call, aliases: Mapping[str, str]) -> tuple[str, str] | None:
    """The (module or class, function) a call names, when it is one the clock rule covers."""
    if not isinstance(node.func, ast.Attribute):
        return None
    value, attr = node.func.value, node.func.attr
    if isinstance(value, ast.Name):
        name = aliases.get(value.id, value.id)
        covered = (name, attr) in CLOCK_CALLS or name in CHANCE_MODULES
    elif isinstance(value, ast.Attribute):
        name = value.attr
        covered = (name, attr) in CLOCK_CALLS
    else:
        return None
    return (name, attr) if covered else None


def _clock_call_breaches(
    path: str, tree: ast.Module, parents: Mapping[ast.AST, ast.AST]
) -> set[tuple[str, str, str]]:
    aliases = _aliases(tree)
    found: set[tuple[str, str, str]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        target = _call_target(node, aliases)
        if target is not None:
            found.add((path, _where(node, parents), f"{target[0]}.{target[1]}"))
    return found


def _clock_breaches(sources: Mapping[str, str]) -> set[tuple[str, str, str]]:
    found: set[tuple[str, str, str]] = set()
    for path, text in sources.items():
        if path in CLOCK_FREE or path.startswith("cli/"):
            continue
        tree, parents = _parse(text)
        found |= _clock_import_breaches(path, tree, parents)
        found |= _clock_call_breaches(path, tree, parents)
    return found


def test_a_silenced_check_needs_its_reason() -> None:
    sources = {
        "a.py": "x = 1  # noqa: E501\n",
        "b.py": "x = 1  # noqa: E501  # a long URL\n",
        "c.py": "x = y()  # type: ignore[no-untyped-call]  # Peewee has no hints\n",
        "d.py": "x = y()  # type: ignore\n",
        "e.py": 's = "# noqa"\n',
    }
    assert _comment_breaches(sources) == {
        ("a.py", "# noqa: E501"),
        ("d.py", "# type: ignore"),
    }


def test_every_silenced_check_says_why() -> None:
    assert _comment_breaches(_sources(SRC, ROOT) | _sources(ROOT / "tests", ROOT)) == set()


def test_every_command_runs_as_python_m() -> None:
    commands = {path: text for path, text in _sources(SRC, SRC).items() if path.startswith("cli/")}
    tests = [
        path.read_text(encoding="utf-8") for path in sorted((ROOT / "tests").glob("test_*.py"))
    ]
    assert _command_breaches(commands, tests) == KNOWN_COMMAND_BREACHES


def test_a_command_needs_its_main_block_and_its_test() -> None:
    commands = {
        "cli/__init__.py": "",
        "cli/a.py": 'if __name__ == "__main__":\n    main()\n',
        "cli/b.py": (
            'if MODE == "fast":\n    pass\n\n'
            'def f():\n    if __name__ == "__main__":\n        pass\n'
        ),
        "cli/c.py": 'if "__main__" == __name__:\n    main()\n',
    }
    tests = ['run(["-m", "causeurs.cli.a"])', 'run(["-m", "causeurs.cli.b"])', "causeurs.cli.c"]
    assert _command_breaches(commands, tests) == {
        ("cli/b.py", "no __main__ block"),
        ("cli/c.py", "no python -m test"),
    }


def test_shown_words_outside_texts_are_seen() -> None:
    sources = {
        "texts/a.py": 'HELLO = "All is well"\n',
        "actions/a.py": 'SHAPE = "say it here"\n',
        "engine/b.py": (
            '"""A docstring of words."""\n\n'
            'T = TypeVar("Parsed")\n__all__ = ["Parts"]\n'
            'SQL = "SELECT 1 FROM agent"\nSTATE = "running_unattended"\n\n'
            "def f(name):\n"
            '    """More words here."""\n'
            '    logger.info("Salon paused: %s", name)\n'
            '    raise ValueError("not a value here")\n'
        ),
        "engine/c.py": 'def f(n):\n    return f"{n} spoke first"\n\nSTATE = "Paused"\n',
    }
    assert _word_breaches(sources) == {
        ("engine/c.py", " spoke first"),
        ("engine/c.py", "Paused"),
    }


def test_shown_words_live_in_texts() -> None:
    assert _word_breaches(_sources(SRC, SRC)) == WORDS_READ


def test_markup_calls_are_counted() -> None:
    sources = {
        "web/a.py": "from markupsafe import Markup\nx = Markup('<b>')\ny = Markup('<i>')\n",
        "web/b.py": "import markupsafe\nx = markupsafe.Markup('<b>')\n",
        "web/c.py": "from markupsafe import Markup as M\nx = M('<b>')\n",
        "web/d.py": "x = 1\n",
    }
    assert _markup_counts(sources) == {"web/a.py": 2, "web/b.py": 1, "web/c.py": 1}


def test_one_uvicorn_worker() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    script = (ROOT / "causeurs.sh").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    lib = (ROOT / "scripts" / "lib.sh").read_text(encoding="utf-8")
    assert '"--workers", "1"' in dockerfile
    assert script.count("uv run uvicorn") == 1
    assert "uvicorn causeurs.web.app:create_app --factory --reload" in script
    assert "--workers" not in script
    assert "command:" not in compose
    for text in (dockerfile, script, compose, lib):
        assert "WEB_CONCURRENCY" not in text


def test_raw_html_only_where_it_was_read() -> None:
    assert _markup_counts(_sources(SRC, SRC)) == MARKUP_READ
    template_dir = SRC / "web" / "templates"
    template_files = [path for path in sorted(template_dir.rglob("*")) if path.is_file()]
    for path in template_files:
        assert path.suffix == ".html"
        text = path.read_text(encoding="utf-8")
        assert re.search(r"\|\s*safe\b", text) is None
        assert re.search(r"autoescape\s+false", text) is None
    autoescape = templates.env.autoescape
    assert callable(autoescape)
    assert autoescape("page.html") is True


def _comment_breaches(sources: Mapping[str, str]) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for path, text in sources.items():
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if token.type != tokenize.COMMENT:
                continue
            match = DIRECTIVE.search(token.string)
            if match is None:
                continue
            if REASON.search(token.string[match.end() :]) is None:
                found.add((path, token.string.strip()))
    return found


def _is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
        return False
    test = node.test
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq) or len(test.comparators) != 1:
        return False
    left, right = test.left, test.comparators[0]
    return (
        isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == "__main__"
    ) or (
        isinstance(right, ast.Name)
        and right.id == "__name__"
        and isinstance(left, ast.Constant)
        and left.value == "__main__"
    )


def _command_breaches(commands: Mapping[str, str], tests: Iterable[str]) -> set[tuple[str, str]]:
    test_texts = list(tests)
    found: set[tuple[str, str]] = set()
    for path, text in commands.items():
        if path == "cli/__init__.py":
            continue
        tree = ast.parse(text)
        if not any(_is_main_guard(node) for node in tree.body):
            found.add((path, "no __main__ block"))
        marker = f'"-m", "causeurs.cli.{Path(path).stem}"'
        if not any(marker in test_text for test_text in test_texts):
            found.add((path, "no python -m test"))
    return found


def _is_markup_call(node: ast.AST, names: Collection[str]) -> bool:
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Name):
        return node.func.id in names
    if isinstance(node.func, ast.Attribute):
        return node.func.attr == "Markup"
    return False


def _markup_counts(sources: Mapping[str, str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path, text in sources.items():
        tree = ast.parse(text)
        names = {"Markup"} | {
            alias.asname
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
            if alias.name == "Markup" and alias.asname
        }
        count = sum(1 for node in ast.walk(tree) if _is_markup_call(node, names))
        if count:
            counts[path] = count
    return counts
