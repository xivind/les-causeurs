"""The vendored Lucide icons: every file is listed in SHA256SUMS and unchanged."""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LUCIDE = ROOT / "src" / "causeurs" / "static" / "vendor" / "lucide"
STYLE_GUIDE = ROOT / "docs" / "style-guide.md"


def sums() -> dict[str, str]:
    lines = (LUCIDE / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    return {name: digest for digest, name in (line.split("  ", 1) for line in lines)}


def test_every_icon_is_listed_and_every_listed_icon_exists() -> None:
    assert sorted(p.name for p in LUCIDE.glob("*.svg")) == sorted(sums())


def test_no_icon_was_edited() -> None:
    for name, digest in sums().items():
        assert hashlib.sha256((LUCIDE / name).read_bytes()).hexdigest() == digest, name


def test_the_icons_are_lucide_line_icons_with_their_licence() -> None:
    assert (LUCIDE / "LICENSE").read_text(encoding="utf-8").startswith("ISC License")
    for path in LUCIDE.glob("*.svg"):
        svg = path.read_text(encoding="utf-8")
        assert svg.startswith("<!-- @license lucide-static v0.460.0 - ISC -->"), path.name
        assert 'stroke="currentColor"' in svg, path.name


def icons_in_the_style_guide() -> set[str]:
    """Every icon in a table column headed "Lucide icon" in the style guide."""
    names: set[str] = set()
    column = None
    for line in STYLE_GUIDE.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            column = None
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if column is None:
            column = cells.index("Lucide icon") if "Lucide icon" in cells else -1
        elif column >= 0:
            names.update(re.findall(r"`([a-z0-9-]+)`", cells[column]))
    return names


def test_every_icon_in_the_style_guide_is_vendored() -> None:
    names = icons_in_the_style_guide()
    assert len(names) > 30
    assert sorted(n for n in names if not (LUCIDE / f"{n}.svg").exists()) == []
