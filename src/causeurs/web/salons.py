"""The salons' screens: the overview with the archive bar, the new salon, and the salon page with
the Chair's moves."""

from collections.abc import Collection, Mapping, Sequence
from hashlib import sha256
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from causeurs.catalog.values import format_value
from causeurs.engine.orders import (
    GiveFloor,
    Invite,
    Leave,
    OrderResult,
    Pause,
    Post,
    React,
    Return,
    SetGoal,
    SetMode,
    SetTopic,
    Snooze,
    Wake,
)
from causeurs.facts.enums import RUNNING_STATES, Limit, Mode, SalonState
from causeurs.services.salons import SalonNotFound, SalonService
from causeurs.texts.prompt import MODE_NAMES
from causeurs.texts.salon import ALL_SALONS, LENGTH_HELP, MODE_LINES, NO_SALON, STATE_NAMES
from causeurs.texts.settings import LIMITS_AND_DEFAULT
from causeurs.texts.toasts import DONE_TITLE
from causeurs.web.access import agent_service, salon_service, settings_service
from causeurs.web.live import (
    EVERY_PART,
    LIMIT_KEYS,
    MODE_ICONS,
    SEATS,
    STATE,
    STATE_ICONS,
    TOKENS,
    limits,
    parts_of,
    salon_context,
)
from causeurs.web.render import fragment, page, toast_header

router = APIRouter()

FORM_FIELDS = ("topic", "goal", "mode", *LIMIT_KEYS)
YES, NO = "yes", "no"
OVERVIEW = "overview"


def _shared() -> dict[str, Any]:
    """What every salon template reads: the modes' names, lines and icons, the states'
    names and icons."""
    return {
        "nav": "salons",
        "mode_names": MODE_NAMES,
        "mode_lines": MODE_LINES,
        "mode_icons": MODE_ICONS,
        "state_names": STATE_NAMES,
        "state_icons": STATE_ICONS,
        "running_states": RUNNING_STATES,
        "SalonState": SalonState,
    }


def _tiles(request: Request) -> tuple[str, dict[str, Any]]:
    """What changes on the overview's tiles, drawn, and what the element that asks for it again
    shows: the salons, and a fingerprint of the tiles as they are now."""
    context = {**_shared(), "summaries": salon_service(request).overview()}
    drawn = fragment("_tiles.html", context)
    return drawn, {**context, "seen": sha256(drawn.encode()).hexdigest()[:16]}


def _overview(request: Request, open_archive: bool = False) -> dict[str, Any]:
    service = salon_service(request)
    _, tiles = _tiles(request)
    return {
        **tiles,
        "archived": service.archived(),
        "members": len(agent_service(request).members()),
        "open_archive": open_archive,
    }


def _defaults(request: Request) -> dict[str, dict[str, str]]:
    """For each limit a salon has: the stored default as the form writes it, and help."""
    entries = {entry.spec.key: entry for entry in settings_service(request).entries()}
    found: dict[str, dict[str, str]] = {}
    for field, key in LIMIT_KEYS.items():
        entry = entries[key]
        bounds = LIMITS_AND_DEFAULT.format(limits=limits(key), default=format_value(entry.value))
        found[field] = {
            "value": str(entry.value),
            "help": f"{LENGTH_HELP.get(field, '')} {bounds}".strip(),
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
        "members": agent_service(request).members(),
        "values": values,
        "picked": picked,
        "errors": errors or {},
        "defaults": _defaults(request),
    }


def _salon(request: Request, salon_id: int) -> dict[str, Any]:
    return {"nav": "salons", **salon_context(salon_service(request).view(salon_id))}


def not_found(request: Request, _: SalonNotFound) -> Response:
    """A salon that is not there: a page of its own, never a stack trace."""
    context = {"message": NO_SALON, "nav": "salons", "back": "/salons", "back_label": ALL_SALONS}
    return page(request, "not_found.html", context, 404)


def _refused(result: OrderResult) -> Response:
    """A move that did not happen: a warning toast, and the page stays as it is."""
    return Response(
        status_code=200, headers={**toast_header("warning", result.text), "HX-Reswap": "none"}
    )


@router.get("/salons", response_class=HTMLResponse)
def overview(request: Request) -> Response:
    return page(request, "salons.html", _overview(request))


