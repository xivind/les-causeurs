"""The salon page and its live stream, over in-memory parts and a real server-sent stream."""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from dataclasses import replace

import pytest
from factories import T0
from fastapi.testclient import TestClient
from httpx2 import ASGITransport, AsyncClient
from web_rigs import HTMX, PASSWORD, recorder, toast

from causeurs.engine.reply import UsageNumbers
from causeurs.facts.enums import (
    AgentState,
    Hue,
    Mode,
    PauseReason,
    SalonChange,
    SalonState,
    SummaryStep,
    UsageKind,
)
from causeurs.facts.records import ChangeView
from causeurs.hub import Toast
from causeurs.services.salons import SalonNotFound
from causeurs.store.agents import get_agent
from causeurs.store.salon import NewUsage, get_salon, record_usage, set_agent_state
from causeurs.web.app import create_app
from causeurs.web.live import change_text, message_body, said, seat_look, stream
from causeurs.web.render import short
from causeurs.wiring import Parts

AGENT = {"role": "Architect", "model": "model-a"}


def a_salon(parts: Parts, mode: Mode = Mode.CHAIR_LED) -> tuple[int, int, int]:
    """A salon of Hana and Tom, not started: its id and theirs."""
    hana = parts.agents.add({**AGENT, "name": "Hana Sato"}).agent
    tom = parts.agents.add({**AGENT, "name": "Tom Berg"}).agent
    assert hana is not None
    assert tom is not None
    return parts.salons.create_salon("Rivers", mode, [hana.id, tom.id]).id, hana.id, tom.id


def open_stream(parts: Parts, salon_id: int, after: int = 0) -> AsyncIterator[str]:
    return stream(parts.salons, salon_id, parts.salons.watch(salon_id, after))


async def take(events: AsyncIterator[str]) -> str:
    return await asyncio.wait_for(anext(events), timeout=5)


def moves(page: str) -> list[str]:
    """What the page's buttons do to the salon, in order."""
    part = page[page.index('id="salon-moves"') : page.index('id="salon-moves"') + 6000]
    part = part[: part.index("</ul>")]
    return re.findall(
        r"</svg>(?:<span class=\"move-word\">)?([A-Z][a-z]+)(?:</span>)?</button>", part
    )


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (SalonState.RUNNING, ["Pause", "Leave", "Close"]),
        (SalonState.RUNNING_UNATTENDED, ["Pause", "Return", "Close"]),
        (SalonState.PAUSED, ["Resume", "Close", "Delete"]),
        (SalonState.CLOSED, ["Archive", "Delete"]),
        (SalonState.ARCHIVED, ["Restore", "Delete"]),
    ],
)
def test_each_state_offers_its_moves(
    parts: Parts, chair: TestClient, state: SalonState, expected: list[str]
) -> None:
    salon_id, hana, _ = a_salon(parts)
    recorder(parts, salon_id).post_message(get_agent(hana), "Rivers own themselves.", None, (), 0)
    recorder(parts, salon_id).set_salon_state(state)

    assert moves(chair.get(f"/salons/{salon_id}").text) == expected


def test_a_salon_not_started_offers_start(parts: Parts, chair: TestClient) -> None:
    salon_id, _, _ = a_salon(parts)

    page = chair.get(f"/salons/{salon_id}").text

    assert moves(page) == ["Start", "Close", "Delete"]
    assert "Not started" in page
    assert "Nobody has spoken yet." in page


def test_why_the_salon_paused_is_on_its_page(parts: Parts, chair: TestClient) -> None:
    salon_id, _, _ = a_salon(parts)
    recorder(parts, salon_id).set_salon_state(SalonState.PAUSED, PauseReason.CHAIR)

    assert "Paused by you." in chair.get(f"/salons/{salon_id}").text


