"""Settings from the environment."""

from pathlib import Path

import pytest

from causeurs.settings import SettingsError, data_dir_from, load_settings

ENV = {
    "CAUSEURS_MODEL_BASE_URL": "http://gateway:4000/v1",
    "CAUSEURS_MODEL_API_KEY": "key",
}


def test_reads_the_model_endpoint() -> None:
    settings = load_settings(ENV)

    assert settings.model_base_url == "http://gateway:4000/v1"
    assert settings.model_api_key == "key"


def test_data_dir_defaults_to_data() -> None:
    assert load_settings(ENV).data_dir == Path("data")


def test_data_dir_comes_from_the_environment() -> None:
    settings = load_settings({**ENV, "CAUSEURS_DATA_DIR": "/srv/causeurs"})

    assert settings.data_dir == Path("/srv/causeurs")


def test_data_dir_from_defaults_to_data() -> None:
    assert data_dir_from({}) == Path("data")
    assert data_dir_from({"CAUSEURS_DATA_DIR": ""}) == Path("data")
    assert data_dir_from({"CAUSEURS_DATA_DIR": "/x"}) == Path("/x")


@pytest.mark.parametrize("name", ["CAUSEURS_MODEL_BASE_URL", "CAUSEURS_MODEL_API_KEY"])
def test_a_missing_value_fails_loudly(name: str) -> None:
    with pytest.raises(SettingsError, match=f"{name} is not set"):
        load_settings({**ENV, name: ""})
