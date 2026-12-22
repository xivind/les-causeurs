"""The settings' screens: one page per section, the modes' tabs, and each setting's own row."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from causeurs.catalog.confirm import CEILING_CONFIRM_ABOVE, Confirmation
from causeurs.catalog.specs import SettingEntry, SettingKind, SettingSpec, SettingValue, text_key
from causeurs.catalog.values import format_value, value_text
from causeurs.facts.enums import AgentKind, Mode
from causeurs.services.agents import AgentService, ModelChoices
from causeurs.services.settings import SettingsService
from causeurs.texts.agents import EFFORT_LABELS
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.settings import GUARD_MODEL_EMPTY, SETTING_TEXTS
from causeurs.web.live import MODE_LINES
from causeurs.web.render import page, toast_header

router = APIRouter()

NOT_FOUND = "No such settings here."
MODES = "modes"
RAPPORTEUR = "rapporteur"
GUARD_MODEL = "guard.model"
REACTION_REST = "run.reaction_rest"
CEILING = "glasl_ceiling"
FLOOR_READ_ONLY = ("floor_rule", "mention_raises_hand")
ARC_EDITABLE = (CEILING, "patience")
FLOOR_RULES: Mapping[str, str] = {
    "score": "By score",
    "queue": "By the queue of hands",
    "chair": "By the Chair",
}


@dataclass(frozen=True)
class Section:
    """One page of the settings: its title, its icon and the line under the title."""

    title: str
    icon: str
    intro: str


@dataclass(frozen=True)
class Row:
    """One setting as its row shows it; value is what the field holds, never a formatted number."""

    key: str
    url: str
    kind: str
    label: str
    explanation: str
    value: str
    shown: str
    hint: str
    changed: bool
    error: str = ""

    @property
    def id(self) -> str:
        """The row's id in the page: the key, without the dots a selector would misread."""
        return "s-" + self.key.replace(".", "-")


@dataclass(frozen=True)
class Panel:
    """A titled group of rows; a folded one opens on a click."""

    title: str
    rows: list[Row]
    note: str = ""
    folded: bool = False


SECTIONS: Mapping[str, Section] = {
    "models": Section(
        "Models", "cpu", "The models with a fixed job. Every agent listens and speaks with its own."
    ),
    RAPPORTEUR: Section(
        "The Rapporteur",
        "scroll-text",
        "The salon's own voice: it takes no part in the floor, and remarks on how the "
        "conversation is going.",
    ),
    "calls": Section(
        "Calls and lengths",
        "gauge",
        "How many model calls run at once, and how much each may read and write. A running salon "
        "takes up a change at its next beat; Calls at once, at its next start.",
    ),
    "agents": Section(
        "Defaults for new agents",
        "user-round",
        "A new agent starts with a copy of these. Changing one changes no agent you already have.",
    ),
    "salons": Section(
        "Salons",
        "messages-square",
        "What a new salon starts with. You can set both anew for each salon you make.",
    ),
    MODES: Section(
        "Modes",
        "drama",
        "Each mode is a preset, shared by every salon that uses it. A running salon takes up a "
        "change at its next beat.",
    ),
    "guardrails": Section(
        "Guardrails",
        "triangle-alert",
        "What no agent may write, in any mode. A running salon takes up a change at its next beat.",
    ),
}


class SettingsNotFound(Exception):
    """No section, mode or setting has that name."""


def not_found(request: Request, _: SettingsNotFound) -> Response:
    """Settings that are not there: a page of its own, never a stack trace."""
    context = {"message": NOT_FOUND, "nav": "settings", "back": "/settings"}
    return page(request, "not_found.html", {**context, "back_label": "All settings"}, 404)


def _settings(request: Request) -> SettingsService:
    service: SettingsService = request.app.state.parts.settings
    return service


def _agents(request: Request) -> AgentService:
    service: AgentService = request.app.state.parts.agents
    return service


def _field_text(value: SettingValue) -> str:
    """A value as its field holds it: what check_value reads back, with no thousands separator."""
    if isinstance(value, bool):
        return format_value(value)
    return str(value).removesuffix(".0")


def _hint(spec: SettingSpec) -> str:
    """The line under a field: its limits and its default."""
    default = value_text(spec.key, spec.default)
    if spec.minimum is None or spec.maximum is None:
        return f"Default: {default}"
    limits = f"{format_value(spec.minimum)} to {format_value(spec.maximum)}"
    if spec.key.endswith(f".{CEILING}"):
        limits += f"; above {CEILING_CONFIRM_ABOVE} asks you to confirm"
    return f"{limits} · default {default}"


