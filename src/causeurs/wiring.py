"""The composition root: builds the store, the model client, the hub, the clock and the services."""

import random
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from causeurs.clock import Clock, SystemClock
from causeurs.engine import EngineOptions
from causeurs.hub import Hub
from causeurs.llm.client import ModelClient, OpenAIModelClient
from causeurs.llm.simulated import ListenerOptions, SimulatedModelClient, SpeakerOptions
from causeurs.rules.floor import RulesDirector
from causeurs.services.agents import AgentService
from causeurs.services.backup import BackupError, write_backup
from causeurs.services.diagnosis import SalonDiagnoser
from causeurs.services.gate import Gate
from causeurs.services.model_check import ModelCheck
from causeurs.services.salons import SalonService
from causeurs.services.settings import SettingsService
from causeurs.services.summary_trial import SummaryTrial
from causeurs.settings import SettingsError, data_dir_from, load_settings
from causeurs.store import init_db, open_database
from causeurs.store.db import database
from causeurs.store.migrations import MigrationError

__all__ = [
    "ListenerOptions",
    "Parts",
    "SimulatedModelClient",
    "SpeakerOptions",
    "SystemClock",
    "WiringError",
    "build",
    "build_in_memory",
    "data_dir",
    "salon_diagnoser",
    "summary_trial",
]

IN_MEMORY_SECRET = "in-memory-session-secret"


@dataclass(frozen=True)
class Parts:
    """What the app is handed at start-up: the hub, the services and the gate."""

    hub: Hub
    agents: AgentService
    salons: SalonService
    settings: SettingsService
    gate: Gate
    models: ModelCheck


class WiringError(Exception):
    """Start-up could not build the parts: a setting is missing or the database was refused."""


def data_dir(env: Mapping[str, str]) -> Path:
    """The data folder, for the commands; presentation may import this, not settings."""
    return data_dir_from(env)


def build(env: Mapping[str, str], in_memory: bool = False) -> Parts:
    """Build the parts from the environment, pausing any salon left running."""
    clock = SystemClock()
    try:
        settings = load_settings(env)
        if in_memory:
            init_db(":memory:", clock.now())
        else:
            open_database(settings.data_dir, clock.now())
    except (SettingsError, MigrationError) as error:
        raise WiringError(str(error)) from error
    hub = Hub()
    client = OpenAIModelClient(settings.model_base_url, settings.model_api_key)
    salons = SalonService(hub, clock, client, RulesDirector(random.Random()))
    agents = AgentService(clock, client, random.Random(), salons)
    salons.pause_running_salons()
    gate = Gate(settings.password, settings.session_secret, clock)
    return Parts(
        hub, agents, salons, SettingsService(clock, salons), gate, ModelCheck(client, clock)
    )


@contextmanager
def summary_trial(env: Mapping[str, str]) -> Iterator[SummaryTrial]:
    """The Rapporteur on its own, over a copy of the database: the app may be running, and
    building its parts again would pause its salon."""
    clock = SystemClock()
    try:
        settings = load_settings(env)
    except SettingsError as error:
        raise WiringError(str(error)) from error
    with _database_copy(settings.data_dir, clock):
        client = OpenAIModelClient(settings.model_base_url, settings.model_api_key)
        yield SummaryTrial(client, clock)


@contextmanager
def salon_diagnoser(env: Mapping[str, str]) -> Iterator[SalonDiagnoser]:
    """What reads how a salon went, over a copy of the database; it needs no secret."""
    clock = SystemClock()
    with _database_copy(data_dir(env), clock):
        yield SalonDiagnoser(clock)


@contextmanager
def _database_copy(folder: Path, clock: Clock) -> Iterator[None]:
    """Open a copy of the folder's database for as long as it is needed, then throw it away."""
    with TemporaryDirectory() as temporary:
        path = Path(temporary) / "causeurs.db"
        try:
            with path.open("wb") as copy:
                write_backup(folder, copy)
            init_db(path, clock.now())
        except (BackupError, MigrationError) as error:
            raise WiringError(str(error)) from error
        try:
            yield
        finally:
            database.close()


def build_in_memory(
    client: ModelClient,
    clock: Clock,
    rng: random.Random,
    options: EngineOptions | None = None,
    password: str = "password",
) -> Parts:
    """Build the parts over an in-memory database, with no settings and the given fakes."""
    init_db(":memory:", clock.now())
    hub = Hub()
    salons = SalonService(hub, clock, client, RulesDirector(rng), options)
    agents = AgentService(clock, client, rng, salons)
    gate = Gate(password, IN_MEMORY_SECRET, clock)
    return Parts(
        hub, agents, salons, SettingsService(clock, salons), gate, ModelCheck(client, clock)
    )
