"""python -m causeurs.cli.tokens: write tokens.css from tokens.json, or check its colours.

css [out]      write the CSS (default: static/css/tokens.css)
check [json]   check every text and control colour pair in both themes against WCAG 2.1;
               print one line per failing pair and exit 1 if any fail
scan [root]    report colour, size, time and easing values outside the tokens; exit 1 if any
"""

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

CSS_DIR = Path(__file__).resolve().parents[1] / "static" / "css"
TOKENS_JSON = CSS_DIR / "tokens.json"
TOKENS_CSS = CSS_DIR / "tokens.css"
THEMES = ("light", "dark")
TEXT_MINIMUM = 4.5
CONTROL_MINIMUM = 3.0
HEX_SHORT = 3
LINEAR_LIMIT = 0.04045  # below it, sRGB is linear (WCAG 2.1 relative luminance)
COMMANDS = ("css", "check", "scan")

SURFACES = ("ground", "surface", "surface-raised")
URGENCIES = ("ok", "warning", "error")

TEXT_PAIRS: list[tuple[str, str]] = [
    *[(ink, bg) for ink in ("ink", "ink-muted") for bg in SURFACES],
    ("ink", "accent-tint"),
    ("on-accent", "accent-fill"),
    ("accent", "surface"),
    ("accent", "ground"),
    ("accent", "accent-tint"),
    *[(f"{u}-text", f"{u}-tint") for u in URGENCIES],
    *[(f"{u}-text", bg) for u in ("warning", "error") for bg in ("surface", "ground")],
    ("danger", "surface"),
    ("toast-ink", "toast"),
    ("toast-muted", "toast"),
]
CONTROL_PAIRS: list[tuple[str, str]] = [
    *[("control-border", bg) for bg in SURFACES],
    *[("focus-ring", bg) for bg in SURFACES],
    *[(f"toast-{u}", "toast") for u in URGENCIES],
    ("accent-fill", "surface"),
]


def load_tokens(path: Path) -> dict[str, Any]:
    tokens: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return tokens


def _luminance(colour: str) -> float:
    hex_value = colour.lstrip("#")
    if len(hex_value) == HEX_SHORT:
        hex_value = "".join(c * 2 for c in hex_value)
    channels = [int(hex_value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= LINEAR_LIMIT else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(a: str, b: str) -> float:
    """WCAG 2.1 contrast ratio of two hex colours, from 1 to 21."""
    light, dark = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _alias(value: str) -> str | None:
    """The token an alias ("{other-token}") points at, or None for a plain value."""
    return value[1:-1] if value.startswith("{") and value.endswith("}") else None


def theme_colours(tokens: dict[str, Any], theme: str) -> dict[str, str]:
    """Each colour token's value in one theme, with aliases resolved; broken aliases left out."""
    raw = {t["name"]: t["value"][theme] for t in tokens["color"]["tokens"]}
    resolved = {}
    for name, own in raw.items():
        value, seen = own, {name}
        target = _alias(value)
        while target is not None and target in raw and target not in seen:
            seen.add(target)
            value = raw[target]
            target = _alias(value)
        if target is None:
            resolved[name] = value
    return resolved


def check(tokens: dict[str, Any]) -> list[str]:
    """One message per missing colour ("missing <name>") or failing pair, in both themes.

    A failing pair reads "<theme> <fg>/<bg>: <ratio> < <minimum>". Every hue and every state
    is checked as text on the surfaces it is drawn on.
    """
    names = [t["name"] for t in tokens["color"]["tokens"]]
    hues = [n for n in names if n.startswith("hue-") and not n.endswith("-tint")]
    states = [n for n in names if n.startswith("state-")]
    text_pairs = [
        *TEXT_PAIRS,
        *[(hue, bg) for hue in hues for bg in (*SURFACES, f"{hue}-tint")],
        *[("on-hue", hue) for hue in hues],
        *[(state, "surface") for state in states],
    ]
    pairs = [(fg, bg, TEXT_MINIMUM) for fg, bg in text_pairs]
    pairs += [(fg, bg, CONTROL_MINIMUM) for fg, bg in CONTROL_PAIRS]
    messages = [
        f"missing {name}"
        for name in dict.fromkeys(n for fg, bg, _ in pairs for n in (fg, bg))
        if name not in names
    ]
    for theme in THEMES:
        colours = theme_colours(tokens, theme)
        for fg, bg, minimum in pairs:
            if fg in colours and bg in colours:
                ratio = contrast_ratio(colours[fg], colours[bg])
                if ratio < minimum:
                    messages.append(f"{theme} {fg}/{bg}: {ratio:.2f} < {minimum}")
    return messages


def _css_value(value: str) -> str:
    target = _alias(value)
    return f"var(--{target})" if target is not None else value


def _themed(tokens: dict[str, Any], theme: str) -> list[str]:
    rows = [*tokens["color"]["tokens"], *tokens["shadow"]["tokens"]]
    return [f"  --{t['name']}: {_css_value(t['value'][theme])};" for t in rows]


def render_css(tokens: dict[str, Any]) -> str:
    """The CSS custom properties and type classes for tokens.json, light first.

    Dark applies when chosen with data-theme="dark", or when the system prefers dark and
    light was not chosen.
    """
    dark = _themed(tokens, "dark")
    lines = [
        f"/* {tokens['name']}: written from tokens.json by python -m causeurs.cli.tokens css */",
        ':root, [data-theme="light"] {',
        *_themed(tokens, "light"),
        "}",
        '[data-theme="dark"] {',
        *dark,
        "}",
        "@media (prefers-color-scheme: dark) {",
        ':root:not([data-theme="light"]) {',
        *dark,
        "}",
        "}",
        ":root {",
    ]
    for family in ("spacing", "radius", "size", "duration", "easing", "breakpoint"):
        lines += [f"  --{t['name']}: {t['value']};" for t in tokens[family]["tokens"]]
    lines += [f"  --font-{key}: {stack};" for key, stack in tokens["type"]["families"].items()]
    lines.append("}")
    for group in tokens["type"]["groups"]:
        for style in group["styles"]:
            decl = [
                f"font-family: var(--font-{group['family']})",
                f"font-size: {style['fontSize']}",
                f"line-height: {style['lineHeight']}",
                f"font-weight: {style['fontWeight']}",
            ]
            if "letterSpacing" in style:
                decl.append(f"letter-spacing: {style['letterSpacing']}")
            if "fontStyle" in style:
                decl.append(f"font-style: {style['fontStyle']}")
            lines.append(f".{style['name']} {{ {'; '.join(decl)}; }}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int:
    """Run css or check; return 0, 1 when the check fails, or 2 on a wrong command."""
    args = list(sys.argv[1:] if argv is None else argv)
    if out is None:
        out = sys.stdout
    command, paths = (args[0], args[1:]) if args else ("", [])
    if command not in COMMANDS or len(paths) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    if command == "css":
        target = Path(paths[0]) if paths else TOKENS_CSS
        target.write_text(render_css(load_tokens(TOKENS_JSON)), encoding="utf-8")
        return 0
    if command == "scan":
        # design imports tokens at its top, so this one cannot be: the cycle would be real.
        from causeurs.cli.design import scan  # noqa: PLC0415  # see above

        root = Path(paths[0]) if paths else Path(__file__).resolve().parents[1]
        messages = scan(root)
        for message in messages:
            print(message, file=out)
        return 1 if messages else 0
    messages = check(load_tokens(Path(paths[0]) if paths else TOKENS_JSON))
    for message in messages:
        print(message, file=out)
    return 1 if messages else 0


if __name__ == "__main__":
    sys.exit(main())
