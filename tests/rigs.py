"""An engine with its fakes, for the tests that run beats. Import with
`from rigs import ...`.
"""

import random
from dataclasses import dataclass, replace
from typing import Any

from fakes import FakeClock, FakeModelClient, RecordingHub, agent_name, is_listen_request

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import Pause
from causeurs.engine.reply import RepairBudget
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import Mode
from causeurs.hub import SalonUpdate, StatusUpdate, Toast
from causeurs.modes import PRESETS
from causeurs.rules.floor import Director
from causeurs.wiring import Parts, build_in_memory


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub
    clock: FakeClock

    def toasts(self) -> list[Toast]:
        return [item for item in self.hub.published if isinstance(item, Toast)]

    def kinds(self) -> list[str]:
        return [
            item.kind
            for item in self.hub.published
            if isinstance(item, (SalonUpdate, StatusUpdate))
        ]


def rig(
    salon_id: int,
    client: FakeModelClient,
    director: Director,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return Rig(SalonEngine(salon_id, deps, options), hub, clock)


def with_director(mode: Mode = Mode.FREE_FLOOR, **changes: Any) -> EngineOptions:
    """The shipped presets, with one mode's Director settings replaced."""
    preset = PRESETS[mode]
    return EngineOptions(
        presets={**PRESETS, mode: replace(preset, director=replace(preset.director, **changes))}
    )


class PausingSpeakingClient(FakeModelClient):
    """Pauses the salon through the engine before one named agent's speaking reply returns."""

    engine: SalonEngine | None = None
    pause_on: str = ""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not is_listen_request(request) and agent_name(request) == self.pause_on:
            assert self.engine is not None
            self.engine.apply(Pause())
        return await super().chat(request)


def the_parts() -> Parts:
    return build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))


NO_CAP = RepairBudget(lambda amount: True, lambda amount: None)