def _kind(spec: SettingSpec) -> str:
    """The control a row draws."""
    if not spec.editable:
        return "locked"
    return "model" if spec.key == GUARD_MODEL else spec.kind.value


def _row(entry: SettingEntry, typed: str | None = None, error: str = "") -> Row:
    """An entry's row; after a refusal, with the text that was typed and what is wrong with it."""
    spec = entry.spec
    text = SETTING_TEXTS[text_key(spec.key)]
    shown = value_text(spec.key, entry.value)
    return Row(
        key=spec.key,
        url=f"/settings/values/{spec.key}",
        kind=_kind(spec),
        label=text.label,
        explanation=text.explanation,
        value=_field_text(entry.value) if typed is None else typed,
        shown=FLOOR_RULES.get(shown, shown[:1].upper() + shown[1:]),
        hint=_hint(spec),
        changed=entry.overridden,
        error=error,
    )


def _rows(entries: Iterable[SettingEntry]) -> list[Row]:
    """The entries' rows, those that can be changed first."""
    return [_row(entry) for entry in sorted(entries, key=lambda entry: not entry.spec.editable)]


def _rapporteur_row(request: Request, typed: str | None = None, error: str = "") -> Row:
    rapporteur = _agents(request).built_ins()[0]
    return Row(
        key="rapporteur.model",
        url="/settings/rapporteur/model",
        kind="model",
        label="Model",
        explanation="The model the Rapporteur writes with. It writes nothing with it yet: its "
        "remarks are fixed texts until a later version.",
        value=rapporteur.model if typed is None else typed,
        shown=rapporteur.model,
        hint="",
        changed=False,
        error=error,
    )


def _mode_panels(entries: list[SettingEntry], mode: Mode) -> list[Panel]:
    """A mode's settings: who speaks, the arc, and folded, the numbers every mode shares."""
    prefix = f"mode.{mode.value}."
    floor: list[SettingEntry] = []
    arc: list[SettingEntry] = []
    for entry in entries:
        if not entry.spec.key.startswith(prefix):
            continue
        field = entry.spec.key.removeprefix(prefix)
        speaks = field in FLOOR_READ_ONLY or (entry.spec.editable and field not in ARC_EDITABLE)
        (floor if speaks else arc).append(entry)
    shared = [entry for entry in entries if entry.spec.key.startswith(("engagement.", "arc."))]
    return [
        Panel("Who speaks", [_row(entry) for entry in floor]),
        Panel("The arc", _rows(arc), "Read-only, except the Glasl ceiling and patience."),
        Panel(
            "Same in every mode",
            _rows(shared),
            "How engagement and the arc are measured. Read-only.",
            folded=True,
        ),
    ]


def _panels(request: Request, section: str, mode: Mode) -> list[Panel]:
    """What a section's page shows."""
    entries = _settings(request).entries()

    def having(*prefixes: str) -> list[SettingEntry]:
        return [entry for entry in entries if entry.spec.key.startswith(prefixes)]

    switches = [entry for entry in having("guard.") if entry.spec.kind is SettingKind.SWITCH]
    panels: Mapping[str, list[Panel]] = {
        "models": [Panel("The guard", _rows(having(GUARD_MODEL)))],
        RAPPORTEUR: [Panel("Its model", [_rapporteur_row(request)])],
        "calls": [
            Panel("Calls", _rows(e for e in having("run.") if e.spec.key != REACTION_REST)),
            Panel("Lengths", _rows(having("prompt.", "guard.max_tokens"))),
            Panel("Reactions", _rows(having(REACTION_REST))),
        ],
        "agents": [Panel("Every new agent", _rows(having("agent.")))],
        "salons": [Panel("Every new salon", _rows(having("salon.")))],
        "guardrails": [Panel("The hard limits", _rows(switches))],
    }
    return _mode_panels(entries, mode) if section == MODES else panels[section]


async def _models(request: Request, wanted: bool) -> ModelChoices:
    """The endpoint's models, asked for only where a row picks one."""
    return await _agents(request).available_models() if wanted else ModelChoices((), "")


