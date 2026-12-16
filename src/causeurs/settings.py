"""Settings from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class SettingsError(Exception):
    """A required setting is missing or empty."""


SESSION_SECRET_MIN_CHARS = 32


@dataclass(frozen=True)
class Settings:
    """The settings the app reads from the environment."""

    data_dir: Path
    model_base_url: str
    model_api_key: str
    password: str
    session_secret: str


def data_dir_from(env: Mapping[str, str]) -> Path:
    """The data folder from the environment; "data" when it is unset or empty."""
    value = env.get("CAUSEURS_DATA_DIR", "")
    return Path(value) if value else Path("data")


def load_settings(env: Mapping[str, str]) -> Settings:
    """Read the settings from the environment, failing loudly when one is missing."""
    base_url = env.get("CAUSEURS_MODEL_BASE_URL", "")
    if not base_url:
        raise SettingsError("CAUSEURS_MODEL_BASE_URL is not set")
    api_key = env.get("CAUSEURS_MODEL_API_KEY", "")
    if not api_key:
        raise SettingsError("CAUSEURS_MODEL_API_KEY is not set")
    password = env.get("CAUSEURS_PASSWORD", "")
    if not password:
        raise SettingsError("CAUSEURS_PASSWORD is not set")
    session_secret = env.get("CAUSEURS_SESSION_SECRET", "")
    if not session_secret:
        raise SettingsError("CAUSEURS_SESSION_SECRET is not set")
    if len(session_secret) < SESSION_SECRET_MIN_CHARS:
        raise SettingsError(
            f"CAUSEURS_SESSION_SECRET must be at least {SESSION_SECRET_MIN_CHARS} characters"
        )
    return Settings(
        data_dir=data_dir_from(env),
        model_base_url=base_url,
        model_api_key=api_key,
        password=password,
        session_secret=session_secret,
    )
