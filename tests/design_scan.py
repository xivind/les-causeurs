"""The design scan: colour, size, time and easing values outside the tokens (architecture principle 8)."""  # noqa: E501  # the plan's exact module docstring

import re
from collections.abc import Iterator
from pathlib import Path

from causeurs.cli.tokens import load_tokens, theme_colours

COLOUR_FUNCTIONS = (
    "rgb",
    "rgba",
    "hsl",
    "hsla",
    "hwb",
    "lab",
    "lch",
    "oklab",
    "oklch",
    "color",
    "color-mix",
)
EASING_FUNCTIONS = ("cubic-bezier", "steps")
EASING_WORDS = ("ease-in-out", "ease-in", "ease-out", "ease", "linear", "step-start", "step-end")
LENGTH_UNITS = ("px", "rem", "em", "pt", "ch")
TIME_UNITS = ("ms", "s")
SVG_COLOUR_ATTRIBUTES = ("fill", "stroke", "stop-color", "color", "flood-color", "lighting-color")

# The 148 named colours of CSS Color Module Level 4; transparent and currentColor are keywords.
NAMED_COLOURS = frozenset(
    {
        "aliceblue",
        "antiquewhite",
        "aqua",
        "aquamarine",
        "azure",
        "beige",
        "bisque",
        "black",
        "blanchedalmond",
        "blue",
        "blueviolet",
        "brown",
        "burlywood",
        "cadetblue",
        "chartreuse",
        "chocolate",
        "coral",
        "cornflowerblue",
        "cornsilk",
        "crimson",
        "cyan",
        "darkblue",
        "darkcyan",
        "darkgoldenrod",
        "darkgray",
        "darkgreen",
        "darkgrey",
        "darkkhaki",
        "darkmagenta",
        "darkolivegreen",
        "darkorange",
        "darkorchid",
        "darkred",
        "darksalmon",
        "darkseagreen",
        "darkslateblue",
        "darkslategray",
        "darkslategrey",
        "darkturquoise",
        "darkviolet",
        "deeppink",
        "deepskyblue",
        "dimgray",
        "dimgrey",
        "dodgerblue",
        "firebrick",
        "floralwhite",
        "forestgreen",
        "fuchsia",
        "gainsboro",
        "ghostwhite",
        "gold",
        "goldenrod",
        "gray",
        "green",
        "greenyellow",
        "grey",
        "honeydew",
        "hotpink",
        "indianred",
        "indigo",
        "ivory",
        "khaki",
        "lavender",
        "lavenderblush",
        "lawngreen",
        "lemonchiffon",
        "lightblue",
        "lightcoral",
        "lightcyan",
        "lightgoldenrodyellow",
        "lightgray",
        "lightgreen",
        "lightgrey",
        "lightpink",
        "lightsalmon",
        "lightseagreen",
        "lightskyblue",
        "lightslategray",
        "lightslategrey",
        "lightsteelblue",
        "lightyellow",
        "lime",
        "limegreen",
        "linen",
        "magenta",
        "maroon",
        "mediumaquamarine",
        "mediumblue",
        "mediumorchid",
        "mediumpurple",
        "mediumseagreen",
        "mediumslateblue",
        "mediumspringgreen",
        "mediumturquoise",
        "mediumvioletred",
        "midnightblue",
        "mintcream",
        "mistyrose",
        "moccasin",
        "navajowhite",
        "navy",
        "oldlace",
        "olive",
        "olivedrab",
        "orange",
        "orangered",
        "orchid",
        "palegoldenrod",
        "palegreen",
        "paleturquoise",
        "palevioletred",
        "papayawhip",
        "peachpuff",
        "peru",
        "pink",
        "plum",
        "powderblue",
        "purple",
        "rebeccapurple",
        "red",
        "rosybrown",
        "royalblue",
        "saddlebrown",
        "salmon",
        "sandybrown",
        "seagreen",
        "seashell",
        "sienna",
        "silver",
        "skyblue",
        "slateblue",
        "slategray",
        "slategrey",
        "snow",
        "springgreen",
        "steelblue",
        "tan",
        "teal",
        "thistle",
        "tomato",
        "turquoise",
        "violet",
        "wheat",
        "white",
        "whitesmoke",
        "yellow",
        "yellowgreen",
    }
)

