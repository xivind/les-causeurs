"""The web application: create_app() builds the FastAPI app (run with uvicorn --factory)."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="Les Causeurs")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
