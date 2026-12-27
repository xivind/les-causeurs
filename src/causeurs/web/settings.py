"""The settings' screens: one page per section, the modes' tabs, and each setting's own row."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from causeurs.catalog.confirm import CEILING_CONFIRM_ABOVE, Confirmation
from causeurs.catalog.records import RAPPORTEUR_TEMPERATURE
from causeurs.catalog.specs import SettingEntry, SettingKind, SettingSpec, SettingValue, text_key
from causeurs.catalog.values import format_value, value_text
from causeurs.facts.enums import AgentKind, Mode, ReasoningEffort
from causeurs.services.agents import ModelChoices
from causeurs.texts import settings as texts
from causeurs.texts.agents import EFFORT_LABELS
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.salon import MODE_LINES
from causeurs.web.access import agent_service, settings_service
from causeurs.web.live import limits
from causeurs.web.render import page, toast_header

router = APIRouter()

MODES = "modes"
RAPPORTEUR = "rapporteur"
GUARD_MODEL = "guard.model"
GUARD_TEMPERATURE = "guard.temperature"
AGENT_MODEL = "agent.model"
MODEL_ROLES: Mapping[str, str] = {GUARD_MODEL: "guard", AGENT_MODEL: "agent-defaults"}
RAPPORTEUR_DEFAULTS: Mapping[str, str] = {
    "temperature": format_value(RAPPORTEUR_TEMPERATURE),
    "effort": ReasoningEffort.MODEL_DEFAULT.value,
}
REACTION_REST = "run.reaction_rest"
CEILING = "glasl_ceiling"
FLOOR_READ_ONLY = ("floor_rule", "mention_raises_hand")
ARC_EDITABLE = (CEILING, "patience")


@dataclass(frozen=True)
class Section:
    """One page of the settings: its title, its icon and the line under the title."""

    title: str
    icon: str
    intro: str


@dataclass(frozen=True)
class Row:
    """One setting as its row shows it; value is what the field holds, never a formatted number.
    For a model: empty names the choice of none, if there is one, test the role it is tried in,
    if there is a model to try. note is said under the field."""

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
    empty: str = ""
    test: str = ""
    note: str = ""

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


SECTION_ICONS: Mapping[str, str] = {
    RAPPORTEUR: "scroll-text",
    "calls": "gauge",
    "agents": "user-round",
    "salons": "messages-square",
    MODES: "drama",
    "guardrails": "triangle-alert",
}
SECTIONS: Mapping[str, Section] = {
    name: Section(texts.SECTION_TITLES[name], icon, texts.SECTION_INTROS[name])
    for name, icon in SECTION_ICONS.items()
}


class SettingsNotFound(Exception):
    """No section, mode or setting has that name."""


def not_found(request: Request, _: SettingsNotFound) -> Response:
    """Settings that are not there: a page of its own, never a stack trace."""
    context = {"message": texts.NO_SETTINGS, "nav": "settings", "back": "/settings"}
    return page(request, "not_found.html", {**context, "back_label": texts.ALL_SETTINGS}, 404)


def _field_text(value: SettingValue) -> str:
    """A value as its field holds it: what check_value reads back, with no thousands separator."""
    if isinstance(value, bool):
        return format_value(value)
    return str(value).removesuffix(".0")


def _hint(spec: SettingSpec) -> str:
    """The line under a field: its limits and its default."""
    default = value_text(spec.key, spec.default)
    if spec.minimum is None or spec.maximum is None:
        return texts.DEFAULT.format(default=default)
    shown = limits(spec.key)
    if spec.key.endswith(f".{CEILING}"):
        shown += texts.CONFIRMS_ABOVE.format(value=CEILING_CONFIRM_ABOVE)
    return texts.LIMITS_THEN_DEFAULT.format(limits=shown, default=default)


def _kind(spec: SettingSpec) -> str:
    """The control a row draws."""
    if not spec.editable:
        return "locked"
    return "model" if spec.key in MODEL_ROLES else spec.kind.value


def _note(entry: SettingEntry) -> str:
    """What is said under the field, besides its limits."""
    if entry.spec.key == GUARD_TEMPERATURE:
        return texts.GUARD_TEMPERATURE_NOTE
    return texts.GUARD_MODEL_NOTE if entry.spec.key == GUARD_MODEL and not entry.value else ""


def _row(entry: SettingEntry, typed: str | None = None, error: str = "") -> Row:
    """An entry's row; after a refusal, with the text that was typed and what is wrong with it."""
    spec = entry.spec
    text = texts.SETTING_TEXTS[text_key(spec.key)]
    shown = value_text(spec.key, entry.value)
    empty = value_text(spec.key, "") if spec.key in MODEL_ROLES else ""
    return Row(
        key=spec.key,
        url=f"/settings/values/{spec.key}",
        kind=_kind(spec),
        label=text.label,
        explanation=text.explanation,
        value=_field_text(entry.value) if typed is None else typed,
        shown=texts.FLOOR_RULES.get(shown, shown[:1].upper() + shown[1:]),
        hint=_hint(spec),
        changed=entry.overridden,
        error=error,
        empty=empty[:1].upper() + empty[1:],
        test=MODEL_ROLES.get(spec.key, "") if entry.value else "",
        note=_note(entry),
    )


