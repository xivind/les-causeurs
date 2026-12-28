"""The agents' screens: the list, the agent builder and the evolution log."""

from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from causeurs.catalog.blueprint import BLUEPRINT_FIELDS, blueprint_of, blueprint_values
from causeurs.catalog.values import format_value
from causeurs.facts.enums import ChangeAuthor, ChangeKind, Hue
from causeurs.facts.records import NOTE_FIELDS, TRAITS, AgentFacts, Blueprint, FieldValue
from causeurs.prompts.tokens import estimate_tokens, notes_tokens
from causeurs.rules.evolution import OWN_FIELDS, VIEWS
from causeurs.services.agents import MEMORY_FIELDS, AgentNotFound, AgentService, ModelChoices
from causeurs.services.salons import SalonNotFound
from causeurs.texts.agents import (
    ALL_AGENTS,
    EFFORT_LABELS,
    FIELD_LABELS,
    NO_AGENT,
    TECH_HELP,
    TRAIT_ENDS,
)
from causeurs.web.access import agent_service, salon_service, settings_service
from causeurs.web.render import page, toast_header

router = APIRouter()

SWITCHES = ("takes_notes", "changes_itself")
TECH_KEYS = ("temperature", "max_tokens", "reasoning_effort", "token_cap", *SWITCHES)
SHARED_FIELDS = ("traits", *NOTE_FIELDS, *VIEWS)
MEMORY_SIZE = "evolution.memory_max_tokens"
LOG_AUTHORS: Mapping[str, ChangeAuthor | None] = {
    "all": None,
    "agent": ChangeAuthor.AGENT,
    "you": ChangeAuthor.YOU,
}
FIRST_VERSION = "first"
FROM_AGENT = "agent"


def _salon_from(request: Request) -> int | None:
    """The salon an agent was opened from; None when it was not, or the salon is gone."""
    salon_id = request.query_params.get("salon", "")
    if not salon_id.isdecimal():
        return None
    try:
        return salon_service(request).summary(int(salon_id)).salon.id
    except SalonNotFound:
        return None


def _came_from(request: Request) -> dict[str, str]:
    """The way back to the salon an agent was opened from, and what its pages add to their
    addresses to keep it; both empty when it was not, or the salon is gone."""
    salon_id = _salon_from(request)
    if salon_id is None:
        return {"back": "", "came_from": ""}
    return {"back": f"/salons/{salon_id}", "came_from": f"?salon={salon_id}"}


def _text(value: FieldValue) -> str:
    """A field's value as the form writes it: no thousands separators, floats short, a switch as
    on or off."""
    if isinstance(value, bool):
        return "on" if value else "off"
    return f"{value:g}" if isinstance(value, float) else str(value)


def _texts(blueprint: Blueprint) -> dict[str, str]:
    return {field: _text(value) for field, value in blueprint_values(blueprint).items()}


def _form(data: Mapping[str, Any]) -> dict[str, str]:
    """The agent's fields from a submitted form; anything else is dropped."""
    return {
        field: str(data[field]) for field in (*BLUEPRINT_FIELDS, *MEMORY_FIELDS) if field in data
    }


def _own(request: Request, agent: AgentFacts | None) -> dict[str, Any]:
    """What is the agent's own: the fields it has changed, by name, and the size of its notes."""
    if agent is None:
        return {
            "changed": {},
            "own_fields": OWN_FIELDS,
            "shared_fields": SHARED_FIELDS,
            "newer": {},
        }
    entries = {entry.spec.key: entry for entry in settings_service(request).entries()}
    return {
        "changed": {
            change.field: change for change in agent_service(request).self_changes(agent.id)
        },
        "own_fields": OWN_FIELDS,
        "shared_fields": SHARED_FIELDS,
        "newer": {},
        "notes_parts": {field: estimate_tokens(getattr(agent, field)) for field in NOTE_FIELDS},
        "notes_size": notes_tokens(agent.memory_notes, agent.knowledge_notes),
        "memory_size": entries[MEMORY_SIZE].value,
    }


def _shown(value: FieldValue) -> str:
    """A default as its help says it."""
    return _text(value) if isinstance(value, bool) else format_value(value)