async def test_the_moves_change_the_salon_and_answer_with_the_parts(parts: Parts) -> None:
    """On one event loop, as Uvicorn runs it: the engine lives on after a request."""
    salon_id, _, _ = a_salon(parts)
    app = create_app(parts=parts)
    app.state.parts = parts
    url = f"/salons/{salon_id}/state"
    said = []
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post("/session", data={"password": PASSWORD})
        for state in ("running", "running_unattended", "running", "paused"):
            response = await client.put(url, data={"state": state}, headers=HTMX)
            said.append(json.loads(response.headers["HX-Trigger"])["toast"]["text"])
            assert 'id="salon-moves" class="salon-moves" hx-swap-oob="true"' in response.text
            assert get_salon(salon_id).state is SalonState(state)
        await parts.salons.wait()

    assert said == [
        "Rivers is running. The Rapporteur has no model, so a long conversation gets no summary.",
        "You left Rivers; it carries on without you.",
        "You are back in Rivers.",
        "Rivers paused.",
    ]


def test_giving_the_floor(parts: Parts, chair: TestClient) -> None:
    salon_id, hana, tom = a_salon(parts)
    record_usage(salon_id, NewUsage(tom, UsageKind.SPEAKING, get_agent(tom).token_cap, 0, 0, T0))
    floor = f"/salons/{salon_id}/floor"

    given = chair.put(floor, data={"agent_id": str(hana)}, headers=HTMX)
    refused = chair.put(floor, data={"agent_id": str(tom)}, headers=HTMX)

    assert (
        json.loads(given.headers["HX-Trigger"])["toast"]["text"] == "Hana Sato has the floor next."
    )
    assert "Has the floor next" in given.text
    assert json.loads(refused.headers["HX-Trigger"])["toast"]["kind"] == "warning"
    assert refused.headers["HX-Reswap"] == "none"
    assert get_salon(salon_id).floor_agent_id == hana
    assert chair.put(floor, data={"agent_id": "x"}).status_code == 422


def test_the_floor_is_offered_only_where_the_chair_gives_it(
    parts: Parts, chair: TestClient
) -> None:
    salon_id, _, _ = a_salon(parts, Mode.BABYLON)

    assert "Give the floor" not in chair.get(f"/salons/{salon_id}").text


def test_what_is_said_is_escaped(parts: Parts, chair: TestClient) -> None:
    salon_id, hana, tom = a_salon(parts)
    write = recorder(parts, salon_id)
    write.post_message(get_agent(hana), "<b>Rivers</b>", None, (), 0)
    write.post_message(get_agent(tom), "<i>No</i>", 1, (), 0)

    page = chair.get(f"/salons/{salon_id}").text

    assert "<b>Rivers</b>" not in page
    assert "<i>No</i>" not in page
    assert page.count("&lt;b&gt;Rivers&lt;/b&gt;") == 2


def test_a_quote_is_inside_the_bubble_of_the_message_that_quotes_it(
    parts: Parts, chair: TestClient
) -> None:
    salon_id, hana, tom = a_salon(parts)
    write = recorder(parts, salon_id)
    write.post_message(get_agent(hana), "Rivers own themselves.", None, (), 0)
    write.post_message(get_agent(tom), "Says who?", 1, (), 0)
    write.post_message(None, "Go on.", 2, (), 0)

    page = chair.get(f"/salons/{salon_id}").text
    bubbles = re.findall(r'<div class="bubble">(.*?)</div>', page, re.S)

    assert len(bubbles) == 3
    assert 'class="quote' not in bubbles[0]
    for bubble, quoted, answer, hue in (
        (bubbles[1], "Rivers own themselves.", "Says who?", get_agent(hana).hue),
        (bubbles[2], "Says who?", "Go on.", get_agent(tom).hue),
    ):
        assert f'class="quote small hue-{hue}"' in bubble
        assert bubble.index(quoted) < bubble.index(answer)


