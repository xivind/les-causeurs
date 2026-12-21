"""Rules of the architecture and CLAUDE.md that a scan of the code can check.

A breach the owner has not settled is listed by name, so a new one fails and a fixed one must
be struck off.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from pathlib import Path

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
        "store/schema.py",
        "store/migrations.py",
        "store/backup.py",
    }
)
KNOWN_OWNER_BREACHES = frozenset(
    {("store/salon.py", "cast", "Agent"), ("store/views.py", "_message_views", "Agent")}
)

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
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        binding = table_bindings.get(node.id)
        if binding is not None and tables[binding] != own_owner:
            return (path, _where(node, parents), binding[1])
        return None
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        module_path = module_bindings.get(node.value.id)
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
        if not isinstance(node, ast.Attribute) or not isinstance(node.value, ast.Name):
            continue
        module_path = module_bindings.get(node.value.id)
        if module_path is not None and (module_path, node.attr) in tables:
            found.add((path, _where(node, parents), node.attr))
    return found


def _owner_breaches(sources: Mapping[str, str]) -> set[tuple[str, str, str]]:
    tables = _tables(sources)
    store_modules = {
        key
        for key in sources
        if key.startswith("store/") and key.endswith(".py") and key != "store/__init__.py"
    }
    breaches: set[tuple[str, str, str]] = set()
    for path, text in sources.items():
        if path in NO_OWNER:
            continue
        tree, parents = _parse(text)
        bindings = _import_bindings(tree, tables, store_modules)
        if path in OWNERS:
            breaches |= _owned_breaches(path, tree, parents, tables, bindings)
        elif not path.startswith("store/"):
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


def test_the_tables_keep_their_owners() -> None:
    assert _owner_breaches(_sources(SRC, SRC)) == KNOWN_OWNER_BREACHES