def _tech_help(request: Request) -> dict[str, dict[str, str]]:
    """For each Tech field: its limits and default as help, and the default to reset to."""
    entries = {entry.spec.key: entry for entry in settings_service(request).entries()}
    found: dict[str, dict[str, str]] = {}
    for field in TECH_KEYS:
        entry = entries[f"agent.{field}"]
        spec = entry.spec
        shown = EFFORT_LABELS.get(str(entry.value), _shown(entry.value))
        help_text = TECH_HELP[field].format(
            minimum=format_value(spec.minimum) if spec.minimum is not None else "",
            maximum=format_value(spec.maximum) if spec.maximum is not None else "",
            default=shown.lower() if field == "reasoning_effort" else shown,
        )
        found[field] = {"help": help_text, "default": _text(entry.value)}
    return found


def _builder(
    request: Request,
    agent: AgentFacts | None,
    values: Mapping[str, str],
    models: ModelChoices,
    errors: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Everything the builder's template shows."""
    return {
        "agent": agent,
        "values": values,
        "errors": errors or {},
        "models": models,
        "labels": FIELD_LABELS,
        "hues": [hue.value for hue in Hue],
        "traits": [(field, *TRAIT_ENDS[field]) for field in TRAITS],
        "switches": SWITCHES,
        "efforts": EFFORT_LABELS,
        "tech": _tech_help(request),
        **_own(request, agent),
        **_came_from(request),
        "name_lock": agent_service(request).name_lock(agent.id) if agent else None,
        "nav": "agents",
    }


def _member(service: AgentService, agent_id: int) -> AgentFacts:
    agent = service.member(agent_id)
    if agent is None:
        raise AgentNotFound(agent_id)
    return agent


def not_found(request: Request, _: AgentNotFound) -> Response:
    """An agent that is not there: a page of its own, never a stack trace."""
    context = {"message": NO_AGENT, "nav": "agents", "back": "/agents", "back_label": ALL_AGENTS}
    return page(request, "not_found.html", context, 404)


@router.get("/agents", response_class=HTMLResponse)
def agents_list(request: Request) -> Response:
    return page(
        request, "agents.html", {"members": agent_service(request).members(), "nav": "agents"}
    )


@router.get("/agents/new", response_class=HTMLResponse)
async def new_agent(request: Request) -> Response:
    service = agent_service(request)
    draft = service.draft()
    models = await service.available_models()
    return page(request, "builder.html", _builder(request, None, _texts(draft), models))


@router.post("/agents", response_class=HTMLResponse)
async def add_agent(request: Request) -> Response:
    service = agent_service(request)
    fields = _form(await request.form())
    result = service.add(fields)
    models = await service.available_models()
    if not result.ok or result.agent is None:
        context = _builder(request, None, fields, models, result.errors)
        return page(
            request, "builder.html", context, headers=toast_header("warning", result.message)
        )
    context = _builder(request, result.agent, _texts(blueprint_of(result.agent)), models)
    headers = {**toast_header("ok", result.message), "HX-Push-Url": f"/agents/{result.agent.id}"}
    return page(request, "builder.html", context, headers=headers)


@router.get("/agents/{agent_id}", response_class=HTMLResponse)
async def agent(request: Request, agent_id: int) -> Response:
    service = agent_service(request)
    current = _member(service, agent_id)
    models = await service.available_models()
    return page(
        request, "builder.html", _builder(request, current, _texts(blueprint_of(current)), models)
    )


@router.put("/agents/{agent_id}", response_class=HTMLResponse)
async def save_agent(request: Request, agent_id: int) -> Response:
    """Store the fields sent, and answer with what they change on the page. The page sends one
    field at a time, with the text it was showing in it."""
    service = agent_service(request)
    form = await request.form()
    fields = _form(form)
    seen = dict.fromkeys(fields, str(form["seen"])) if "seen" in form else None
    result = service.save(agent_id, fields, _salon_from(request), seen)
    current = result.agent or _member(service, agent_id)
    context = {
        "agent": current,
        "sent": list(fields),
        "errors": result.errors,
        **_own(request, current),
        **_came_from(request),
        "newer": result.newer,
        "by_agent": result.by_agent,
    }
    headers = toast_header("ok" if result.ok else "warning", result.message)
    return page(request, "_agent_saved.html", context, headers=headers)


@router.delete("/agents/{agent_id}/changes/{field}", response_class=HTMLResponse)
def undo_change(request: Request, agent_id: int, field: str) -> Response:
    """Take back what the agent made of a field, and answer with the field as it is now."""
    service = agent_service(request)
    result = service.undo(agent_id, field, _salon_from(request))
    header = toast_header("ok" if result.ok else "warning", result.text)
    if not result.ok:
        return Response(status_code=200, headers=header)
    current = _member(service, agent_id)
    context = {
        "agent": current,
        "field": field,
        "traits": TRAITS,
        "value": _texts(blueprint_of(current))[field],
        **_own(request, current),
        **_came_from(request),
    }
    return page(request, "_agent_undone.html", context, headers=header)


@router.post("/agents/{agent_id}/copies", response_class=HTMLResponse)
async def duplicate_agent(request: Request, agent_id: int) -> Response:
    service = agent_service(request)
    result = service.duplicate(agent_id)
    assert result.agent is not None  # a duplicate is always stored
    models = await service.available_models()
    context = _builder(request, result.agent, _texts(blueprint_of(result.agent)), models)
    address = f"/agents/{result.agent.id}{context['came_from']}"
    headers = {**toast_header("ok", result.message), "HX-Push-Url": address}
    return page(request, "builder.html", context, headers=headers)


@router.delete("/agents/{agent_id}", response_class=HTMLResponse)
def delete_agent(request: Request, agent_id: int) -> Response:
    service = agent_service(request)
    result = service.delete(agent_id)
    if not result.ok:
        return Response(
            status_code=200, headers={**toast_header("warning", result.text), "HX-Reswap": "none"}
        )
    headers = {**toast_header("ok", result.text), "HX-Push-Url": "/agents"}
    context = {"members": service.members(), "nav": "agents"}
    return page(request, "agents.html", context, headers=headers)


def _log_context(
    request: Request, agent_id: int, by: str, before: int | None = None
) -> dict[str, Any]:
    service = agent_service(request)
    current = _member(service, agent_id)
    chosen = by if by in LOG_AUTHORS else "all"
    return {
        "agent": current,
        "log": service.log_page(agent_id, LOG_AUTHORS[chosen], before),
        "by": chosen,
        "labels": FIELD_LABELS,
        "efforts": EFFORT_LABELS,
        "kinds": ChangeKind,
        **_came_from(request),
        "nav": "agents",
    }


@router.get("/agents/{agent_id}/log", response_class=HTMLResponse)
def evolution_log(request: Request, agent_id: int, by: str = "all") -> Response:
    return page(request, "log.html", _log_context(request, agent_id, by))


@router.get("/agents/{agent_id}/log/records", response_class=HTMLResponse)
def earlier_records(request: Request, agent_id: int, before: int, by: str = "all") -> Response:
    """The next page of the log's records, older than that one."""
    return page(request, "_log_records.html", _log_context(request, agent_id, by, before))


@router.put("/agents/{agent_id}/version", response_class=HTMLResponse)
async def set_version(request: Request, agent_id: int) -> Response:
    """Bring the agent back to its first record, the one version it can go back to, its memory
    notes too when the reset is a hard one, and stay on the page that asked: the agent's own, or
    its log."""
    form = await request.form()
    if form.get("version") != FIRST_VERSION:
        return Response(status_code=422)
    service = agent_service(request)
    result = service.reset(agent_id, _salon_from(request), hard=form.get("hard") == "yes")
    header = toast_header("ok" if result.ok else "warning", result.text)
    if form.get("from") != FROM_AGENT:
        return page(request, "log.html", _log_context(request, agent_id, "all"), headers=header)
    current = _member(service, agent_id)
    models = await service.available_models()
    context = _builder(request, current, _texts(blueprint_of(current)), models)
    return page(request, "builder.html", context, headers=header)