def test_the_bar_is_coloured_by_what_it_asks_of_the_chair(parts: Parts, chair: TestClient) -> None:
    salon_id, _, _ = a_salon(parts)
    write = recorder(parts, salon_id)

    def bar() -> str:
        found = re.search(r'<p class="notice ([a-z-]*) ?small">', chair.get(url).text)
        return found[1] if found else "none"

    url = f"/salons/{salon_id}"
    assert bar() == "none"
    for reason in PauseReason:
        write.set_salon_state(SalonState.PAUSED, reason)
        kinds = {PauseReason.CHAIR: "notice-own", PauseReason.BEATS_DONE: "none"}
        assert bar() == kinds.get(reason, "notice-needs-you"), reason
    write.set_salon_state(SalonState.CLOSED)
    assert bar() == ""
    assert "Closed: nobody speaks here again." in chair.get(url).text
    write.set_salon_state(SalonState.ARCHIVED)
    assert bar() == ""
    assert "Closed: nobody speaks here again." not in chair.get(url).text


async def test_the_stream_opens_with_the_page_as_it_is(parts: Parts) -> None:
    salon_id, hana, _ = a_salon(parts)
    recorder(parts, salon_id).set_salon_state(SalonState.RUNNING)
    set_agent_state(salon_id, hana, AgentState.COMPOSING)

    opening = await take(open_stream(parts, salon_id))

    assert opening.startswith("event: update\n")
    for part in ("salon-state", "salon-moves", "salon-notice", "salon-tokens", "typing", "seats"):
        assert re.search(rf'id="{part}"[^>]* hx-swap-oob="true"', opening), part
    assert "<b>Hana Sato</b> is typing…" in opening


async def test_a_note_draws_the_seat_again_with_its_mark(parts: Parts) -> None:
    salon_id, hana, tom = a_salon(parts)
    events = open_stream(parts, salon_id)
    await take(events)
    note = "Tom likes rivers."
    recorder(parts, salon_id).note(get_agent(hana), "memory_notes", note, 600)

    drawn = await take(events)

    assert f'id="seat-{hana}"' in drawn
    assert f'id="seat-{tom}"' not in drawn
    assert "Took a note" in drawn
    assert note not in drawn


async def test_what_was_missed_is_sent_once_and_numbered(parts: Parts) -> None:
    salon_id, hana, _ = a_salon(parts)
    write = recorder(parts, salon_id)
    for text in ("One.", "Two."):
        write.post_message(get_agent(hana), text, None, (), 0)

    events = open_stream(parts, salon_id, after=1)
    await take(events)
    second = await take(events)
    write.post_message(get_agent(hana), "Three.", None, (), 0)
    third = await take(events)

    assert second.startswith("id: 2\nevent: message\n")
    assert "Two." in second
    assert third.startswith("id: 3\nevent: message\n")


async def test_a_reaction_draws_its_message_again(parts: Parts) -> None:
    salon_id, hana, tom = a_salon(parts)
    write = recorder(parts, salon_id)
    write.post_message(get_agent(hana), "One.", None, (), 0)
    events = open_stream(parts, salon_id, after=1)
    await take(events)

    write.add_reaction(1, get_agent(tom), "👏")
    event = await take(events)

    assert event.startswith("id: 2\nevent: update\n")
    assert '<article id="m-1"' in event
    assert 'hx-swap-oob="true"' in event
    assert "Tom" in event


