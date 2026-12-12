"""Tests that the code keeps the layers of architecture decision 15."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "causeurs"

LAYERS: dict[str, str] = {
    "web": "presentation", "cli": "presentation",
    "services": "application", "engine": "application", "actions": "application",
    "facts": "domain", "rules": "domain", "modes": "domain", "texts": "domain",
    "prompts": "domain", "names": "domain",
    "store": "infrastructure", "llm": "infrastructure", "hub": "infrastructure",
    "clock": "infrastructure", "settings": "infrastructure",
}  # fmt: skip
EXEMPT = {"wiring"}
LEGACY = {"actions", "app", "db", "demo", "director", "engine", "model_client", "models",
          "prompt", "reply", "room", "simulate"}  # fmt: skip
ALLOWED_LAYERS = {
    "presentation": {"presentation", "application", "domain"},
    "application": {"application", "domain", "infrastructure"},
    "domain": {"domain"},
    "infrastructure": {"infrastructure", "domain"},
}
ALLOWED_EXTRA = {"presentation": {"hub", "wiring"}}


def _files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def _module_name(path: Path) -> str | None:
    relative = path.relative_to(SRC)
    if relative == Path("__init__.py"):
        return None
    return relative.parts[0] if len(relative.parts) > 1 else relative.stem


def _is_legacy(path: Path) -> bool:
    relative = path.relative_to(SRC)
    return len(relative.parts) == 1 and relative.stem in LEGACY


def _targets(node: ast.Import | ast.ImportFrom) -> list[str]:
    if isinstance(node, ast.Import):
        names = [alias.name for alias in node.names]
    else:
        names = [node.module] if node.module is not None else []
        if node.module == "causeurs":
            names.extend(f"causeurs.{alias.name}" for alias in node.names if alias.name != "*")
    targets = []
    for name in names:
        parts = name.split(".")
        if len(parts) >= 2 and parts[0] == "causeurs":
            targets.append(parts[1])
    return targets


def test_imports_follow_the_layers() -> None:
    for path in _files():
        if path == SRC / "__init__.py" or _is_legacy(path):
            continue
        name = _module_name(path)
        assert name is not None
        if name in EXEMPT:
            continue
        own_layer = LAYERS[name]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            for imported in _targets(node):
                if imported in LEGACY:
                    pytest.fail(
                        f"{path}:{node.lineno}: {name} imports the legacy module {imported}"
                    )
                layer = LAYERS.get(imported)
                allowed = ALLOWED_LAYERS[own_layer]
                ok = layer in allowed or imported in ALLOWED_EXTRA.get(own_layer, set())
                if not ok:
                    pytest.fail(f"{path}:{node.lineno}: {name} ({own_layer}) imports {imported}")


def test_every_module_has_a_layer() -> None:
    for path in _files():
        if path == SRC / "__init__.py":
            continue
        name = _module_name(path)
        assert name is not None
        assert name in LAYERS or name in EXEMPT or _is_legacy(path), f"{path}: no layer"


def test_no_relative_imports() -> None:
    for path in _files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                pytest.fail(f"{path}:{node.lineno}: relative import")


def test_only_the_store_imports_peewee() -> None:
    for path in _files():
        if path == SRC / "__init__.py" or _is_legacy(path):
            continue
        name = _module_name(path)
        assert name is not None
        if name == "store":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            for module in modules:
                if module.split(".")[0] in {"peewee", "playhouse"}:
                    pytest.fail(f"{path}:{node.lineno}: {name} imports {module}")
