"""Testing a model from the page it is picked on: one real call, on a press of its button."""

from fastapi import APIRouter, Request
from fastapi.responses import Response

from causeurs.services.model_check import CheckResult
from causeurs.web.access import model_check
from causeurs.web.render import ToastKind, toast_header

router = APIRouter()


def _said(result: CheckResult) -> Response:
    """A toast and nothing else: one that says a model failed stays until it is closed."""
    kind: ToastKind = "ok" if result.ok else "error" if result.tested else "warning"
    return Response(status_code=204, headers=toast_header(kind, result.text))


@router.post("/model-tests/agent")
async def test_agent(request: Request) -> Response:
    """The fields come from the page: a new agent is not stored yet."""
    form = await request.form()
    fields = {name: str(value) for name, value in form.items()}
    return _said(await model_check(request).agent(fields))


@router.post("/model-tests/agent-defaults")
async def test_agent_defaults(request: Request) -> Response:
    return _said(await model_check(request).agent({}))


@router.post("/model-tests/guard")
async def test_guard(request: Request) -> Response:
    return _said(await model_check(request).guard())


@router.post("/model-tests/rapporteur")
async def test_rapporteur(request: Request) -> Response:
    return _said(await model_check(request).rapporteur())