async def test_a_state_a_count_and_a_toast_reach_the_page(parts: Parts) -> None:
    salon_id, hana, _ = a_salon(parts)
    write = recorder(parts, salon_id)
    write.set_salon_state(SalonState.RUNNING)
    events = open_stream(parts, salon_id)
    await take(events)

    write.set_agent_state(get_agent(hana), AgentState.COMPOSING)
    composing = await take(events)
    write.set_hand(get_agent(hana), raised=True)
    hand = await take(events)
    parts.hub.publish(Toast("success", "All\nwell."))
    told = await take(events)
    write.salon_change(SalonChange.CHAIR_LEFT, "")
    left = await take(events)
    write.set_salon_state(SalonState.PAUSED, PauseReason.SALON_CAP)
    paused = await take(events)

    assert "is typing…" in composing
    assert f'id="seat-{hana}"' in composing
    assert "rising" in hand
    assert told == 'event: toast\ndata: {"kind": "ok", "text": "All\\nwell."}\n\n'
    assert "You left the salon" in left
    assert "Paused: the salon&#39;s token cap is reached." in paused
    assert "is typing…" not in paused


async def test_a_toast_with_a_title_of_its_own_keeps_it(parts: Parts) -> None:
    salon_id, _, _ = a_salon(parts)
    events = open_stream(parts, salon_id)
    await take(events)

    parts.hub.publish(Toast("warning", "Held back.", "Stopped by guardrail"))

    told = await take(events)
    assert json.loads(told.split("data: ")[1]) == {
        "kind": "warning",
        "text": "Held back.",
        "title": "Stopped by guardrail",
    }


async def test_the_floor_and_the_tokens_reach_the_page(parts: Parts) -> None:
    salon_id, hana, _ = a_salon(parts)
    events = open_stream(parts, salon_id)
    await take(events)

    write = recorder(parts, salon_id)
    write.set_floor(hana)
    floor = await take(events)
    numbers = UsageNumbers(prompt_tokens=1200, cached_tokens=0, completion_tokens=34)
    write.record_usage(get_agent(hana), UsageKind.SPEAKING, numbers, 0.0)
    tokens = await take(events)

    assert "Has the floor next" in floor
    assert 'id="salon-tokens"' in tokens
    assert "1,234 of" in tokens
    assert "</svg>1.2k" in tokens


async def test_the_rapporteur_shows_while_it_sums_up(parts: Parts, chair: TestClient) -> None:
    salon_id, hana, _ = a_salon(parts)
    write = recorder(parts, salon_id)
    write.set_salon_state(SalonState.RUNNING)
    events = open_stream(parts, salon_id)
    await take(events)

    write.summary(SummaryStep.BEGAN, 4)
    began = await take(events)
    opened = chair.get(f"/salons/{salon_id}").text
    write.set_agent_state(get_agent(hana), AgentState.COMPOSING)
    both = await take(events)
    write.summary(SummaryStep.WRITTEN, 4)
    written = await take(events)

    for shown in (began, opened):
        assert "The <b>Rapporteur</b> is summing up…" in shown
        assert "</svg>Summing up</span>" in shown
    assert "is typing…" in both
    assert "is summing up…" in both
    assert "summing up" not in written.lower()
    write.summary(SummaryStep.BEGAN, 9)
    write.set_salon_state(SalonState.PAUSED, PauseReason.CHAIR)
    assert "summing up" not in chair.get(f"/salons/{salon_id}").text.lower()


async def test_a_summary_is_a_line_that_opens(parts: Parts, chair: TestClient) -> None:
    salon_id, hana, _ = a_salon(parts)
    write = recorder(parts, salon_id)
    for text in ("One", "Two"):
        write.post_message(get_agent(hana), text, None, (), 1)
    events = open_stream(parts, salon_id, 2)
    assert 'class="cut"' not in await take(events)

    write.summary(SummaryStep.WRITTEN, 1, "### Rivers\n<b>x</b> *flows*")
    live = await take(events)
    page = chair.get(f"/salons/{salon_id}").text
    back = await take(open_stream(parts, salon_id, 2))

    for shown in (live, back):
        assert '<div hx-swap-oob="afterend:#m-1"><details id="cut-1" class="cut">' in shown
    assert 'hx-swap-oob="afterend' not in page
    assert page.index('id="m-1"') < page.index('id="cut-1"') < page.index('id="m-2"')
    for shown in (live, back, page):
        assert "The Rapporteur summed up the earlier conversation" in shown
        assert "<p><strong>Rivers</strong></p>" in shown
        assert "&lt;b&gt;x&lt;/b&gt; <em>flows</em>" in shown

    away = open_stream(parts, salon_id, 0)
    await take(away)
    missed = [await take(away) for _ in range(2)]
    assert 'id="m-1"' in missed[0]
    assert missed[0].index('id="m-1"') < missed[0].index('id="cut-1"')
    assert "cut-1" not in missed[1]