_NUMBER = r"-?(?:\d+(?:\.\d+)?|\.\d+)"
_HEX = re.compile(r"#[0-9a-fA-F]{3,8}")
_COLOUR_FUNCTION = re.compile(r"(?<![-\w])(" + "|".join(COLOUR_FUNCTIONS) + r")\(")
_EASING_FUNCTION = re.compile(r"(?<![-\w])(" + "|".join(EASING_FUNCTIONS) + r")\(")
_LENGTH = re.compile(_NUMBER + r"(?:" + "|".join(LENGTH_UNITS) + r")(?![-\w])")
_TIME = re.compile(_NUMBER + r"(?:" + "|".join(TIME_UNITS) + r")(?![-\w])")
_NAMED = re.compile(
    r"(?<![-\w])(" + "|".join(sorted(NAMED_COLOURS, key=len, reverse=True)) + r")(?![-\w])",
    re.IGNORECASE,
)
_EASING_WORD = re.compile(
    r"(?<![-\w])(" + "|".join(sorted(EASING_WORDS, key=len, reverse=True)) + r")(?![-\w])",
    re.IGNORECASE,
)
_PROPERTY = re.compile(r"-{0,2}[a-zA-Z][-a-zA-Z0-9]*")


def _blank(chars: list[str], text: str, start: int, end: int) -> None:
    """Replace text[start:end] with spaces in chars, keeping its line breaks."""
    for i in range(start, end):
        if text[i] != "\n":
            chars[i] = " "


def _without_comments(css: str) -> str:
    """css with its comments blanked, keeping their line breaks and the text's length."""
    chars = list(css)
    i = 0
    while i < len(css):
        if css[i : i + 2] == "/*":
            end = css.find("*/", i + 2)
            end = len(css) if end < 0 else end + 2
            _blank(chars, css, i, end)
            i = end
            continue
        i += 1
    return "".join(chars)


def _string_end(text: str, start: int) -> int:
    """The offset just past the string that starts at the quote at start, or len(text)."""
    quote = text[start]
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == quote:
            return i + 1
        i += 1
    return len(text)


def _parenthesis_end(text: str, start: int) -> int:
    """The offset just past the parenthesis group that starts at start, or len(text)."""
    depth = 0
    i = start
    while i < len(text):
        ch = text[i]
        if ch in "\"'":
            i = _string_end(text, i)
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def _mask(value: str) -> str:
    """value with quoted strings and url(...) blanked, keeping positions and line breaks."""
    chars = list(value)
    i = 0
    while i < len(value):
        if value[i] in "\"'":
            end = _string_end(value, i)
            _blank(chars, value, i, end)
            i = end
            continue
        if value[i : i + 4].lower() == "url(":
            end = _parenthesis_end(value, i + 3)
            _blank(chars, value, i, end)
            i = end
            continue
        i += 1
    return "".join(chars)


def _where(text: str, offset: int, kind: str, value: str) -> tuple[int, int, str, str]:
    """One offence, as (line, column, kind, value), counted from 1."""
    line = text.count("\n", 0, offset) + 1
    column = offset - (text.rfind("\n", 0, offset) + 1)
    return (line, column, kind, value)


def _declaration(segment: str, offset: int) -> tuple[str, str, int] | None:
    """("property", "value", value's offset), or None when the text is no declaration."""
    colon = segment.find(":")
    if colon < 0:
        return None
    prop = segment[:colon].strip()
    if _PROPERTY.fullmatch(prop) is None:
        return None
    return prop.lower(), segment[colon + 1 :], offset + colon + 1


