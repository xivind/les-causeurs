"""The settings service: save, reset and list every setting."""

import random

from factories import T0
from fakes import FakeClock, FakeModelClient, is_listen_request

from causeurs.catalog.specs import CATALOG
from causeurs.engine import EngineOptions
from causeurs.engine.orders import OrderResult
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import Mode
from causeurs.services.settings import SettingsService
from causeurs.store.settings import overrides, set_override
from causeurs.wiring import Parts, build_in_memory


def the_parts() -> Parts:
    return build_in_memory(FakeModelClient(), FakeClock(), random.Random(0))


def test_save_stores_an_override() -> None:
    parts = the_parts()

    assert parts.settings.save("mode.free_floor.mention_bonus", "8") == OrderResult(
        True, "Free floor: Mention is now 8."
    )
    assert parts.settings.tuning().presets[Mode.FREE_FLOOR].director.mention_bonus == 8.0
    assert overrides() == {"mode.free_floor.mention_bonus": 8.0}


def test_toasts_use_words() -> None:
    parts = the_parts()

    parts.settings.save("guard.model", "gpt-oss-120b")
    assert parts.settings.reset("guard.model") == OrderResult(
        True, "Guard model is back to its default, each agent's own model."
    )
    parts.settings.save("agent.reasoning_effort", "low")
    assert parts.settings.reset("agent.reasoning_effort") == OrderResult(
        True, "Reasoning effort is back to its default, model default."
    )


def test_saving_the_default_removes_the_override() -> None:
    parts = the_parts()
    parts.settings.save("mode.free_floor.mention_bonus", "8")

    assert parts.settings.save("mode.free_floor.mention_bonus", "6") == OrderResult(
        True, "Free floor: Mention is back to its default, 6."
    )
    assert overrides() == {}


def test_an_override_equal_to_the_default_is_not_changed() -> None:
    parts = the_parts()
    set_override("mode.free_floor.mention_bonus", 6.0, T0)

    entry = next(
        entry
        for entry in parts.settings.entries()
        if entry.spec.key == "mode.free_floor.mention_bonus"
    )

    assert entry.value == 6.0
    assert entry.overridden is False


def test_a_refused_value_stores_nothing() -> None:
    parts = the_parts()

    assert parts.settings.save("mode.free_floor.mention_bonus", "51") == OrderResult(
        False, "Free floor: Mention must be from 0 to 50."
    )
    assert overrides() == {}


def test_the_interjection_cooldown_can_be_changed() -> None:
    parts = the_parts()

    assert parts.settings.save("mode.free_floor.interjection_cooldown", "3") == OrderResult(
        True, "Free floor: Interjection cooldown is now 3."
    )
    assert parts.settings.save("mode.free_floor.interjection_cooldown", "51") == OrderResult(
        False, "Free floor: Interjection cooldown must be from 0 to 50."
    )


def test_the_ceiling_can_be_changed() -> None:
    parts = the_parts()

    assert parts.settings.save("mode.free_floor.glasl_ceiling", "5") == OrderResult(
        True, "Free floor: Glasl ceiling is now 5."
    )
    assert parts.settings.save("mode.free_floor.glasl_ceiling", "7") == OrderResult(
        False, "Free floor: Glasl ceiling must be from 1 to 6."
    )


def test_read_only_is_refused() -> None:
    parts = the_parts()

    assert parts.settings.save("engagement.smoothing", "0.9") == OrderResult(
        False, "Smoothing is read-only."
    )
    assert parts.settings.reset("engagement.smoothing") == OrderResult(
        False, "Smoothing is read-only."
    )


def test_reset_goes_back_to_the_default() -> None:
    parts = the_parts()
    parts.settings.save("mode.free_floor.mention_bonus", "8")

    assert parts.settings.reset("mode.free_floor.mention_bonus") == OrderResult(
        True, "Free floor: Mention is back to its default, 6."
    )
    assert overrides() == {}


def test_a_guardrail_can_be_switched_off() -> None:
    parts = the_parts()

    assert parts.settings.save("guard.hate", "off") == OrderResult(
        True, "Guardrail: hate is now off."
    )
    assert parts.settings.tuning().guard.hate is False
    assert parts.settings.reset("guard.hate") == OrderResult(
        True, "Guardrail: hate is back to its default, on."
    )


def test_entries() -> None:
    parts = the_parts()
    parts.settings.save("mode.babylon.burst_max", "5")

    entries = parts.settings.entries()

    assert [entry.spec for entry in entries] == list(CATALOG)
    burst = next(entry for entry in entries if entry.spec.key == "mode.babylon.burst_max")
    assert burst.value == 5
    assert burst.overridden is True
    assert burst.label == "Babylon: Most in a burst"
    assert burst.explanation == "The most agents who speak in one beat."
    smoothing = next(entry for entry in entries if entry.spec.key == "engagement.smoothing")
    assert smoothing.spec.editable is False
    assert smoothing.value == 0.3
    assert smoothing.overridden is False


class SavingClient(FakeModelClient):
    """Saves a setting through the service at its first speaking call, as the Chair would."""

    def __init__(self) -> None:
        super().__init__()
        self.settings: SettingsService | None = None
        self.saved = False

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if not self.saved and not is_listen_request(request) and self.settings is not None:
            self.saved = True
            self.settings.save("prompt.listen_max_tokens", "600")
        return result


def two_agents(parts: Parts) -> list[int]:
    return [
        parts.agents.create("Sally Fisher", "m").id,
        parts.agents.create("Tom Berg", "m").id,
    ]


async def test_a_saved_setting_reaches_the_next_start() -> None:
    client = FakeModelClient()
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    agent_ids = two_agents(parts)
    parts.settings.save("prompt.listen_max_tokens", "600")
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, agent_ids)

    await parts.salons.start(salon.id, max_beats=2)
    await parts.salons.wait()

    assert client.listen_requests
    assert {request.max_tokens for request in client.listen_requests} == {2600}


async def test_a_saved_setting_reaches_a_running_salon() -> None:
    client = SavingClient()
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    client.settings = parts.settings
    agent_ids = two_agents(parts)
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, agent_ids)

    await parts.salons.start(salon.id, max_beats=2)
    await parts.salons.wait()

    assert client.listen_requests
    assert {request.max_tokens for request in client.listen_requests} == {2600}


async def test_fixed_options_stay_fixed() -> None:
    client = FakeModelClient()
    parts = build_in_memory(client, FakeClock(), random.Random(0), EngineOptions())
    agent_ids = two_agents(parts)
    parts.settings.save("prompt.listen_max_tokens", "600")
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, agent_ids)

    await parts.salons.start(salon.id, max_beats=2)
    await parts.salons.wait()

    assert client.listen_requests
    assert {request.max_tokens for request in client.listen_requests} == {2400}