async def test_a_new_summary_sends_only_its_own_line(parts: Parts) -> None:
    salon_id, hana, _ = a_salon(parts)
    write = recorder(parts, salon_id)
    for text in ("One", "Two", "Three"):
        write.post_message(get_agent(hana), text, None, (), 1)
    write.summary(SummaryStep.WRITTEN, 1, "The first")
    events = open_stream(parts, salon_id, 3)
    assert 'id="cut-1"' in await take(events)

    write.summary(SummaryStep.WRITTEN, 2, "The second")
    live = await take(events)

    assert 'id="cut-2"' in live
    assert "cut-1" not in live


async def test_the_rapporteurs_tokens_need_no_seat(parts: Parts) -> None:
    salon_id, hana, tom = a_salon(parts)
    events = open_stream(parts, salon_id)
    await take(events)

    numbers = UsageNumbers(prompt_tokens=1200, cached_tokens=0, completion_tokens=34)
    rapporteur = parts.agents.built_ins()[0]
    recorder(parts, salon_id).record_usage(rapporteur, UsageKind.SPEAKING, numbers, 0.0)
    tokens = await take(events)

    assert "1,234 of" in tokens
    for agent_id in (hana, tom):
        assert f'id="seat-{agent_id}"' not in tokens


def test_a_start_without_a_rapporteur_is_done_with_a_warning(
    parts: Parts, chair: TestClient
) -> None:
    salon_id, _, _ = a_salon(parts)

    answer = chair.put(f"/salons/{salon_id}/state", data={"state": "running"}, headers=HTMX)

    assert toast(answer) == {
        "kind": "warning",
        "title": "Done",
        "text": "Rivers is running. "
        "The Rapporteur has no model, so a long conversation gets no summary.",
    }


async def test_a_quiet_stream_says_so(parts: Parts, monkeypatch: pytest.MonkeyPatch) -> None:
    salon_id, _, _ = a_salon(parts)
    monkeypatch.setattr("causeurs.web.live.QUIET_SECONDS", 0.01)
    events = open_stream(parts, salon_id)
    await take(events)

    assert await take(events) == ": quiet\n\n"


async def test_a_whole_run_reaches_the_stream(parts: Parts) -> None:
    salon_id, _, _ = a_salon(parts, Mode.FREE_FLOOR)
    events = open_stream(parts, salon_id)
    await take(events)
    await parts.salons.start(salon_id, max_beats=2)
    await parts.salons.wait()
    last = parts.salons.view(salon_id).last_event

    seen = ""
    while f"id: {last}\n" not in seen:
        seen += await take(events)

    assert last >= 2
    numbers = [int(number) for number in re.findall(r"^id: (\d+)$", seen, re.M)]
    assert numbers == list(range(1, last + 1))