def _rows(entries: Iterable[SettingEntry]) -> list[Row]:
    """The entries' rows, those that can be changed first."""
    return [_row(entry) for entry in sorted(entries, key=lambda entry: not entry.spec.editable)]


def _rapporteur_row(
    field: str, kind: str, text: texts.SettingText, value: str, error: str = ""
) -> Row:
    """One of the Rapporteur's own rows: kept with the agent, not among the settings."""
    return Row(
        key=f"{RAPPORTEUR}.{field}",
        url=f"/settings/{RAPPORTEUR}/{field}",
        kind=kind,
        label=text.label,
        explanation=text.explanation,
        value=value,
        shown=value,
        hint="",
        changed=False,
        error=error,
    )


def _model_row(request: Request, typed: str | None = None, error: str = "") -> Row:
    stored = agent_service(request).built_ins()[0].model
    value = stored if typed is None else typed
    row = _rapporteur_row("model", "model", texts.RAPPORTEUR_MODEL, value, error)
    return replace(row, test=RAPPORTEUR if stored else "")


def _effort_row(request: Request, error: str = "") -> Row:
    stored = agent_service(request).built_ins()[0].reasoning_effort.value
    row = _rapporteur_row("effort", "choice", texts.RAPPORTEUR_EFFORT, stored, error)
    default = value_text("agent.reasoning_effort", RAPPORTEUR_DEFAULTS["effort"])
    return replace(
        row,
        hint=texts.DEFAULT.format(default=default),
        changed=stored != RAPPORTEUR_DEFAULTS["effort"],
    )


def _temperature_row(request: Request, typed: str | None = None, error: str = "") -> Row:
    stored = agent_service(request).built_ins()[0].temperature
    value = _field_text(stored) if typed is None else typed
    row = _rapporteur_row("temperature", "float", texts.RAPPORTEUR_TEMPERATURE, value, error)
    default = RAPPORTEUR_DEFAULTS["temperature"]
    return replace(
        row,
        hint=texts.LIMITS_THEN_DEFAULT.format(limits=limits("agent.temperature"), default=default),
        changed=stored != RAPPORTEUR_TEMPERATURE,
    )


def _rapporteur_rows(request: Request) -> list[Row]:
    return [_model_row(request), _temperature_row(request), _effort_row(request)]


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
        Panel(texts.WHO_SPEAKS, [_row(entry) for entry in floor]),
        Panel(texts.THE_ARC, _rows(arc), texts.THE_ARC_NOTE),
        Panel(
            texts.SHARED,
            _rows(shared),
            texts.SHARED_NOTE,
            folded=True,
        ),
    ]


def _panels(request: Request, section: str, mode: Mode) -> list[Panel]:
    """What a section's page shows."""
    entries = settings_service(request).entries()

    def having(*prefixes: str) -> list[SettingEntry]:
        return [entry for entry in entries if entry.spec.key.startswith(prefixes)]

    switches = [entry for entry in having("guard.") if entry.spec.kind is SettingKind.SWITCH]
    panels: Mapping[str, list[Panel]] = {
        RAPPORTEUR: [Panel(texts.HOW_IT_WRITES, _rapporteur_rows(request))],
        "calls": [
            Panel(texts.CALLS, _rows(e for e in having("run.") if e.spec.key != REACTION_REST)),
            Panel(texts.LENGTHS, _rows(having("prompt.", "guard.max_tokens"))),
            Panel(texts.REACTIONS, _rows(having(REACTION_REST))),
        ],
        "agents": [
            Panel(texts.MODEL_DEFAULTS, _rows(having("agent."))),
            Panel(texts.MEMORY_AND_CHANGE, _rows(having("evolution."))),
        ],
        "salons": [Panel(texts.EVERY_NEW_SALON, _rows(having("salon.")))],
        "guardrails": [
            Panel(texts.THE_HARD_LIMITS, _rows(switches)),
            Panel(texts.THE_GUARD, _rows(having(GUARD_MODEL, GUARD_TEMPERATURE))),
        ],
    }
    return _mode_panels(entries, mode) if section == MODES else panels[section]


