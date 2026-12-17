"""The design scan: values outside the tokens are reported, and the repository holds none."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import causeurs
from causeurs.cli.design import scan
from causeurs.cli.tokens import TOKENS_JSON

SPIKE_CSS = """
#add, a:hover { color: var(--ink); background: #fff; }
/* #abc 10px */
.x{margin:0 12px;padding:var(--space-2) 0;transition: opacity var(--duration-quick) ease-in-out, transform 200ms linear}
@media (min-width: 768px) { .y { width: 37%; flex: 1 1 0; font-weight: 600; transform: rotate(-8deg) translateY(var(--space-2)); } }
@media (max-width: 700px) { .z { border: 1px solid white } }
.u { background: url("/img/#123.png"); content: "red 3s"; font-family: var(--font-sans); grid-template-areas: "a b"; }
.v { box-shadow: 0 0 0 calc(var(--ring) * 2) rgba(0,0,0,.4); animation: drift var(--duration-ambient) var(--ease-steady) infinite; background-image: linear-gradient(var(--ground), transparent) }
@keyframes drift { 0% { transform: translate(0, 0); } 100% { transform: translate(-50%, -50%); } }
.w { margin: -.5rem; line-height: 1.5; letter-spacing: -0.01em; color: currentColor; border-color: transparent }
.t { color: var(--hue-teal) }
"""  # noqa: E501  # the reviewer's spike, exact text


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A package folder holding a copy of the real tokens."""
    (tmp_path / "static" / "css").mkdir(parents=True)
    shutil.copy(TOKENS_JSON, tmp_path / "static" / "css" / "tokens.json")
    return tmp_path


def write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run_scan(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "causeurs.cli.tokens", "scan", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_css_values_outside_the_tokens_are_reported(root: Path) -> None:
    write(root, "static/css/app.css", SPIKE_CSS)

    assert scan(root) == [
        "static/css/app.css:2: colour #fff",
        "static/css/app.css:4: size 12px",
        "static/css/app.css:4: easing ease-in-out",
        "static/css/app.css:4: time 200ms",
        "static/css/app.css:4: easing linear",
        "static/css/app.css:6: breakpoint 700px",
        "static/css/app.css:6: size 1px",
        "static/css/app.css:6: colour white",
        "static/css/app.css:8: colour rgba(",
        "static/css/app.css:10: size -.5rem",
        "static/css/app.css:10: size -0.01em",
    ]


def test_tokens_css_and_vendored_files_are_skipped(root: Path) -> None:
    write(root, "static/css/tokens.css", ".a { color: #fff; margin: 4px }")
    write(root, "static/vendor/x.css", ".a { color: #fff; margin: 4px }")
    write(root, "static/vendor/x.js", 'const a = "#fff 4px";')

    assert scan(root) == []


def test_template_styles_are_scanned(root: Path) -> None:
    write(
        root,
        "web/templates/page.html",
        '<div class="a" style="color: #abc; width: 37%">\n'
        "<style>\n"
        ".b { margin: 4px; transition: color var(--duration-quick) var(--ease-standard) }\n"
        "</style>\n",
    )

    assert scan(root) == [
        "web/templates/page.html:1: colour #abc",
        "web/templates/page.html:3: size 4px",
    ]


def test_javascript_strings_are_scanned(root: Path) -> None:
    write(
        root,
        "static/js/app.js",
        'el.style.width = "12px";\n'
        "const c = '#ff0000';\n"
        "setTimeout(close, 6000);\n"
        "el.style.transition = `opacity 150ms`;\n",
    )

    assert scan(root) == [
        "static/js/app.js:1: size 12px",
        "static/js/app.js:2: colour #ff0000",
        "static/js/app.js:4: time 150ms",
    ]


def test_javascript_comments_are_skipped(root: Path) -> None:
    write(
        root,
        "static/js/app.js",
        "// the user's choice\n"
        "el.style.width = '12px';\n"
        "/* it's \"3px\" */ const u = 'http://x/4px';\n",
    )

    assert scan(root) == [
        "static/js/app.js:2: size 12px",
        "static/js/app.js:3: size 4px",
    ]


def test_template_svg_colours_are_scanned(root: Path) -> None:
    write(
        root,
        "web/templates/disc.html",
        '<svg><circle fill="#123456" r="4"/>\n'
        '<circle fill="currentColor" stroke="#9a3a56" r="4"/></svg>\n',
    )

    assert scan(root) == ["web/templates/disc.html:1: colour #123456"]


def test_svg_colours_must_be_token_values(root: Path) -> None:
    write(
        root,
        "static/favicon.svg",
        '<svg xmlns="http://www.w3.org/2000/svg">\n'
        '<circle fill="#9A3A56" r="4"/>\n'
        '<circle fill="#123456" stroke="white" r="4"/>\n'
        '<circle fill="none" style="stroke: #fc9eb4" r="4"/>\n'
        "</svg>\n",
    )

    assert scan(root) == [
        "static/favicon.svg:3: colour #123456",
        "static/favicon.svg:3: colour white",
    ]


def test_the_repository_is_clean() -> None:
    assert scan(Path(causeurs.__file__).parent) == []


def test_the_scan_command_runs(root: Path) -> None:
    clean = run_scan()
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert clean.stdout == ""

    write(root, "static/css/app.css", ".a { margin: 4px }")
    dirty = run_scan(str(root))
    assert dirty.returncode == 1
    assert dirty.stdout == "static/css/app.css:1: size 4px\n"
