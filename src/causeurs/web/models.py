"""Testing a model from the page it is picked on: one real call, on a press of its button."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from causeurs.services.model_check import CheckResult
from causeurs.web.access import model_check
from causeurs.web.render import page

router = APIRouter()


def _said(request: Request, result: CheckResult) -> Response:
    return page(request, "_model_said.html", {"result": result})


@router.post("/model-tests/agent", response_class=HTMLResponse)
async def test_agent(request: Request) -> Response:
    """The fields come from the page: a new agent is not stored yet."""
    form = await request.form()
    fields = {name: str(value) for name, value in form.items()}
    return _said(request, await model_check(request).agent(fields))


@router.post("/model-tests/guard", response_class=HTMLResponse)
async def test_guard(request: Request) -> Response:
    return _said(request, await model_check(request).guard())


@router.post("/model-tests/rapporteur", response_class=HTMLResponse)
async def test_rapporteur(request: Request) -> Response:
    return _said(request, await model_check(request).rapporteur())