async def _models(request: Request, wanted: bool) -> ModelChoices:
    """The endpoint's models, asked for only where a row picks one."""
    return await agent_service(request).available_models() if wanted else ModelChoices((), "")


async def _page(
    request: Request, section: str, mode: Mode, headers: dict[str, str] | None = None
) -> Response:
    panels = _panels(request, section, mode)
    picks = any(row.kind == "model" for panel in panels for row in panel.rows)
    context: dict[str, Any] = {
        "nav": "settings",
        "sections": SECTIONS,
        "current": section,
        "section": SECTIONS[section],
        "panels": panels,
        "mode": mode if section == MODES else None,
        "mode_names": MODE_NAMES,
        "mode_line": MODE_LINES[mode],
        **_row_context(await _models(request, picks)),
    }
    return page(request, "settings.html", context, headers=headers)


def _row_context(models: ModelChoices) -> dict[str, Any]:
    """What every row's template reads besides the row."""
    return {
        "models": models,
        "efforts": EFFORT_LABELS,
    }


async def _answer(request: Request, row: Row, headers: dict[str, str] | None = None) -> Response:
    """One setting's row, which takes the place of the one in the page."""
    models = await _models(request, row.kind == "model")
    context = {"row": row, **_row_context(models)}
    return page(request, "_setting_row.html", context, headers=headers)


def _entry(request: Request, key: str) -> SettingEntry:
    for entry in settings_service(request).entries():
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
    result = settings_service(request).reset_mode(chosen)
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
    result = agent_service(request).set_built_in_model(AgentKind.RAPPORTEUR, typed)
    if not result.ok:
        return await _answer(request, _model_row(request, typed, result.text))
    return await _answer(request, _model_row(request), toast_header("ok", result.text))


async def _set_effort(request: Request, typed: str) -> Response:
    result = agent_service(request).set_built_in_effort(AgentKind.RAPPORTEUR, typed)
    if not result.ok:
        return await _answer(request, _effort_row(request, result.text))
    return await _answer(request, _effort_row(request), toast_header("ok", result.text))


async def _set_temperature(request: Request, typed: str) -> Response:
    result = agent_service(request).set_built_in_temperature(AgentKind.RAPPORTEUR, typed)
    if not result.ok:
        return await _answer(request, _temperature_row(request, typed, result.text))
    return await _answer(request, _temperature_row(request), toast_header("ok", result.text))


@router.put("/settings/rapporteur/effort", response_class=HTMLResponse)
async def set_rapporteur_effort(request: Request) -> Response:
    return await _set_effort(request, str((await request.form()).get("value", "")))


@router.delete("/settings/rapporteur/effort", response_class=HTMLResponse)
async def reset_rapporteur_effort(request: Request) -> Response:
    return await _set_effort(request, RAPPORTEUR_DEFAULTS["effort"])


@router.put("/settings/rapporteur/temperature", response_class=HTMLResponse)
async def set_rapporteur_temperature(request: Request) -> Response:
    return await _set_temperature(request, str((await request.form()).get("value", "")))


@router.delete("/settings/rapporteur/temperature", response_class=HTMLResponse)
async def reset_rapporteur_temperature(request: Request) -> Response:
    return await _set_temperature(request, RAPPORTEUR_DEFAULTS["temperature"])


@router.put("/settings/values/{key}", response_class=HTMLResponse)
async def save_setting(request: Request, key: str) -> Response:
    """Save one setting. A risky change comes back as it was, with the question to ask first."""
    form = await request.form()
    entry = _entry(request, key)
    service = settings_service(request)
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
    result = settings_service(request).reset(key)
    header = toast_header("ok" if result.ok else "warning", result.text)
    return await _answer(request, _row(_entry(request, key)), header)
