"""Settings from the environment, and the defaults that phase 2 moves into the database."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

CALL_CEILING = 3
AGENT_TOKEN_CAP = 100_000
SALON_TOKEN_CAP = 500_000
MODEL_TIMEOUT_SECONDS = 90.0
BEAT_REST_SECONDS = 2.0
AGENT_TEMPERATURE = 0.8
AGENT_MAX_TOKENS = 300


class SettingsError(Exception):
    """A required setting is missing or empty."""


@dataclass(frozen=True)
class Settings:
    """The settings the app reads from the environment."""

    data_dir: Path
    model_base_url: str
    model_api_key: str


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
    return Settings(
        data_dir=data_dir_from(env),
        model_base_url=base_url,
        model_api_key=api_key,
    )