def test_the_stream_resumes_from_the_header_before_the_url(
    parts: Parts, chair: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    salon_id, _, _ = a_salon(parts)
    asked: list[int] = []

    def watch(_: int, after: int) -> None:
        asked.append(after)
        raise SalonNotFound(salon_id)

    monkeypatch.setattr(parts.salons, "watch", watch)
    url = f"/salons/{salon_id}/events?after=3"
    chair.get(url)
    chair.get(url, headers={"Last-Event-ID": "7"})
    chair.get(url, headers={"Last-Event-ID": "x"})

    assert asked == [3, 7, 3]


def test_a_proxy_neither_keeps_nor_stores_the_stream(
    parts: Parts, chair: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    salon_id, _, _ = a_salon(parts)

    async def one_line(*_: object) -> AsyncIterator[str]:
        yield ": quiet\n\n"

    monkeypatch.setattr("causeurs.web.live.stream", one_line)
    answer = chair.get(f"/salons/{salon_id}/events")

    assert answer.headers["content-type"].startswith("text/event-stream")
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["x-accel-buffering"] == "no"


def test_an_unknown_salon_has_no_stream(chair: TestClient) -> None:
    assert chair.get("/salons/99/events").status_code == 404


def test_a_locked_name_is_read_only(parts: Parts, chair: TestClient) -> None:
    salon_id, hana, _ = a_salon(parts)
    before = chair.get(f"/agents/{hana}").text
    recorder(parts, salon_id).post_message(get_agent(hana), "One.", None, (), 0)
    after = chair.get(f"/agents/{hana}").text

    assert "readonly" not in before
    assert 'class="locked"' not in before
    assert "readonly" in after
    assert 'class="locked"' in after
    assert "The name is locked while Rivers is open" in after


def test_a_seat_says_what_matters_most(parts: Parts) -> None:
    salon_id, _, _ = a_salon(parts)
    seat = parts.salons.seats(salon_id)[0]
    cap = seat.member.agent.token_cap

    def word(
        state: AgentState, snoozed: bool = False, used: int = cap - 1, running: bool = True
    ) -> str:
        member = replace(seat.member, hand_raised_at=T0, state=state, snoozed=snoozed)
        tokens = {**seat.tokens, UsageKind.LISTENING: used - 1, UsageKind.SPEAKING: 1}
        return seat_look(replace(seat, member=member, tokens=tokens), running)[2]

    assert word(AgentState.LISTENING) == "Hand up"
    assert word(AgentState.SHARPENING_EARS) == "Hand up"
    assert word(AgentState.COMPOSING) == "Composing"
    assert word(AgentState.DOZING) == "Dozing"
    assert word(AgentState.LISTENING, snoozed=True) == "Snoozed"
    assert word(AgentState.LISTENING, used=cap) == "Cap reached"
    assert word(AgentState.SPENT, used=cap, snoozed=True) == "Snoozed"
    for state in AgentState:
        assert word(state, running=False) == ""
        assert word(state, running=False, used=cap) == "Cap reached"
        assert word(state, running=False, snoozed=True) == "Snoozed"


@pytest.mark.parametrize(
    ("change", "value", "expected"),
    [
        (SalonChange.MODE, "chair_led", "The mode is now Chair-led."),
        (SalonChange.GOAL, "Agree", "The goal is now “Agree”."),
        (SalonChange.GOAL, "", "The goal was cleared."),
        (SalonChange.TOPIC, "Seas", "The topic is now “Seas”."),
        (SalonChange.TOPIC, "", "The topic was cleared."),
        (SalonChange.INVITED, "Ida Holm (poet)", "You invited Ida Holm (poet)."),
        (SalonChange.SNOOZED, "Tom Berg", "You snoozed Tom Berg."),
        (SalonChange.WOKEN, "Tom Berg", "You woke Tom Berg."),
    ],
)
def test_a_change_in_words(change: SalonChange, value: str, expected: str) -> None:
    assert change_text(ChangeView(1, change, value, T0)) == expected


def test_every_change_has_its_words() -> None:
    for change in SalonChange:
        value = "chair_led" if change is SalonChange.MODE else "x"
        assert change_text(ChangeView(1, change, value, T0))


def test_a_short_count() -> None:
    counts = (950, 1_200, 9_949, 9_960, 48_300, 999_400, 999_600, 1_250_000, 9_960_000)

    shown = ["950", "1.2k", "9.9k", "10k", "48k", "999k", "1.0M", "1.2M", "10M"]
    assert [short(count) for count in counts] == shown


def test_mentions_and_italics_in_what_is_said(parts: Parts) -> None:
    _, hana_id, tom_id = a_salon(parts)
    hana = replace(get_agent(hana_id), hue=Hue.TEAL)
    tom = replace(get_agent(tom_id), hue=Hue.OCHRE)
    other = replace(tom, id=99, name="Tom Lind")

    def shown(text: str) -> str:
        return str(said(text, [hana, tom, other]))

    at_hana = '<span class="mention hue-teal">@Hana</span>'
    assert shown("No, @Hana, *never*.") == f"No, {at_hana}, <em>never</em>."
    assert shown("*Ask @Hana*") == f"<em>Ask {at_hana}</em>"
    assert shown("@tom berg?") == '<span class="mention hue-ochre">@tom berg</span>?'
    assert shown("@Tom?") == '<span class="mention">@Tom</span>?'
    assert shown("@Ida 2*3*4 * a * ** b ** *c") == "@Ida 2*3*4 * a * ** b ** *c"
    assert shown("*<i>* & @Hana") == f"<em>&lt;i&gt;</em> &amp; {at_hana}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("**Yes**, _no_, __so__", "<strong>Yes</strong>, <em>no</em>, <strong>so</strong>"),
        ("**a *b* c**", "<strong>a <em>b</em> c</strong>"),
        ("*a **b** c*", "<em>a <strong>b</strong> c</em>"),
        ("***Both***", "<strong><em>Both</em></strong>"),
        ("snake_case_name and a_b", "snake_case_name and a_b"),
        ("**<b>x</b>**", "<strong>&lt;b&gt;x&lt;/b&gt;</strong>"),
        ("*one\ntwo*", "*one\ntwo*"),
        ("**open and *shut*", "**open and <em>shut</em>"),
    ],
)
def test_emphasis(text: str, expected: str) -> None:
    assert str(said(text, [])) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("One.\n\nTwo.", "<p>One.\n\nTwo.</p>"),
        ("- one\n- *two*", "<ul><li>one</li>\n<li><em>two</em></li></ul>"),
        ("* one\n• two", "<ul><li>one</li>\n<li>two</li></ul>"),
        ("1. one\n\n2. two", '<ol start="1"><li>one</li>\n<li>two</li></ol>'),
        ("So:\n\n3) three\nDone.", '<p>So:</p>\n<ol start="3"><li>three</li></ol>\n<p>Done.</p>'),
        ("A.\n\nB.\nC.\n\n- d", "<p>A.\n\nB.\nC.</p>\n<ul><li>d</li></ul>"),
        ("### Open\n- one", "<p><strong>Open</strong></p>\n<ul><li>one</li></ul>"),
        ("# <i>A</i>\nB", "<p><strong>&lt;i&gt;A&lt;/i&gt;</strong></p>\n<p>B</p>"),
        ("#5 is right\n#tag", "<p>#5 is right\n#tag</p>"),
        ("- <img src=x>", "<ul><li>&lt;img src=x&gt;</li></ul>"),
        ("- - -", "<ul><li>- -</li></ul>"),
        ("-no\n1789. A year\n*loud* start", "<p>-no\n1789. A year\n<em>loud</em> start</p>"),
        ("<script>1</script>", "<p>&lt;script&gt;1&lt;/script&gt;</p>"),
    ],
)
def test_a_message_has_paragraphs_and_lists(text: str, expected: str) -> None:
    assert str(message_body(text, [])) == expected


def test_a_list_names_agents_in_their_hue(parts: Parts) -> None:
    _, hana_id, _ = a_salon(parts)
    hana = replace(get_agent(hana_id), hue=Hue.TEAL)

    assert str(message_body("- ask @Hana Sato", [hana])) == (
        '<ul><li>ask <span class="mention hue-teal">@Hana Sato</span></li></ul>'
    )
