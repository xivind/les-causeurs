"""The settings service: save, reset and list every setting."""

import random

import pytest
from factories import T0
from fakes import FakeClock, FakeModelClient, is_guard_request, is_listen_request

from causeurs.catalog.confirm import Confirmation, confirmation_for
from causeurs.catalog.specs import CATALOG
from causeurs.engine import EngineOptions
from causeurs.engine.orders import OrderResult
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import GuardCategory, Mode
from causeurs.services.settings import SettingsService
from causeurs.store.settings import overrides, set_override
from causeurs.texts.prompt import CEILING_LINES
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

    assert parts.settings.save("guard.hate", "off", confirmed=True) == OrderResult(
        True, "Guardrail: hate is now off."
    )
    assert parts.settings.tuning().guard.hate is False
    assert parts.settings.reset("guard.hate") == OrderResult(
        True, "Guardrail: hate is back to its default, on."
    )


@pytest.mark.parametrize(
    ("key", "text", "label", "asked"),
    [
        (
            "guard.private_persons",
            "off",
            "Guardrail: private persons",
            Confirmation(
                "Turn off the guardrail on private persons?",
                "Agents are no longer told this limit, and messages that break it are no longer "
                "withheld, in every salon and every mode.",
                "Turn off",
            ),
        ),
        (
            "mode.babylon.glasl_ceiling",
            "6",
            "Babylon: Glasl ceiling",
            Confirmation(
                "Raise the ceiling of Babylon to 6?",
                "At 6, agents may threaten each other in character, and the Rapporteur no longer "
                "remarks on the tone. Threats against real people are still withheld while that "
                "guardrail is on.",
                "Raise the ceiling",
            ),
        ),
    ],
)
def test_a_risky_change_needs_a_confirmation(
    key: str, text: str, label: str, asked: Confirmation
) -> None:
    parts = the_parts()

    assert parts.settings.confirmation(key, text) == asked
    assert parts.settings.save(key, text) == OrderResult(
        False, f"{label} is not changed: confirm it first."
    )
    assert overrides() == {}
    assert parts.settings.save(key, text, confirmed=True).ok
    assert list(overrides()) == [key]
    assert parts.settings.confirmation(key, text) is None
    assert parts.settings.save(key, text).ok


def test_other_changes_ask_nothing() -> None:
    parts = the_parts()

    for key, text in (
        ("mode.free_floor.glasl_ceiling", "5"),
        ("mode.free_floor.glasl_ceiling", "7"),
        ("mode.free_floor.mention_bonus", "8"),
        ("guard.model", "m"),
        ("nonsense", "1"),
    ):
        assert parts.settings.confirmation(key, text) is None
    parts.settings.save("guard.hate", "off", confirmed=True)
    assert parts.settings.confirmation("guard.hate", "on") is None


def test_no_default_needs_a_confirmation() -> None:
    assert [s.key for s in CATALOG if confirmation_for(s.key, s.default) is not None] == []


def test_every_guardrail_and_every_ceiling_asks() -> None:
    guardrails = [
        f"guard.{category.value}"
        for category in GuardCategory
        if confirmation_for(f"guard.{category.value}", False) is None
    ]
    ceilings = [
        f"mode.{mode.value}.glasl_ceiling"
        for mode in Mode
        if confirmation_for(f"mode.{mode.value}.glasl_ceiling", 6) is None
    ]

    assert guardrails == []
    assert ceilings == []


def test_reset_a_mode() -> None:
    parts = the_parts()
    parts.settings.save("mode.free_floor.mention_bonus", "8")
    parts.settings.save("mode.free_floor.patience", "9")
    parts.settings.save("mode.babylon.burst_max", "5")
    parts.settings.save("salon.max_agents", "4")

    assert parts.settings.reset_mode(Mode.FREE_FLOOR) == OrderResult(
        True, "Free floor is back to its defaults."
    )
    assert overrides() == {"mode.babylon.burst_max": 5, "salon.max_agents": 4}
    assert parts.settings.reset_mode(Mode.FREE_FLOOR) == OrderResult(
        False, "Free floor is already at its defaults."
    )


def test_resetting_a_mode_leaves_a_read_only_override() -> None:
    parts = the_parts()
    set_override("mode.free_floor.minority_bonus", 9.0, T0)

    assert parts.settings.reset_mode(Mode.FREE_FLOOR) == OrderResult(
        False, "Free floor is already at its defaults."
    )
    assert overrides() == {"mode.free_floor.minority_bonus": 9.0}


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

    def __init__(self, text: str = "600") -> None:
        super().__init__()
        self.settings: SettingsService | None = None
        self.saved = False
        self.text = text

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if not self.saved and not is_listen_request(request) and self.settings is not None:
            self.saved = True
            self.settings.save("prompt.listen_max_tokens", self.text)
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


async def test_saving_the_default_reaches_a_running_salon() -> None:
    client = SavingClient("400")
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    client.settings = parts.settings
    agent_ids = two_agents(parts)
    parts.settings.save("prompt.listen_max_tokens", "600")
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, agent_ids)

    await parts.salons.start(salon.id, max_beats=2)
    await parts.salons.wait()

    assert client.listen_requests
    assert {request.max_tokens for request in client.listen_requests} == {2400}


class ResettingClient(FakeModelClient):
    """Resets the mode through the service at its first speaking call, as the Chair would."""

    def __init__(self) -> None:
        super().__init__()
        self.settings: SettingsService | None = None
        self.after_reset: list[str] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if is_listen_request(request) or is_guard_request(request) or self.settings is None:
            return result
        if self.settings.reset_mode(Mode.FREE_FLOOR).ok:
            return result
        self.after_reset.append("\n".join(message.content for message in request.messages))
        return result


async def test_resetting_a_mode_reaches_a_running_salon() -> None:
    client = ResettingClient()
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    client.settings = parts.settings
    agent_ids = two_agents(parts)
    parts.settings.save("mode.free_floor.glasl_ceiling", "2")
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, agent_ids)

    await parts.salons.start(salon.id, max_beats=3)
    await parts.salons.wait()

    assert CEILING_LINES[4] in client.after_reset[-1]
    assert CEILING_LINES[2] not in client.after_reset[-1]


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