@router.get("/salons/tiles", response_class=HTMLResponse)
def tiles(request: Request, seen: str = "") -> Response:
    """The tiles' changing parts, or nothing when the page already shows them: a browser that is
    sent them every few seconds is slow to clear away what it has parsed."""
    drawn, context = _tiles(request)
    if seen == context["seen"]:
        return Response(status_code=204)
    return HTMLResponse(drawn + fragment("_tiles_poll.html", context))


@router.get("/salons/new", response_class=HTMLResponse)
def new_salon(request: Request) -> Response:
    limits_now = {field: default["value"] for field, default in _defaults(request).items()}
    values = {"topic": "", "goal": "", "mode": "", **limits_now}
    return page(request, "new_salon.html", _new_salon(request, values, []))


@router.post("/salons", response_class=HTMLResponse)
async def add_salon(request: Request) -> Response:
    form = await request.form()
    fields = {field: str(form.get(field, "")) for field in FORM_FIELDS}
    picked = [str(value) for value in form.getlist("cast")]
    result = salon_service(request).add(fields, picked)
    if not result.ok or result.salon is None:
        context = _new_salon(request, fields, picked, result.errors)
        return page(
            request, "new_salon.html", context, headers=toast_header("warning", result.message)
        )
    headers = {**toast_header("ok", result.message), "HX-Push-Url": f"/salons/{result.salon.id}"}
    return page(request, "salon.html", _salon(request, result.salon.id), headers=headers)


@router.get("/salons/{salon_id}", response_class=HTMLResponse)
async def salon(request: Request, salon_id: int) -> Response:
    """The salon page. It runs on the engine's event loop, so no event lands between reading the
    last number and reading the messages."""
    return page(request, "salon.html", _salon(request, salon_id))


async def _move(service: SalonService, salon_id: int, wanted: SalonState) -> OrderResult:
    """Bring the salon to the wanted state: running starts, resumes or returns; closed closes or
    restores."""
    current = service.summary(salon_id).salon.state
    if wanted is SalonState.RUNNING:
        if current is SalonState.RUNNING_UNATTENDED:
            return service.send(salon_id, Return())
        return await service.start(salon_id)
    if wanted in (SalonState.RUNNING_UNATTENDED, SalonState.PAUSED):
        return service.send(salon_id, Pause() if wanted is SalonState.PAUSED else Leave())
    if wanted is SalonState.ARCHIVED:
        return service.archive(salon_id)
    if current is SalonState.ARCHIVED:
        return service.restore(salon_id)
    return service.close(salon_id)


def _parts(
    request: Request, salon_id: int, parts: Collection[str], result: OrderResult
) -> Response:
    """The salon page's changed parts, each drawn in its place, and a toast that says what
    happened."""
    body = parts_of(salon_service(request).view(salon_id), parts)
    return HTMLResponse(body, headers=_said(result))


def _said(result: OrderResult) -> dict[str, str]:
    """The toast of an order that took effect: a warning when it deserves one, still done."""
    if result.warning:
        return toast_header("warning", result.text, title=DONE_TITLE)
    return toast_header("ok", result.text)


@router.put("/salons/{salon_id}/state", response_class=HTMLResponse)
async def set_state(request: Request, salon_id: int) -> Response:
    """Every move that changes the salon's state, from the salon page or the overview's archive."""
    form = await request.form()
    try:
        wanted = SalonState(str(form.get("state", "")))
    except ValueError:
        return Response(status_code=422)
    result = await _move(salon_service(request), salon_id, wanted)
    if not result.ok:
        return _refused(result)
    if form.get("view") == OVERVIEW:
        header = toast_header("ok", result.text)
        return page(request, "salons.html", _overview(request, open_archive=True), headers=header)
    return _parts(request, salon_id, EVERY_PART, result)


@router.put("/salons/{salon_id}/floor", response_class=HTMLResponse)
async def give_floor(request: Request, salon_id: int) -> Response:
    """Give an agent of the salon the floor."""
    agent_id = str((await request.form()).get("agent_id", ""))
    if not agent_id.isdecimal():
        return Response(status_code=422)
    result = salon_service(request).send(salon_id, GiveFloor(int(agent_id)))
    return _parts(request, salon_id, (SEATS,), result) if result.ok else _refused(result)


