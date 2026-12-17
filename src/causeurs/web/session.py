"""The landing page and the session: signing in and out, and the gate in front of every page."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from causeurs.services.gate import SESSION_SECONDS, Gate
from causeurs.web.render import page

COOKIE = "causeurs_session"
HOME = "/salons"
WRONG_PASSWORD = "Wrong password."

router = APIRouter()


class SignInRequired(Exception):
    """The request has no valid session; the app sends it to the landing page."""


def _gate(request: Request) -> Gate:
    gate: Gate = request.app.state.parts.gate
    return gate


def signed_in(request: Request) -> bool:
    """Whether the request carries a valid session token."""
    return _gate(request).valid(request.cookies.get(COOKIE, ""))


def require_session(request: Request) -> None:
    """The gate: every route but the open ones depends on it."""
    if not signed_in(request):
        raise SignInRequired


def refused(request: Request, _: SignInRequired) -> Response:
    """Without a session a page goes to the landing page; htmx is told to go there."""
    if request.headers.get("HX-Request") == "true":
        return Response(status_code=401, headers={"HX-Redirect": "/"})
    return RedirectResponse("/", status_code=303)


@router.get("/", response_class=HTMLResponse)
def landing(request: Request) -> Response:
    if signed_in(request):
        return RedirectResponse(HOME, status_code=303)
    return page(request, "landing.html", {"error": ""})


@router.post("/session")
def sign_in(request: Request, password: Annotated[str, Form()] = "") -> Response:
    gate = _gate(request)
    if not gate.admits(password):
        return page(request, "landing.html", {"error": WRONG_PASSWORD}, status_code=401)
    response = RedirectResponse(HOME, status_code=303)
    response.set_cookie(
        COOKIE,
        gate.issue(),
        max_age=SESSION_SECONDS,
        path="/",
        httponly=True,
        samesite="strict",
    )
    return response


@router.delete("/session", dependencies=[Depends(require_session)])
def sign_out() -> Response:
    response = Response(status_code=204, headers={"HX-Redirect": "/"})
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
    return response
