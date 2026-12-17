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

PACKAGE = Path(__file__).resolve().parents[1]
STATIC = PACKAGE / "static"
LUCIDE = STATIC / "vendor" / "lucide"
TEMPLATES = Path(__file__).resolve().parent / "templates"

ToastKind = Literal["ok", "warning", "error"]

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


templates.env.globals["icon"] = icon
templates.env.filters["initials"] = initials
templates.env.filters["when"] = when


def toast_header(kind: ToastKind, text: str) -> dict[str, str]:
    """The HX-Trigger header that shows one toast (decision 4)."""
    return {"HX-Trigger": json.dumps({"toast": {"kind": kind, "text": text}})}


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