async def _page(
    request: Request, section: str, mode: Mode, headers: dict[str, str] | None = None
) -> Response:
    context: dict[str, Any] = {
        "nav": "settings",
        "sections": SECTIONS,
        "current": section,
        "section": SECTIONS[section],
        "panels": _panels(request, section, mode),
        "mode": mode if section == MODES else None,
        "mode_names": MODE_NAMES,
        "mode_line": MODE_LINES[mode][1],
        **_row_context(await _models(request, section in ("models", RAPPORTEUR))),
    }
    return page(request, "settings.html", context, headers=headers)


def _row_context(models: ModelChoices) -> dict[str, Any]:
    """What every row's template reads besides the row."""
    return {
        "models": models,
        "efforts": EFFORT_LABELS,
        "own_model": GUARD_MODEL_EMPTY[:1].upper() + GUARD_MODEL_EMPTY[1:],
        "guard_model": GUARD_MODEL,
    }


async def _answer(request: Request, row: Row, headers: dict[str, str] | None = None) -> Response:
    """One setting's row, which takes the place of the one in the page."""
    models = await _models(request, row.kind == "model")
    context = {"row": row, **_row_context(models)}
    return page(request, "_setting_row.html", context, headers=headers)


def _entry(request: Request, key: str) -> SettingEntry:
    for entry in _settings(request).entries():
        if entry.spec.key == key:
            return entry
    raise SettingsNotFound(key)


def _mode(name: str) -> Mode:
    try:
        return Mode(name)
    except ValueError:
        raise SettingsNotFound(name) from None


def _question(row: Row, value: str, asked: Confirmation) -> dict[str, str]:
    """The header that opens the confirm dialog once the row is back in place."""
    detail = {
        "row": row.id,
        "url": row.url,
        "value": value,
        "title": asked.title,
        "text": asked.text,
        "action": asked.action,
    }
    return {"HX-Trigger-After-Settle": json.dumps({"ask": detail})}


@router.get("/settings")
def first_section() -> Response:
    return RedirectResponse(f"/settings/{next(iter(SECTIONS))}", status_code=303)


@router.get("/settings/modes")
def first_mode() -> Response:
    return RedirectResponse(f"/settings/modes/{next(iter(MODE_NAMES)).value}", status_code=303)


@router.get("/settings/modes/{mode}", response_class=HTMLResponse)
async def mode_settings(request: Request, mode: str) -> Response:
    return await _page(request, MODES, _mode(mode))


@router.delete("/settings/modes/{mode}/values", response_class=HTMLResponse)
async def reset_mode(request: Request, mode: str) -> Response:
    chosen = _mode(mode)
    result = _settings(request).reset_mode(chosen)
    header = toast_header("ok" if result.ok else "warning", result.text)
    return await _page(request, MODES, chosen, header)


@router.get("/settings/{section}", response_class=HTMLResponse)
async def section_settings(request: Request, section: str) -> Response:
    if section not in SECTIONS:
        raise SettingsNotFound(section)
    return await _page(request, section, next(iter(MODE_NAMES)))


@router.put("/settings/rapporteur/model", response_class=HTMLResponse)
async def set_rapporteur_model(request: Request) -> Response:
    typed = str((await request.form()).get("value", ""))
    result = _agents(request).set_built_in_model(AgentKind.RAPPORTEUR, typed)
    if not result.ok:
        return await _answer(request, _rapporteur_row(request, typed, result.text))
    return await _answer(request, _rapporteur_row(request), toast_header("ok", result.text))


@router.put("/settings/values/{key}", response_class=HTMLResponse)
async def save_setting(request: Request, key: str) -> Response:
    """Save one setting. A risky change comes back as it was, with the question to ask first."""
    form = await request.form()
    entry = _entry(request, key)
    service = _settings(request)
    # A switch that is off sends no value, as any checkbox.
    missing = "off" if entry.spec.kind is SettingKind.SWITCH else ""
    typed = str(form.get("value", missing))
    confirmed = form.get("confirmed") == "yes"
    asked = None if confirmed else service.confirmation(key, typed)
    if asked is not None:
        row = _row(entry)
        return await _answer(request, row, _question(row, typed, asked))
    result = service.save(key, typed, confirmed)
    if not result.ok:
        return await _answer(request, _row(entry, typed, result.text))
    return await _answer(request, _row(_entry(request, key)), toast_header("ok", result.text))


@router.delete("/settings/values/{key}", response_class=HTMLResponse)
async def reset_setting(request: Request, key: str) -> Response:
    result = _settings(request).reset(key)
    header = toast_header("ok" if result.ok else "warning", result.text)
    return await _answer(request, _row(_entry(request, key)), header)