def _css_segments(css: str) -> Iterator[tuple[str, str, int]]:
    """("declaration" or "media", text, offset) for each declaration and media condition, in order.

    A selector or another at-rule's prelude is never a declaration; only @media's condition is
    checked for breakpoints.
    """
    start = 0
    depth = 0
    i = 0
    while i < len(css):
        ch = css[i]
        if ch in "\"'":
            i = _string_end(css, i)
            continue
        if ch == "(":
            i = _parenthesis_end(css, i)
            continue
        if ch == "{":
            prelude = css[start:i]
            if prelude.lstrip().lower().startswith("@media"):
                yield ("media", prelude, start)
            depth += 1
            start = i + 1
        elif ch == "}" and depth > 0:
            yield ("declaration", css[start:i], start)
            depth -= 1
            start = i + 1
        elif ch == ";" and depth > 0:
            yield ("declaration", css[start:i], start)
            start = i + 1
        i += 1


def _declaration_list(text: str, offset: int) -> Iterator[tuple[str, str, int]]:
    """Each declaration in a style attribute, which has no braces."""
    start = 0
    for i, ch in enumerate(text):
        if ch == ";":
            found = _declaration(text[start:i], offset + start)
            if found is not None:
                yield found
            start = i + 1
    found = _declaration(text[start:], offset + start)
    if found is not None:
        yield found


def _value_offences(
    masked: str, text: str, offset: int, prop: str
) -> list[tuple[int, int, str, str]]:
    """The offences in one declaration's value, masked of its strings and url(...)."""
    found = [
        _where(text, offset + match.start(), kind, match.group(0))
        for kind, pattern in (
            ("colour", _HEX),
            ("colour", _COLOUR_FUNCTION),
            ("size", _LENGTH),
            ("time", _TIME),
            ("easing", _EASING_FUNCTION),
            ("colour", _NAMED),
        )
        for match in pattern.finditer(masked)
    ]
    if prop.startswith(("transition", "animation")):
        found += [
            _where(text, offset + match.start(), "easing", match.group(0))
            for match in _EASING_WORD.finditer(masked)
        ]
    return found


def _css_offences(
    text: str, css: str, offset: int, breakpoints: frozenset[str]
) -> list[tuple[int, int, str, str]]:
    """The offences in one CSS region: a file, or a template's style block."""
    found = []
    for kind, segment, start in _css_segments(css):
        if kind == "media":
            found += [
                _where(text, offset + start + match.start(), "breakpoint", match.group(0))
                for match in _LENGTH.finditer(segment)
                if match.group(0) not in breakpoints
            ]
            continue
        declaration = _declaration(segment, offset + start)
        if declaration is None:
            continue
        prop, value, value_offset = declaration
        found += _value_offences(_mask(value), text, value_offset, prop)
    return found


def _js_strings(js: str) -> Iterator[tuple[int, str]]:
    """(the offset of the contents, the contents) for each string literal in js."""
    i = 0
    while i < len(js):
        if js[i] in "\"'`":
            end = _string_end(js, i)
            closed = end > i + 1 and js[end - 1] == js[i]
            yield (i + 1, js[i + 1 : end - 1 if closed else end])
            i = end
            continue
        if js[i : i + 2] == "//":
            end = js.find("\n", i + 2)
            i = len(js) if end < 0 else end + 1
            continue
        if js[i : i + 2] == "/*":
            end = js.find("*/", i + 2)
            i = len(js) if end < 0 else end + 2
            continue
        i += 1


def _js_offences(js: str) -> list[tuple[int, int, str, str]]:
    """The colour, size, time and easing functions inside JavaScript strings."""
    found = []
    for offset, contents in _js_strings(js):
        for kind, pattern in (
            ("colour", _HEX),
            ("colour", _COLOUR_FUNCTION),
            ("size", _LENGTH),
            ("time", _TIME),
            ("easing", _EASING_FUNCTION),
        ):
            found += [
                _where(js, offset + match.start(), kind, match.group(0))
                for match in pattern.finditer(contents)
            ]
    return found


