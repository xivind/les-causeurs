"""The web app: create_app() builds the FastAPI app; start-up opens the database and the parts."""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from fastapi import FastAPI

from causeurs.wiring import build


def create_app(env: Mapping[str, str] | None = None) -> FastAPI:
    """Build the app; its start-up builds the parts from the environment once."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.parts = build(os.environ if env is None else env)
        yield

    app = FastAPI(title="Les Causeurs", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
