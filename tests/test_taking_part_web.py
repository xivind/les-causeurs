"""The Chair takes part, on the salon page: what each request does, answers and refuses."""

import asyncio
import json
import random
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from factories import T0
from fakes import FakeClock, FakeModelClient
from fastapi.testclient import TestClient
from httpx2 import Response

from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import Mode, PauseReason, SalonState, UsageKind
from causeurs.store import init_db
from causeurs.store.agents import get_agent
from causeurs.store.salon import NewUsage, cast, find_message, get_salon, record_usage
from causeurs.web.app import create_app
from causeurs.web.live import stream
from causeurs.wiring import Parts, build_in_memory

PASSWORD = "open sesame"
HTMX = {"HX-Request": "true"}
NAMES = ("Hana Sato", "Tom Berg", "Ida Holm")
ENDED = (SalonState.CLOSED, SalonState.ARCHIVED)


@pytest.fixture
def parts(tmp_path: Path) -> Parts:
    built = build_in_memory(FakeModelClient(), FakeClock(), random.Random(7), password=PASSWORD)
    init_db(tmp_path / "part.db", T0)
    return built


@pytest.fixture
def chair(parts: Parts) -> Iterator[TestClient]:
    with TestClient(create_app(parts=parts), follow_redirects=False) as client:
        assert client.post("/session", data={"password": PASSWORD}).status_code == 303
        client.headers.update(HTMX)
        yield client


@pytest.fixture
def agents(parts: Parts) -> list[int]:
    """Hana, Tom and Ida, in that order."""
    made = [
        parts.agents.add({"name": name, "role": "Architect", "model": "model-a"}).agent
        for name in NAMES
    ]
    return [agent.id for agent in made if agent is not None]


@pytest.fixture
def salon_id(parts: Parts, agents: list[int]) -> int:
    """A salon of Hana and Tom with one message, Hana's."""
    made = parts.salons.create_salon("Rivers", Mode.CHAIR_LED, agents[:2]).id
    recorder(parts, made).post_message(get_agent(agents[0]), "Rivers own themselves.", None, (), 0)
    return made


def recorder(parts: Parts, salon_id: int) -> Recorder:
    return Recorder(salon_id, parts.hub, FakeClock())


def toast(response: Response) -> dict[str, str]:
    """The toast a response carries."""
    found: dict[str, str] = json.loads(response.headers["HX-Trigger"])["toast"]
    return found


def part(page: str, wanted: str) -> str:
    """The page from the element with this id on."""
    return page[page.index(f'id="{wanted}"') :]


def test_a_message_is_posted_with_its_quote_and_without_a_toast(
    parts: Parts, chair: TestClient, salon_id: int, agents: list[int]
) -> None:
    recorder(parts, salon_id).set_salon_state(SalonState.RUNNING)
    other = f"/salons/{salon_id}/messages"
    answer = chair.post(other, data={"text": " Says who, @Hana? ", "quote": "1"})

    assert answer.status_code == 204
    assert "HX-Trigger" not in answer.headers
    said = find_message(salon_id, 2)
    assert said is not None
    assert said.text == "Says who, @Hana?"
    page = chair.get(f"/salons/{salon_id}").text
    hue = get_agent(agents[0]).hue
    assert f'<span class="mention hue-{hue}">@Hana</span>' in part(page, "m-2")
    assert 'href="#m-1"' in part(page, "m-2")


def test_an_empty_message_is_refused_and_leaves_the_page(
    parts: Parts, chair: TestClient, salon_id: int
) -> None:
    recorder(parts, salon_id).set_salon_state(SalonState.RUNNING)
    answer = chair.post(f"/salons/{salon_id}/messages", data={"text": "  \n "})

    assert toast(answer) == {"kind": "warning", "text": "Write a message first."}
    assert answer.headers["HX-Reswap"] == "none"
    assert chair.post(f"/salons/{salon_id}/messages", data={"quote": "x"}).status_code == 422
    assert 'id="m-2"' not in chair.get(f"/salons/{salon_id}").text


