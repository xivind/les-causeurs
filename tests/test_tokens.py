"""The design tokens: tokens.css is written from tokens.json, and the colours pass WCAG 2.1."""

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from causeurs.cli.tokens import (
    TOKENS_CSS,
    TOKENS_JSON,
    check,
    contrast_ratio,
    load_tokens,
    render_css,
    theme_colours,
)


def real_tokens() -> dict[str, Any]:
    return load_tokens(TOKENS_JSON)


def with_colour(tokens: dict[str, Any], name: str, theme: str, value: str) -> dict[str, Any]:
    """A copy of tokens with one colour's value in one theme replaced."""
    changed = copy.deepcopy(tokens)
    for token in changed["color"]["tokens"]:
        if token["name"] == name:
            token["value"][theme] = value
    return changed


def without_colour(tokens: dict[str, Any], name: str) -> dict[str, Any]:
    changed = copy.deepcopy(tokens)
    changed["color"]["tokens"] = [t for t in changed["color"]["tokens"] if t["name"] != name]
    return changed


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "causeurs.cli.tokens", *args],
        capture_output=True,
        text=True,
        check=False,
    )


# The CSS


def test_tokens_css_is_written_from_tokens_json() -> None:
    assert TOKENS_CSS.read_text(encoding="utf-8") == render_css(real_tokens())


def test_every_colour_has_a_light_and_a_dark_value() -> None:
    css = render_css(real_tokens())
    light, dark = css.split('[data-theme="dark"]', 1)
    for token in real_tokens()["color"]["tokens"]:
        assert f"--{token['name']}: " in light
        assert f"--{token['name']}: " in dark


def test_the_dark_theme_follows_the_system_unless_light_is_chosen() -> None:
    css = render_css(real_tokens())
    assert "@media (prefers-color-scheme: dark)" in css
    assert ':root:not([data-theme="light"])' in css


def test_an_alias_becomes_a_css_variable() -> None:
    css = render_css(real_tokens())
    assert "--focus-ring: var(--accent);" in css


def test_sizes_motion_and_type_are_in_the_css() -> None:
    css = render_css(real_tokens())
    for line in (
        "--space-4: 16px;",
        "--radius-pill: 999px;",
        "--touch-target: 44px;",
        "--duration-base: 220ms;",
        "--ease-steady: linear;",
        "--font-serif: ",
    ):
        assert line in css
    assert ".hero { font-family: var(--font-serif); font-size: 64px;" in css


def test_the_breakpoints_are_tokens() -> None:
    css = TOKENS_CSS.read_text(encoding="utf-8")
    assert "  --breakpoint-md: 768px;" in css
    assert "  --breakpoint-lg: 992px;" in css


def test_the_css_command_writes_the_file_it_is_given(tmp_path: Path) -> None:
    out = tmp_path / "tokens.css"
    result = run("css", str(out))
    assert result.returncode == 0, result.stderr
    assert out.read_text(encoding="utf-8") == render_css(real_tokens())


def test_scan_is_no_longer_a_command() -> None:
    assert run("scan").returncode == 2


# The contrast


def test_contrast_ratio_follows_wcag() -> None:
    assert round(contrast_ratio("#000000", "#ffffff"), 2) == 21.0
    assert round(contrast_ratio("#ffffff", "#ffffff"), 2) == 1.0
    assert round(contrast_ratio("#767676", "#ffffff"), 2) == 4.54
    assert contrast_ratio("#fff", "#000") == contrast_ratio("#000000", "#ffffff")


def test_aliases_resolve_in_each_theme() -> None:
    tokens = real_tokens()
    light = theme_colours(tokens, "light")
    dark = theme_colours(tokens, "dark")
    assert light["focus-ring"] == light["accent"]
    assert dark["focus-ring"] == dark["accent"]
    assert light["accent"] != dark["accent"]


def test_the_real_tokens_pass() -> None:
    assert check(real_tokens()) == []


def test_a_failing_pair_is_named_with_its_theme() -> None:
    tokens = with_colour(real_tokens(), "ink-muted", "dark", "#303030")
    messages = check(tokens)
    assert any(m.startswith("dark ink-muted/surface: ") and m.endswith(" < 4.5") for m in messages)
    assert not any(m.startswith("light ") for m in messages)


def test_a_control_needs_three_to_one() -> None:
    tokens = with_colour(real_tokens(), "control-border", "light", "#c8ccd2")
    assert any(
        m.startswith("light control-border/surface: ") and m.endswith(" < 3.0")
        for m in check(tokens)
    )


def test_a_missing_colour_is_reported() -> None:
    assert "missing toast-ink" in check(without_colour(real_tokens(), "toast-ink"))


def test_every_hue_is_checked_as_text() -> None:
    tokens = with_colour(real_tokens(), "hue-ochre", "light", "#e0c060")
    assert any(m.startswith("light hue-ochre/surface: ") for m in check(tokens))


def test_the_check_command_passes_the_real_tokens() -> None:
    result = run("check")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == ""


def test_the_check_command_fails_on_a_bad_file(tmp_path: Path) -> None:
    bad = tmp_path / "tokens.json"
    tokens = with_colour(real_tokens(), "ink", "light", "#bbbbbb")
    bad.write_text(json.dumps(tokens), encoding="utf-8")
    result = run("check", str(bad))
    assert result.returncode == 1
    assert "light ink/surface: " in result.stdout
