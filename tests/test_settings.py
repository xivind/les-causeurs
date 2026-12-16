"""Settings from the environment."""

from pathlib import Path

import pytest

from causeurs.settings import SettingsError, data_dir_from, load_settings

ENV = {
    "CAUSEURS_MODEL_BASE_URL": "http://gateway:4000/v1",
    "CAUSEURS_MODEL_API_KEY": "key",
    "CAUSEURS_PASSWORD": "open sesame",
    "CAUSEURS_SESSION_SECRET": "s" * 32,
}


def test_reads_the_model_endpoint() -> None:
    settings = load_settings(ENV)

    assert settings.model_base_url == "http://gateway:4000/v1"
    assert settings.model_api_key == "key"


def test_reads_the_password_and_the_session_secret() -> None:
    settings = load_settings(ENV)

    assert settings.password == "open sesame"
    assert settings.session_secret == "s" * 32


def test_the_session_secret_is_long_enough() -> None:
    with pytest.raises(SettingsError) as info:
        load_settings({**ENV, "CAUSEURS_SESSION_SECRET": "s" * 31})

    assert str(info.value) == "CAUSEURS_SESSION_SECRET must be at least 32 characters"
    assert load_settings({**ENV, "CAUSEURS_SESSION_SECRET": "s" * 32}).session_secret == "s" * 32


def test_data_dir_defaults_to_data() -> None:
    assert load_settings(ENV).data_dir == Path("data")


def test_data_dir_comes_from_the_environment() -> None:
    settings = load_settings({**ENV, "CAUSEURS_DATA_DIR": "/srv/causeurs"})

    assert settings.data_dir == Path("/srv/causeurs")


def test_data_dir_from_defaults_to_data() -> None:
    assert data_dir_from({}) == Path("data")
    assert data_dir_from({"CAUSEURS_DATA_DIR": ""}) == Path("data")
    assert data_dir_from({"CAUSEURS_DATA_DIR": "/x"}) == Path("/x")


@pytest.mark.parametrize(
    "name",
    [
        "CAUSEURS_MODEL_BASE_URL",
        "CAUSEURS_MODEL_API_KEY",
        "CAUSEURS_PASSWORD",
        "CAUSEURS_SESSION_SECRET",
    ],
)
def test_a_missing_value_fails_loudly(name: str) -> None:
    with pytest.raises(SettingsError, match=f"{name} is not set"):
        load_settings({**ENV, name: ""})