def test_the_chairs_reaction_is_marked_and_given_once(
    parts: Parts, chair: TestClient, salon_id: int, agents: list[int]
) -> None:
    recorder(parts, salon_id).set_salon_state(SalonState.RUNNING)
    recorder(parts, salon_id).add_reaction(1, get_agent(agents[1]), "🤔")
    url = f"/salons/{salon_id}/messages/1/reactions"

    answer = chair.post(url, data={"emoji": "👏"})
    again = chair.post(url, data={"emoji": "👏"})
    word = chair.post(url, data={"emoji": "well"})

    assert answer.status_code == 204
    assert "HX-Trigger" not in answer.headers
    assert toast(again) == {"kind": "warning", "text": "You already gave that message 👏."}
    assert toast(word) == {"kind": "warning", "text": "Pick an emoji."}
    page = part(chair.get(f"/salons/{salon_id}").text, "m-1")
    reactions = page[page.index('class="reactions"') : page.index("</ul>")]
    shown = dict(re.findall(r'class="(reaction(?: own)?)".*?</span>(\w+)</', reactions, re.S))
    assert shown == {"reaction": "Tom", "reaction own": "You"}
    assert reactions.count("<button") == 1


def test_the_box_is_locked_unless_the_salon_runs(
    parts: Parts, chair: TestClient, salon_id: int, agents: list[int]
) -> None:
    """Locked, not gone: what is being written stays through a pause."""
    url = f"/salons/{salon_id}"
    write = recorder(parts, salon_id)
    fresh = parts.salons.create_salon("Seas", Mode.BABYLON, agents[:2]).id

    def box(page: str) -> tuple[bool, str]:
        shown = part(page, "say-box")
        hint = re.search(r'placeholder="([^"]*)"', shown)
        assert hint is not None
        return " disabled" in shown[: shown.index(">")], hint[1]

    assert box(chair.get(f"/salons/{fresh}").text) == (True, "Start the salon to write.")
    for reason in PauseReason:
        write.set_salon_state(SalonState.PAUSED, reason)
        assert box(chair.get(url).text) == (True, "Resume the salon to write."), reason
    for state in (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED):
        write.set_salon_state(state)
        assert box(chair.get(url).text) == (False, "Write to the salon. @ to mention."), state
    write.set_salon_state(SalonState.PAUSED)
    refused = chair.post(f"{url}/messages", data={"text": "Hello"})
    assert toast(refused) == {
        "kind": "warning",
        "text": "Rivers is not running. Start or resume it first.",
    }
    assert refused.headers["HX-Reswap"] == "none"


@pytest.mark.parametrize("state", ENDED)
def test_a_salon_that_has_ended_offers_no_part(
    parts: Parts, chair: TestClient, salon_id: int, agents: list[int], state: SalonState
) -> None:
    write = recorder(parts, salon_id)
    write.add_reaction(1, get_agent(agents[1]), "🤔")
    url = f"/salons/{salon_id}"
    offers = (
        'id="say-form"',
        "data-reply",
        'class="act"',
        'id="react"',
        'id="invite-open"',
        'class="btn btn-quiet seat-more"',
        'id="settings"',
        'data-bs-target="#settings"',
        '<button type="button" class="reaction"',
    )
    open_page = chair.get(url).text
    write.set_salon_state(state)
    page = chair.get(url).text

    for offer in offers:
        assert offer in open_page, offer
        assert offer not in page, offer
    assert 'id="say" class="say" data-open="no"' in page
    assert "Tom" in part(page, "m-1")


