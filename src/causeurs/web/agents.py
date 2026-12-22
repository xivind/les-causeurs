"""The agents' screens: the list, the agent builder and the evolution log."""

from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from causeurs.catalog.blueprint import BLUEPRINT_FIELDS, TRAITS, blueprint_of, blueprint_values
from causeurs.catalog.values import format_value
from causeurs.facts.enums import ChangeAuthor, ChangeKind, Hue
from causeurs.facts.records import AgentFacts, Blueprint, FieldValue
from causeurs.services.agents import AgentNotFound, AgentService, ModelChoices
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.texts.agents import EFFORT_LABELS, FIELD_LABELS, TECH_HELP, TRAIT_ENDS
from causeurs.web.render import page, toast_header

router = APIRouter()

TECH_KEYS = ("temperature", "max_tokens", "reasoning_effort", "token_cap")
LOG_FILTERS = ("all", "agent", "you")
FIRST_VERSION = "first"
NOT_FOUND = "No agent here: it may have been deleted."


def _agents(request: Request) -> AgentService:
    service: AgentService = request.app.state.parts.agents
    return service


def _salon_from(request: Request) -> int | None:
    """The salon an agent was opened from; None when it was not, or the salon is gone."""
    salon_id = request.query_params.get("salon", "")
    if not salon_id.isdecimal():
        return None
    salons: SalonService = request.app.state.parts.salons
    try:
        return salons.summary(int(salon_id)).salon.id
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
    """A field's value as the form writes it: no thousands separators, floats short."""
    return f"{value:g}" if isinstance(value, float) else str(value)


def _texts(blueprint: Blueprint) -> dict[str, str]:
    return {field: _text(value) for field, value in blueprint_values(blueprint).items()}


def _form(data: Mapping[str, Any]) -> dict[str, str]:
    """The blueprint's fields from a submitted form; anything else is dropped."""
    return {field: str(data[field]) for field in BLUEPRINT_FIELDS if field in data}


def _tech_help(request: Request) -> dict[str, dict[str, str]]:
    """For each Tech field: its limits and default as help, and the default to reset to."""
    entries = {entry.spec.key: entry for entry in request.app.state.parts.settings.entries()}
    found: dict[str, dict[str, str]] = {}
    for field in TECH_KEYS:
        entry = entries[f"agent.{field}"]
        spec = entry.spec
        shown = EFFORT_LABELS.get(str(entry.value), format_value(entry.value))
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
        "efforts": EFFORT_LABELS,
        "tech": _tech_help(request),
        **_came_from(request),
        "name_lock": _agents(request).name_lock(agent.id) if agent else None,
        "nav": "agents",
    }


def _member(service: AgentService, agent_id: int) -> AgentFacts:
    agent = service.member(agent_id)
    if agent is None:
        raise AgentNotFound(agent_id)
    return agent


def not_found(request: Request, _: AgentNotFound) -> Response:
    """An agent that is not there: a page of its own, never a stack trace."""
    context = {"message": NOT_FOUND, "nav": "agents", "back": "/agents", "back_label": "All agents"}
    return page(request, "not_found.html", context, 404)


@router.get("/agents", response_class=HTMLResponse)
def agents_list(request: Request) -> Response:
    return page(request, "agents.html", {"members": _agents(request).members(), "nav": "agents"})


@router.get("/agents/new", response_class=HTMLResponse)
async def new_agent(request: Request) -> Response:
    service = _agents(request)
    draft = service.draft()
    models = await service.available_models()
    return page(request, "builder.html", _builder(request, None, _texts(draft), models))


@router.post("/agents", response_class=HTMLResponse)
async def add_agent(request: Request) -> Response:
    service = _agents(request)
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
    service = _agents(request)
    current = _member(service, agent_id)
    models = await service.available_models()
    return page(
        request, "builder.html", _builder(request, current, _texts(blueprint_of(current)), models)
    )


@router.put("/agents/{agent_id}", response_class=HTMLResponse)
async def save_agent(request: Request, agent_id: int) -> Response:
    service = _agents(request)
    fields = _form(await request.form())
    result = service.save(agent_id, fields, _salon_from(request))
    models = await service.available_models()
    if not result.ok or result.agent is None:
        current = _member(service, agent_id)
        values = {**_texts(blueprint_of(current)), **fields}
        context = _builder(request, current, values, models, result.errors)
        return page(
            request, "builder.html", context, headers=toast_header("warning", result.message)
        )
    context = _builder(request, result.agent, _texts(blueprint_of(result.agent)), models)
    return page(request, "builder.html", context, headers=toast_header("ok", result.message))


@router.post("/agents/{agent_id}/copies", response_class=HTMLResponse)
async def duplicate_agent(request: Request, agent_id: int) -> Response:
    service = _agents(request)
    result = service.duplicate(agent_id)
    assert result.agent is not None  # a duplicate is always stored
    models = await service.available_models()
    context = _builder(request, result.agent, _texts(blueprint_of(result.agent)), models)
    address = f"/agents/{result.agent.id}{context['came_from']}"
    headers = {**toast_header("ok", result.message), "HX-Push-Url": address}
    return page(request, "builder.html", context, headers=headers)


@router.delete("/agents/{agent_id}", response_class=HTMLResponse)
def delete_agent(request: Request, agent_id: int) -> Response:
    service = _agents(request)
    result = service.delete(agent_id)
    if not result.ok:
        return Response(
            status_code=200, headers={**toast_header("warning", result.text), "HX-Reswap": "none"}
        )
    headers = {**toast_header("ok", result.text), "HX-Push-Url": "/agents"}
    context = {"members": service.members(), "nav": "agents"}
    return page(request, "agents.html", context, headers=headers)


def _log_context(request: Request, agent_id: int, by: str) -> dict[str, Any]:
    service = _agents(request)
    current = _member(service, agent_id)
    records = service.evolution_log(agent_id)
    shown = {
        "all": records,
        "agent": [r for r in records if r.author is ChangeAuthor.AGENT],
        "you": [r for r in records if r.author is ChangeAuthor.YOU],
    }[by if by in LOG_FILTERS else "all"]
    return {
        "agent": current,
        "records": shown,
        "by": by if by in LOG_FILTERS else "all",
        "labels": FIELD_LABELS,
        "efforts": EFFORT_LABELS,
        "kinds": ChangeKind,
        **_came_from(request),
        "nav": "agents",
    }


@router.get("/agents/{agent_id}/log", response_class=HTMLResponse)
def evolution_log(request: Request, agent_id: int, by: str = "all") -> Response:
    return page(request, "log.html", _log_context(request, agent_id, by))


@router.put("/agents/{agent_id}/version", response_class=HTMLResponse)
async def set_version(request: Request, agent_id: int) -> Response:
    """Bring the agent back to its first record, the one version it can go back to."""
    if (await request.form()).get("version") != FIRST_VERSION:
        return Response(status_code=422)
    result = _agents(request).reset(agent_id, _salon_from(request))
    context = _log_context(request, agent_id, "all")
    header = toast_header("ok" if result.ok else "warning", result.text)
    return page(request, "log.html", context, headers=header)