@router.post("/salons/{salon_id}/messages")
async def post_message(request: Request, salon_id: int) -> Response:
    """The Chair speaks. The message shows itself in the conversation, so it has no toast."""
    form = await request.form()
    quote = str(form.get("quote", ""))
    if quote and not quote.isdecimal():
        return Response(status_code=422)
    order = Post(str(form.get("text", "")), int(quote) if quote else None)
    result = salon_service(request).send(salon_id, order)
    return Response(status_code=204) if result.ok else _refused(result)


@router.post("/salons/{salon_id}/messages/{seq}/reactions")
async def react(request: Request, salon_id: int, seq: int) -> Response:
    """The Chair reacts. The reaction shows itself under the message, so it has no toast."""
    emoji = str((await request.form()).get("emoji", ""))
    result = salon_service(request).send(salon_id, React(seq, emoji))
    return Response(status_code=204) if result.ok else _refused(result)


def _change(service: SalonService, salon_id: int, name: str, value: str) -> OrderResult | None:
    """Change one setting of the salon; None when there is no such setting or mode."""
    if name in LIMIT_KEYS:
        return service.set_limit(salon_id, Limit(name), value)
    match name:
        case "topic":
            return service.send(salon_id, SetTopic(value))
        case "goal":
            return service.send(salon_id, SetGoal(value))
        case "mode" if value in {mode.value for mode in Mode}:
            return service.send(salon_id, SetMode(Mode(value)))
    return None


@router.put("/salons/{salon_id}/settings/{name}", response_class=HTMLResponse)
async def change_setting(request: Request, salon_id: int, name: str) -> Response:
    """Save one field of the Salon settings. The answer is the field as it stands, with what was
    typed and why it was refused, or with the other parts of the page that the change touches."""
    value = " ".join(str((await request.form()).get("value", "")).split())
    service = salon_service(request)
    result = _change(service, salon_id, name, value)
    if result is None:
        return Response(status_code=422)
    view = service.view(salon_id)
    if result.ok:
        body = parts_of(view, (STATE, TOKENS, SEATS), field=name)
        return HTMLResponse(body, headers=_said(result))
    body = parts_of(view, (), field=name, typed=value, refusal=result.text)
    return HTMLResponse(body, headers=toast_header("warning", result.text))


@router.get("/salons/{salon_id}/cast", response_class=HTMLResponse)
async def invitable(request: Request, salon_id: int) -> Response:
    """Whom the Chair may invite, for the menu beside the Side bar's heading."""
    service = salon_service(request)
    agents = service.invitable(salon_id)
    context = {**salon_context(service.view(salon_id)), "invitable": agents}
    return page(request, "_salon_invite.html", context)


@router.post("/salons/{salon_id}/cast", response_class=HTMLResponse)
async def invite(request: Request, salon_id: int) -> Response:
    agent_id = str((await request.form()).get("agent_id", ""))
    if not agent_id.isdecimal():
        return Response(status_code=422)
    result = salon_service(request).send(salon_id, Invite(int(agent_id)))
    return _parts(request, salon_id, EVERY_PART, result) if result.ok else _refused(result)


@router.put("/salons/{salon_id}/cast/{agent_id}", response_class=HTMLResponse)
async def snooze(request: Request, salon_id: int, agent_id: int) -> Response:
    """Snooze an agent of the salon, or wake it."""
    snoozed = str((await request.form()).get("snoozed", ""))
    if snoozed not in (YES, NO):
        return Response(status_code=422)
    order = Snooze(agent_id) if snoozed == YES else Wake(agent_id)
    result = salon_service(request).send(salon_id, order)
    return _parts(request, salon_id, EVERY_PART, result) if result.ok else _refused(result)


@router.delete("/salons/{salon_id}", response_class=HTMLResponse)
def delete_salon(request: Request, salon_id: int, view: str = "") -> Response:
    result = salon_service(request).delete(salon_id)
    if not result.ok:
        return _refused(result)
    headers = {**toast_header("ok", result.text), "HX-Push-Url": "/salons"}
    context = _overview(request, open_archive=view == OVERVIEW)
    return page(request, "salons.html", context, headers=headers)
