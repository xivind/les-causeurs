"""Rendering: the templates, the icons, dates, and the toast a response carries."""

import json
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any, Literal

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from causeurs.texts.prompt import CHAIR_NAME
from causeurs.texts.stream import CHAIR_OBJECT

PACKAGE = Path(__file__).resolve().parents[1]
STATIC = PACKAGE / "static"
LUCIDE = STATIC / "vendor" / "lucide"
TEMPLATES = Path(__file__).resolve().parent / "templates"

ToastKind = Literal["ok", "warning", "error"]
THOUSAND, MILLION = 1_000, 1_000_000
ROUNDS_UP, TWO_DIGITS = 0.9995, 9.95

templates = Jinja2Templates(directory=TEMPLATES)


@cache
def _icon_body(name: str) -> str:
    """The inside of a Lucide icon's SVG: its shapes, without the licence comment or the tag."""
    svg = (LUCIDE / f"{name}.svg").read_text(encoding="utf-8")
    return svg[svg.index(">", svg.index("<svg")) + 1 : svg.rindex("</svg>")].strip()


def icon(name: str, size: str = "ico") -> Markup:
    """A Lucide icon, inline, sized by its class and coloured by the text around it."""
    return Markup(
        f'<svg class="{size}" aria-hidden="true" focusable="false" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        f'stroke-linejoin="round">{_icon_body(name)}</svg>'
    )


def mover(name: str) -> str:
    """Who moved an agent, as the user reads it: an agent by name, the Chair as "you"."""
    return CHAIR_OBJECT if name == CHAIR_NAME else name


def initials(name: str) -> str:
    """Up to two initials for an avatar disc: the first and last words' first letters."""
    words = name.split()
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][0].upper()
    return (words[0][0] + words[-1][0]).upper()


def when(moment: datetime) -> str:
    """A moment as the style guide writes it, in UTC; the page's script shows it in local time."""
    return moment.strftime("%d %b %Y %H:%M").lstrip("0")


def short(count: int) -> str:
    """A token count for tight places: 950, 1.2k, 48k, 1.2M. The unit and the decimal follow the
    rounded number, so 9,960 is 10k and 999,600 is 1.0M."""
    for size, unit in ((MILLION, "M"), (THOUSAND, "k")):
        if count >= size * ROUNDS_UP:
            whole = count / size
            return f"{whole:.0f}{unit}" if whole >= TWO_DIGITS else f"{whole:.1f}{unit}"
    return str(count)


templates.env.globals["icon"] = icon
templates.env.filters["initials"] = initials
templates.env.filters["mover"] = mover
templates.env.filters["when"] = when
templates.env.filters["short"] = short


def toast_header(kind: ToastKind, text: str, title: str | None = None) -> dict[str, str]:
    """The HX-Trigger header that shows one toast (decision 4); the kind has a title of its own
    unless another is given."""
    toast = {"kind": kind, "text": text} | ({} if title is None else {"title": title})
    return {"HX-Trigger": json.dumps({"toast": toast})}


def fragment(name: str, context: dict[str, Any]) -> str:
    """Part of a page, for the live stream or for an answer that changes the page in place."""
    return templates.get_template(name).render(context)


def page(
    request: Request,
    name: str,
    context: dict[str, Any],
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    """A whole page; an htmx request picks the part it needs with hx-select."""
    return templates.TemplateResponse(
        request, name, context, status_code=status_code, headers=headers
    )
