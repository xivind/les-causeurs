"""The control script's secret handling, run as a subprocess against temporary .env files."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRETS = {
    "CAUSEURS_PASSWORD": "pw",
    "CAUSEURS_SESSION_SECRET": "ss",
    "CAUSEURS_MODEL_API_KEY": "mk",
}


def run_env(tmp_path: Path, env_lines: list[str]) -> subprocess.CompletedProcess[str]:
    """Write a .env and run `causeurs.sh print-env`, which loads settings and secrets."""
    env_file = tmp_path / ".env"
    env_file.write_text("\n".join(env_lines) + "\n")
    clean_env = {"PATH": os.environ["PATH"], "CAUSEURS_ENV_FILE": str(env_file)}
    return subprocess.run(
        [str(ROOT / "causeurs.sh"), "print-env"],
        capture_output=True,
        text=True,
        env=clean_env,
        check=False,
    )


def secret_lines(**overrides: str) -> list[str]:
    return [f"{name}={overrides.get(name, value)}" for name, value in SECRETS.items()]


def test_loads_secrets_from_env_and_prints_names_only(tmp_path: Path) -> None:
    result = run_env(tmp_path, ["SECRETS_SOURCE=env", *secret_lines()])

    assert result.returncode == 0, result.stderr
    assert "CAUSEURS_MODEL_API_KEY set" in result.stdout
    assert "mk" not in result.stdout


def test_print_env_lists_only_the_known_secrets(tmp_path: Path) -> None:
    result = run_env(tmp_path, ["SECRETS_SOURCE=env", *secret_lines()])

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "CAUSEURS_PASSWORD set",
        "CAUSEURS_SESSION_SECRET set",
        "CAUSEURS_MODEL_API_KEY set",
    ]


def test_refuses_a_missing_secret(tmp_path: Path) -> None:
    result = run_env(tmp_path, ["SECRETS_SOURCE=env", *secret_lines(CAUSEURS_PASSWORD="")])

    assert result.returncode == 3
    assert "CAUSEURS_PASSWORD" in result.stderr


def test_refuses_a_missing_env_file(tmp_path: Path) -> None:
    clean_env = {"PATH": os.environ["PATH"], "CAUSEURS_ENV_FILE": str(tmp_path / "nope")}
    result = subprocess.run(
        [str(ROOT / "causeurs.sh"), "print-env"],
        capture_output=True,
        text=True,
        env=clean_env,
        check=False,
    )

    assert result.returncode == 2
    assert ".env.example" in result.stderr


def test_env_file_is_read_as_data_not_run_as_code(tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    result = run_env(tmp_path, [f"touch {marker}", *secret_lines()])

    assert result.returncode == 2
    assert not marker.exists()


def test_loads_secrets_from_a_command(tmp_path: Path) -> None:
    command = tmp_path / "fetch-secrets.sh"
    body = "".join(f"echo {name}={value}\n" for name, value in SECRETS.items())
    command.write_text("#!/bin/sh\n" + body)
    command.chmod(0o700)

    result = run_env(tmp_path, ["SECRETS_SOURCE=command", f"SECRETS_COMMAND={command}"])

    assert result.returncode == 0, result.stderr
    assert "CAUSEURS_MODEL_API_KEY set" in result.stdout


def test_command_may_not_set_other_variables(tmp_path: Path) -> None:
    command = tmp_path / "fetch-secrets.sh"
    body = "".join(f"echo {name}={value}\n" for name, value in SECRETS.items())
    command.write_text("#!/bin/sh\n" + body + "echo PATH=/evil\n")
    command.chmod(0o700)

    result = run_env(tmp_path, ["SECRETS_SOURCE=command", f"SECRETS_COMMAND={command}"])

    assert result.returncode == 3
    assert "PATH" in result.stderr


def test_refuses_an_unknown_secrets_source(tmp_path: Path) -> None:
    result = run_env(tmp_path, ["SECRETS_SOURCE=vault", *secret_lines()])

    assert result.returncode == 2
    assert "SECRETS_SOURCE" in result.stderr


def test_an_open_page_does_not_keep_the_app_from_stopping() -> None:
    script = (ROOT / "causeurs.sh").read_text()
    dockerfile = (ROOT / "Dockerfile").read_text()

    assert "--timeout-graceful-shutdown 3" in script
    assert '"--timeout-graceful-shutdown", "3"' in dockerfile


def test_usage_lists_every_command() -> None:
    result = subprocess.run(
        [str(ROOT / "causeurs.sh")],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )

    assert result.returncode == 1
    for command in (
        "check",
        "dev",
        "simulate",
        "demo",
        "up",
        "down",
        "logs",
        "summary",
        "print-env",
    ):
        assert f"#   {command} " in result.stderr