def test_a_setting_is_saved_and_shown_wherever_it_is_read(
    chair: TestClient, salon_id: int, parts: Parts, agents: list[int]
) -> None:
    second = parts.salons.create_salon("Cities", Mode.BABYLON, agents[:2]).id
    url = f"/salons/{salon_id}/settings"

    topic = chair.put(f"{url}/topic", data={"value": "  Rivers\n and *lakes*  "})
    goal = chair.put(f"{url}/goal", data={"value": "<b>Agree</b>"})
    mode = chair.put(f"{url}/mode", data={"value": "babylon"})
    limit = chair.put(f"{url}/max_agents", data={"value": "8"})
    cap = chair.put(f"{url}/token_cap", data={"value": "90000"})

    salon = get_salon(salon_id)
    assert (salon.topic, salon.goal, salon.mode) == (
        "Rivers and *lakes*",
        "<b>Agree</b>",
        Mode.BABYLON,
    )
    assert (salon.max_agents, salon.token_cap) == (8, 90000)
    assert [toast(answer)["kind"] for answer in (topic, goal, mode, limit, cap)] == ["ok"] * 5
    assert toast(mode)["text"] == "The mode is now Babylon."
    for answer, name in ((topic, "topic"), (goal, "goal"), (cap, "token_cap")):
        assert f'<div id="set-{name}" class="salon-field" hx-target' in answer.text
        for shown in ("salon-title", "salon-state", "salon-tokens", "seats"):
            assert re.search(rf'id="{shown}"[^>]* hx-swap-oob="true"', answer.text), shown
    assert "&lt;b&gt;Agree&lt;/b&gt;" in goal.text
    assert "<b>Agree</b>" not in goal.text
    assert "of 90,000 tokens" in cap.text
    untouched = get_salon(second)
    assert (untouched.topic, untouched.goal, untouched.max_agents) == ("Cities", "", 6)


def test_a_refused_setting_keeps_what_was_typed_and_says_why(
    chair: TestClient, salon_id: int
) -> None:
    before = get_salon(salon_id)
    url = f"/salons/{salon_id}/settings"

    for name, typed in (("token_cap", "12"), ("max_agents", "<i>many</i>")):
        answer = chair.put(f"{url}/{name}", data={"value": typed})
        refusal = toast(answer)
        assert refusal["kind"] == "warning"
        assert "HX-Reswap" not in answer.headers
        shown = typed.replace("<", "&lt;").replace(">", "&gt;")
        assert f'value="{shown}"' in answer.text
        assert 'aria-invalid="true"' in answer.text
        assert 'role="alert"' in answer.text
        assert "hx-swap-oob" not in answer.text
    assert get_salon(salon_id) == before
    assert chair.put(f"{url}/mode", data={"value": "duel"}).status_code == 422
    assert chair.put(f"{url}/state", data={"value": "closed"}).status_code == 422


def test_whom_to_invite(chair: TestClient, parts: Parts, salon_id: int, agents: list[int]) -> None:
    url = f"/salons/{salon_id}/cast"
    menu = chair.get(url).text
    assert "Ida Holm" in menu
    assert "Tom Berg" not in menu
    assert (
        "2 of at most 6 agents present in the salon. The newcomer reads the conversation so far"
        in menu
    )

    answer = chair.post(url, data={"agent_id": str(agents[2])})

    assert toast(answer) == {"kind": "ok", "text": "Ida Holm is invited."}
    assert f'id="seat-{agents[2]}"' in part(answer.text, "seats")
    assert [member.agent.id for member in cast(salon_id)] == agents
    chair.put(f"{url}/{agents[2]}", data={"snoozed": "yes"})
    assert parts.agents.add({"name": "Eva Lind", "role": "Poet", "model": "model-a"}).ok
    assert "2 of at most 6 agents present in the salon, and 1 snoozed." in chair.get(url).text
    assert chair.delete(f"/agents/{agents[2] + 1}").status_code == 200
    assert "All your agents are in this salon." in chair.get(url).text
    assert chair.post(url, data={"agent_id": "x"}).status_code == 422


def test_nobody_is_offered_when_the_salon_is_full(
    chair: TestClient, parts: Parts, salon_id: int, agents: list[int]
) -> None:
    parts.salons.set_max_agents(salon_id, "2")
    url = f"/salons/{salon_id}/cast"

    menu = chair.get(url).text
    refused = chair.post(url, data={"agent_id": str(agents[2])})

    assert "Ida Holm" not in menu
    assert (
        "2 of at most 2 agents present in the salon. Snooze one, or raise the agent limit" in menu
    )
    assert toast(refused)["kind"] == "warning"
    assert refused.headers["HX-Reswap"] == "none"
    assert len(cast(salon_id)) == 2


