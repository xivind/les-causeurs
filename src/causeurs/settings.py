"""Settings from the environment."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from causeurs.texts.errors import NOT_SET, SECRET_TOO_SHORT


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
        raise SettingsError(NOT_SET.format(name="CAUSEURS_MODEL_BASE_URL"))
    api_key = env.get("CAUSEURS_MODEL_API_KEY", "")
    if not api_key:
        raise SettingsError(NOT_SET.format(name="CAUSEURS_MODEL_API_KEY"))
    password = env.get("CAUSEURS_PASSWORD", "")
    if not password:
        raise SettingsError(NOT_SET.format(name="CAUSEURS_PASSWORD"))
    session_secret = env.get("CAUSEURS_SESSION_SECRET", "")
    if not session_secret:
        raise SettingsError(NOT_SET.format(name="CAUSEURS_SESSION_SECRET"))
    if len(session_secret) < SESSION_SECRET_MIN_CHARS:
        raise SettingsError(
            SECRET_TOO_SHORT.format(
                name="CAUSEURS_SESSION_SECRET", minimum=SESSION_SECRET_MIN_CHARS
            )
        )
    return Settings(
        data_dir=data_dir_from(env),
        model_base_url=base_url,
        model_api_key=api_key,
        password=password,
        session_secret=session_secret,
    )
