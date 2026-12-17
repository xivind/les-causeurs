"""The vendored fonts: every file is listed in SHA256SUMS and unchanged, and app.css loads each."""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "src" / "causeurs" / "static" / "vendor" / "fonts"
APP_CSS = ROOT / "src" / "causeurs" / "static" / "css" / "app.css"


def sums() -> dict[str, str]:
    lines = (FONTS / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    return {name: digest for digest, name in (line.split("  ", 1) for line in lines)}


def test_every_font_is_listed_and_every_listed_font_exists() -> None:
    assert sorted(p.name for p in FONTS.glob("*.woff2")) == sorted(sums())


def test_no_font_was_edited() -> None:
    for name, digest in sums().items():
        assert hashlib.sha256((FONTS / name).read_bytes()).hexdigest() == digest, name


def test_each_family_has_its_licence() -> None:
    for family in ("Inter", "Fraunces", "JetBrainsMono"):
        assert (
            "SIL OPEN FONT LICENSE"
            in (FONTS / f"{family}-LICENSE.txt").read_text(encoding="utf-8").upper()
        ), family


def test_app_css_loads_every_font() -> None:
    css = APP_CSS.read_text(encoding="utf-8")
    for name in sums():
        assert f"/static/vendor/fonts/{name}" in css, name