_SVG_ATTRIBUTE = re.compile(
    r"(?<![-\w])(" + "|".join(SVG_COLOUR_ATTRIBUTES) + r")\s*=\s*([\"'])(.*?)\2",
    re.IGNORECASE | re.DOTALL,
)
_STYLE_ATTRIBUTE = re.compile(r"""style\s*=\s*(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)
_STYLE_BLOCK = re.compile(r"<style[^>]*>(.*?)</style>", re.IGNORECASE | re.DOTALL)


def _svg_colour_offences(
    value: str, text: str, offset: int, colours: frozenset[str]
) -> list[tuple[int, int, str, str]]:
    """The colours in one SVG attribute or declaration that are not token values."""
    masked = _mask(value)
    found = [
        _where(text, offset + match.start(), "colour", match.group(0))
        for match in _HEX.finditer(masked)
        if match.group(0).lower() not in colours
    ]
    found += [
        _where(text, offset + match.start(), "colour", match.group(0))
        for match in _COLOUR_FUNCTION.finditer(masked)
    ]
    found += [
        _where(text, offset + match.start(), "colour", match.group(0))
        for match in _NAMED.finditer(masked)
    ]
    return found


def _svg_offences(svg: str, colours: frozenset[str]) -> list[tuple[int, int, str, str]]:
    """The colours in an SVG's colour attributes and style declarations."""
    found = []
    for attribute in _SVG_ATTRIBUTE.finditer(svg):
        found += _svg_colour_offences(attribute.group(3), svg, attribute.start(3), colours)
    for attribute in _STYLE_ATTRIBUTE.finditer(svg):
        for _prop, value, value_offset in _declaration_list(attribute.group(2), attribute.start(2)):
            found += _svg_colour_offences(value, svg, value_offset, colours)
    return found


def _html_offences(
    text: str, breakpoints: frozenset[str], colours: frozenset[str]
) -> list[tuple[int, int, str, str]]:
    """The offences in a template's style blocks, style attributes and SVG colour attributes."""
    css = _without_comments(text)
    found = []
    styles = list(_STYLE_ATTRIBUTE.finditer(css))
    for block in _STYLE_BLOCK.finditer(css):
        found += _css_offences(css, block.group(1), block.start(1), breakpoints)
    for attribute in styles:
        for prop, value, value_offset in _declaration_list(attribute.group(2), attribute.start(2)):
            found += _value_offences(_mask(value), css, value_offset, prop)
    spans = [(attribute.start(), attribute.end()) for attribute in styles]
    for attribute in _SVG_ATTRIBUTE.finditer(css):
        if any(start <= attribute.start() < end for start, end in spans):
            continue
        found += _svg_colour_offences(attribute.group(3), css, attribute.start(3), colours)
    return found


def _files(root: Path) -> list[Path]:
    """Every file the scan reads, in path order: no tokens.css, nothing under vendor."""
    static = root / "static"
    found = [
        *static.rglob("*.css"),
        *static.rglob("*.js"),
        *static.rglob("*.svg"),
        *(root / "web" / "templates").rglob("*.html"),
    ]
    tokens_css = static / "css" / "tokens.css"
    kept = (
        path
        for path in found
        if "vendor" not in path.relative_to(root).parts and path != tokens_css
    )
    return sorted(kept, key=lambda path: path.relative_to(root).as_posix())


def scan(root: Path) -> list[str]:
    """Every offence under root, as "path:line: kind value", sorted by path, line and position."""
    tokens = load_tokens(root / "static" / "css" / "tokens.json")
    breakpoints = frozenset(token["value"] for token in tokens["breakpoint"]["tokens"])
    colours = frozenset(
        value.lower()
        for theme in ("light", "dark")
        for value in theme_colours(tokens, theme).values()
    )
    messages = []
    for path in _files(root):
        text = path.read_text(encoding="utf-8")
        name = path.relative_to(root).as_posix()
        if path.suffix == ".css":
            stripped = _without_comments(text)
            found = _css_offences(stripped, stripped, 0, breakpoints)
        elif path.suffix == ".html":
            found = _html_offences(text, breakpoints, colours)
        elif path.suffix == ".js":
            found = _js_offences(text)
        else:
            found = _svg_offences(text, colours)
        messages += [f"{name}:{line}: {kind} {value}" for line, _, kind, value in sorted(found)]
    return messages
