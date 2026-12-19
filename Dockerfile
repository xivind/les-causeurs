FROM python:3.11.18-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY config ./config
RUN uv sync --frozen --no-dev

# The named volume takes this folder's owner when it is first created.
RUN useradd --create-home --uid 1000 causeurs && mkdir -p /app/data && chown causeurs /app/data
USER causeurs

EXPOSE 8000

# Exactly one worker: the engine lives in this process (see CLAUDE.md).
CMD ["/app/.venv/bin/uvicorn", "causeurs.web.app:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", "--workers", "1", \
     "--timeout-graceful-shutdown", "3", \
     "--log-config", "config/uvicorn_log_config.ini"]
