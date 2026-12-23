"""The web app: create_app() builds the FastAPI app; start-up opens the database and the parts."""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from causeurs.services.agents import AgentNotFound
from causeurs.services.salons import SalonNotFound
from causeurs.web import agents, dashboard, live, models, salons, session, settings
from causeurs.web.render import STATIC
from causeurs.wiring import Parts, build


class CurrentFiles(StaticFiles):
    """The static files; a browser asks each time whether its copy is still current, so an
    updated page never runs with the script or the styles from before the update."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(env: Mapping[str, str] | None = None, parts: Parts | None = None) -> FastAPI:
    """Build the app; its start-up builds the parts from the environment once, or uses parts."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.parts = parts or build(os.environ if env is None else env)
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", CurrentFiles(directory=STATIC), name="static")
    app.add_exception_handler(session.SignInRequired, session.refused)  # type: ignore[arg-type]  # Starlette types handlers loosely
    app.add_exception_handler(AgentNotFound, agents.not_found)  # type: ignore[arg-type]  # Starlette types handlers loosely
    app.add_exception_handler(SalonNotFound, salons.not_found)  # type: ignore[arg-type]  # Starlette types handlers loosely
    app.add_exception_handler(settings.SettingsNotFound, settings.not_found)  # type: ignore[arg-type]  # Starlette types handlers loosely

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/favicon.svg")
    def favicon() -> FileResponse:
        return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")

    @app.get("/apple-touch-icon.png")
    def touch_icon() -> FileResponse:
        return FileResponse(STATIC / "apple-touch-icon.png", media_type="image/png")

    app.include_router(session.router)
    gated = APIRouter(dependencies=[Depends(session.require_session)])
    gated.include_router(salons.router)
    gated.include_router(live.router)
    gated.include_router(dashboard.router)
    gated.include_router(agents.router)
    gated.include_router(settings.router)
    gated.include_router(models.router)
    app.include_router(gated)
    return app
