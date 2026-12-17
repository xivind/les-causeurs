"""The salons' screens: the overview with the archive bar, the new salon and the salon page."""

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from causeurs.catalog.values import format_value
from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import Mode, SalonState
from causeurs.services.agents import AgentService
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.texts.prompt import MODE_NAMES
from causeurs.web.render import page, toast_header

router = APIRouter()

NOT_FOUND = "No salon here: it may have been deleted."
FORM_FIELDS = ("topic", "goal", "mode", "max_agents", "token_cap")
SETTING_KEYS = {"max_agents": "salon.max_agents", "token_cap": "salon.token_cap"}
OVERVIEW = "overview"

MODE_LINES: Mapping[Mode, tuple[str, str]] = {
    Mode.BABYLON: ("flame", "Everyone talks: big bursts, jabs allowed. Chaos, on purpose."),
    Mode.FREE_FLOOR: ("messages-square", "Whoever is provoked speaks; bursts of up to three."),
    Mode.TOWN_HALL: ("landmark", "One main speaker at a time; hands set the order."),
    Mode.MONTAIGNE: (
        "feather",
        "Frank, in good faith, and self-governing. A good hunt, not a verdict.",
    ),
    Mode.CHAIR_LED: ("armchair", "Strictly one at a time, in your order."),
}
STATES: Mapping[SalonState, tuple[str, str]] = {
    SalonState.RUNNING: ("Running", ""),
    SalonState.RUNNING_UNATTENDED: ("Running, Chair away", ""),
    SalonState.PAUSED: ("Paused", "pause"),
    SalonState.CLOSED: ("Closed", "door-closed"),
    SalonState.ARCHIVED: ("Archived", "archive"),
}


def _salons(request: Request) -> SalonService:
    service: SalonService = request.app.state.parts.salons
    return service


def _agents(request: Request) -> AgentService:
    service: AgentService = request.app.state.parts.agents
    return service


def _shared() -> dict[str, Any]:
    """What every salon template reads: the modes' names and lines, the states' words."""
    return {
        "nav": "salons",
        "mode_names": MODE_NAMES,
        "mode_lines": MODE_LINES,
        "states": STATES,
        "running_states": (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED),
        "SalonState": SalonState,
    }


def _overview(request: Request, open_archive: bool = False) -> dict[str, Any]:
    service = _salons(request)
    return {
        **_shared(),
        "summaries": service.overview(),
        "archived": service.archived(),
        "members": len(_agents(request).members()),
        "open_archive": open_archive,
    }


def _defaults(request: Request) -> dict[str, dict[str, str]]:
    """For Most agents and the token cap: the stored default, as the form writes it, and help."""
    entries = {entry.spec.key: entry for entry in request.app.state.parts.settings.entries()}
    found: dict[str, dict[str, str]] = {}
    for field, key in SETTING_KEYS.items():
        entry = entries[key]
        spec = entry.spec
        limits = f"{format_value(spec.minimum)} to {format_value(spec.maximum)}"
        found[field] = {
            "value": str(entry.value),
            "help": f"{limits}. Default {format_value(entry.value)}.",
            "label": entry.label,
        }
    return found


def _new_salon(
    request: Request,
    values: Mapping[str, str],
    picked: Sequence[str],
    errors: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Everything the new-salon template shows."""
    return {
        **_shared(),
        "members": _agents(request).members(),
        "values": values,
        "picked": picked,
        "errors": errors or {},
        "defaults": _defaults(request),
    }


def _salon(request: Request, salon_id: int) -> dict[str, Any]:
    return {**_shared(), "summary": _salons(request).summary(salon_id)}


def not_found(request: Request, _: SalonNotFound) -> Response:
    """A salon that is not there: a page of its own, never a stack trace."""
    context = {"message": NOT_FOUND, "nav": "salons", "back": "/salons", "back_label": "All salons"}
    return page(request, "not_found.html", context, 404)


def _refused(result: OrderResult) -> Response:
    """A move that did not happen: a warning toast, and the page stays as it is."""
    return Response(
        status_code=200, headers={**toast_header("warning", result.text), "HX-Reswap": "none"}
    )


@router.get("/salons", response_class=HTMLResponse)
def overview(request: Request) -> Response:
    return page(request, "salons.html", _overview(request))


@router.get("/salons/new", response_class=HTMLResponse)
def new_salon(request: Request) -> Response:
    defaults = _defaults(request)
    values = {
        "topic": "",
        "goal": "",
        "mode": "",
        "max_agents": defaults["max_agents"]["value"],
        "token_cap": defaults["token_cap"]["value"],
    }
    return page(request, "new_salon.html", _new_salon(request, values, []))


@router.post("/salons", response_class=HTMLResponse)
async def add_salon(request: Request) -> Response:
    form = await request.form()
    fields = {field: str(form.get(field, "")) for field in FORM_FIELDS}
    picked = [str(value) for value in form.getlist("cast")]
    result = _salons(request).add(fields, picked)
    if not result.ok or result.salon is None:
        context = _new_salon(request, fields, picked, result.errors)
        return page(
            request, "new_salon.html", context, headers=toast_header("warning", result.message)
        )
    headers = {**toast_header("ok", result.message), "HX-Push-Url": f"/salons/{result.salon.id}"}
    return page(request, "salon.html", _salon(request, result.salon.id), headers=headers)


@router.get("/salons/{salon_id}", response_class=HTMLResponse)
def salon(request: Request, salon_id: int) -> Response:
    return page(request, "salon.html", _salon(request, salon_id))


@router.put("/salons/{salon_id}/state", response_class=HTMLResponse)
async def set_state(request: Request, salon_id: int) -> Response:
    """Close a salon, archive it, or restore it: state "closed" closes or restores."""
    form = await request.form()
    service = _salons(request)
    wanted = str(form.get("state", ""))
    if wanted == SalonState.ARCHIVED.value:
        result = service.archive(salon_id)
    elif wanted == SalonState.CLOSED.value:
        archived = service.summary(salon_id).salon.state is SalonState.ARCHIVED
        result = service.restore(salon_id) if archived else service.close(salon_id)
    else:
        return Response(status_code=422)
    if not result.ok:
        return _refused(result)
    header = toast_header("ok", result.text)
    if form.get("view") == OVERVIEW:
        return page(request, "salons.html", _overview(request, open_archive=True), headers=header)
    return page(request, "salon.html", _salon(request, salon_id), headers=header)


@router.delete("/salons/{salon_id}", response_class=HTMLResponse)
def delete_salon(request: Request, salon_id: int, view: str = "") -> Response:
    result = _salons(request).delete(salon_id)
    if not result.ok:
        return _refused(result)
    headers = {**toast_header("ok", result.text), "HX-Push-Url": "/salons"}
    context = _overview(request, open_archive=view == OVERVIEW)
    return page(request, "salons.html", context, headers=headers)