def test_waking_is_offered_also_where_nobody_gives_the_floor(
    parts: Parts, chair: TestClient, agents: list[int]
) -> None:
    hana, tom, _ = agents
    salon_id = parts.salons.create_salon("Seas", Mode.BABYLON, [hana, tom]).id
    chair.put(f"/salons/{salon_id}/cast/{tom}", data={"snoozed": "yes"})

    page = chair.get(f"/salons/{salon_id}").text
    recorder(parts, salon_id).set_salon_state(SalonState.CLOSED)

    assert re.findall(r'id="wake-(\d+)"', page) == [str(tom)]
    assert 'id="wake-' not in chair.get(f"/salons/{salon_id}").text


def test_snoozing_and_waking(chair: TestClient, salon_id: int, agents: list[int]) -> None:
    hana, tom, _ = agents
    url = f"/salons/{salon_id}/cast/{tom}"

    snoozed = chair.put(url, data={"snoozed": "yes"})
    again = chair.put(url, data={"snoozed": "yes"})
    seat = part(snoozed.text, f"seat-{tom}")[:400]

    assert toast(snoozed)["kind"] == "warning"
    assert toast(snoozed)["title"] == "Done"
    assert toast(again) == {"kind": "warning", "text": "Tom Berg is already snoozed."}
    assert "data-names" not in seat
    assert 'data-names="Hana Sato"' in part(snoozed.text, f"seat-{hana}")[:400]
    assert 'data-snoozed="yes"' in part(snoozed.text, f"more-{tom}")[:200]
    assert 'hx-vals=\'{"snoozed": "no"}\'' in part(snoozed.text, f"wake-{tom}")[:200]
    assert f'id="wake-{hana}"' not in snoozed.text
    assert f'id="floor-{tom}"' not in snoozed.text

    woken = chair.put(url, data={"snoozed": "no"})

    assert toast(woken) == {"kind": "ok", "text": "Tom Berg is awake again."}
    assert 'data-names="Tom Berg"' in part(woken.text, f"seat-{tom}")[:400]
    assert chair.put(url, data={"snoozed": "perhaps"}).status_code == 422


@pytest.mark.parametrize("mode", [Mode.CHAIR_LED, Mode.BABYLON])
def test_an_agent_out_of_tokens_says_so_and_is_not_named(
    parts: Parts, chair: TestClient, agents: list[int], mode: Mode
) -> None:
    """In every state: what it can still be given is a higher cap."""
    hana, tom, _ = agents
    salon_id = parts.salons.create_salon("Seas", mode, [hana, tom]).id
    record_usage(salon_id, NewUsage(tom, UsageKind.LISTENING, get_agent(tom).token_cap, 0, 0, T0))
    raise_cap = f'href="/agents/{tom}?salon={salon_id}#f-token_cap"'
    write = recorder(parts, salon_id)
    for state in SalonState:
        write.set_salon_state(state)
        page = chair.get(f"/salons/{salon_id}").text
        seats = part(page, "seats")
        assert seats.count("Cap reached") == 1, state
        assert "Cap reached" in part(page, f"seat-{tom}"), state
        assert re.findall(r'data-names="([^"]*)"', seats) == ["Hana Sato"], state
        assert (raise_cap in page) == (state not in ENDED), state
        assert f'id="floor-{tom}"' not in page, state


def test_the_way_back_to_the_salon(
    parts: Parts, chair: TestClient, salon_id: int, agents: list[int]
) -> None:
    hana = agents[0]
    back = f'<a href="/salons/{salon_id}" class="small back">'
    came = f"/agents/{hana}?salon={salon_id}"
    assert f'class="seat-who hue-{get_agent(hana).hue}" href="{came}"' in (
        chair.get(f"/salons/{salon_id}").text
    )

    opened = chair.get(came).text
    saved = chair.put(came, data={"role": "Poet"})
    log = chair.get(f"/agents/{hana}/log?salon={salon_id}&by=you").text
    reset = chair.put(f"/agents/{hana}/version?salon={salon_id}", data={"version": "first"}).text
    copied = chair.post(f"/agents/{hana}/copies?salon={salon_id}")

    for page in (opened, saved.text, copied.text):
        assert back in page
    for wanted in (f'hx-put="{came}"', f"/log?salon={salon_id}", f"/copies?salon={salon_id}"):
        assert wanted in opened
    for page in (log, reset):
        assert f'<a href="{came}" class="small back">' in page
        assert f'href="?salon={salon_id}&amp;by=agent"' in page
        assert f'hx-put="/agents/{hana}/version?salon={salon_id}"' in page
    assert copied.headers["HX-Push-Url"].endswith(f"?salon={salon_id}")
    for elsewhere in ("", "?salon=99", "?salon=x", "?salon=//evil"):
        page = chair.get(f"/agents/{hana}{elsewhere}").text
        assert "Back to the salon" not in page
        assert f'hx-put="/agents/{hana}"' in page


def test_an_unknown_salon_takes_no_part(chair: TestClient) -> None:
    assert chair.post("/salons/99/messages", data={"text": "Hello"}).status_code == 404
    assert chair.post("/salons/99/messages/1/reactions", data={"emoji": "👏"}).status_code == 404
    assert chair.put("/salons/99/settings/goal", data={"value": "x"}).status_code == 404
    assert chair.get("/salons/99/cast").status_code == 404
    assert chair.post("/salons/99/cast", data={"agent_id": "1"}).status_code == 404
    assert chair.put("/salons/99/cast/1", data={"snoozed": "yes"}).status_code == 404


def test_a_pause_at_the_cap_offers_to_raise_it(
    chair: TestClient, parts: Parts, salon_id: int, agents: list[int]
) -> None:
    """The engine pauses when the next call would not fit: a little below the cap."""
    url = f"/salons/{salon_id}"
    nearly = get_salon(salon_id).token_cap - 1000
    record_usage(salon_id, NewUsage(agents[0], UsageKind.SPEAKING, nearly, 0, 0, T0))
    write = recorder(parts, salon_id)
    for reason in set(PauseReason) - {PauseReason.SALON_CAP}:
        write.set_salon_state(SalonState.PAUSED, reason)
        page = chair.get(url).text
        assert "Raise the cap</button>" not in page, reason
        assert page.count('<p class="notice ') == (reason is not PauseReason.BEATS_DONE), reason
    write.set_salon_state(SalonState.PAUSED, PauseReason.SALON_CAP)
    at_cap = chair.get(url).text

    assert "Paused: the salon&#39;s token cap is reached." in at_cap
    assert 'data-focus="v-token_cap"' in at_cap
    assert "Raise the cap</button>" in at_cap


def test_a_floating_menu_is_not_bootstraps(chair: TestClient, salon_id: int) -> None:
    """Bootstrap takes the keys pressed in its own menus: Escape would not close the menu."""
    page = chair.get(f"/salons/{salon_id}").text
    floating = re.findall(r'<div id="([\w-]+)" class="([^"]*)" popover', page)

    assert [name for name, _ in floating] == ["invite", "seat-menu", "react"]
    for name, classes in floating:
        assert "dropdown-menu" not in classes.split(), name


async def test_the_stream_draws_the_settings_and_the_cast_again(
    parts: Parts, salon_id: int, agents: list[int]
) -> None:
    events = stream(parts.salons, salon_id, parts.salons.watch(salon_id, 1))

    async def drawn(wanted: str) -> str:
        """What the stream sends up to the event that draws this."""
        seen = ""
        while wanted not in seen:
            seen += await asyncio.wait_for(anext(events), timeout=5)
        return seen

    await drawn('id="set-token_cap"')
    parts.salons.set_token_cap(salon_id, "90000")
    assert 'value="90000"' in await drawn('id="set-token_cap"')
    recorder(parts, salon_id).invite(get_agent(agents[2]))
    assert "Ida Holm" in await drawn(f'id="seat-{agents[2]}"')
