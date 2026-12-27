"""The salon dashboard's screens: the panel's insides, the tiles, the Salon stream and its pages."""

import re
from datetime import UTC, datetime

import pytest
from fakes import FakeClock
from fastapi.testclient import TestClient
from web_rigs import add_agents

from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import ChangeKind, LineKey, LineSource, Mode, Phase, SalonState
from causeurs.facts.records import SalonFigures, StreamCursor, UsageTotals
from causeurs.services import salon_stream
from causeurs.store import evolution as evolution_store
from causeurs.store.agents import get_agent
from causeurs.store.salon import set_summary
from causeurs.web.dashboard import (
    LINE_ICONS,
    cursor_text,
    figures_context,
    read_cursor,
    read_groups,
)
from causeurs.web.render import fragment, icon
from causeurs.wiring import Parts

NAMES = ("Hana Sato", "Tom <b>Berg</b>", "Ida Holm")
TOO_FEW = "Too few take sides yet"


@pytest.fixture
def agents(parts: Parts) -> list[int]:
    """Hana, Tom and Ida, in that order."""
    return add_agents(parts, NAMES)


def write(parts: Parts, clock: FakeClock, salon_id: int) -> Recorder:
    """A recorder whose rows are a second apart."""
    clock.advance(1)
    return Recorder(salon_id, parts.hub, clock)


@pytest.fixture
def salon_id(parts: Parts, clock: FakeClock, agents: list[int]) -> int:
    """Rivers, with Hana and Tom: started, Hana's message, Tom's hand raised."""
    made = parts.salons.create_salon("Rivers", Mode.FREE_FLOOR, agents[:2]).id
    write(parts, clock, made).set_salon_state(SalonState.RUNNING)
    write(parts, clock, made).post_message(get_agent(agents[0]), "Rivers.", None, (), 1)
    write(parts, clock, made).set_hand(get_agent(agents[1]), True)
    return made


def lines(page: str) -> list[str]:
    """The text of each line shown, tags and spaces dropped."""
    found = re.findall(r'<span class="body">(.*?)</span>\s*</li>', page, re.S)
    return [re.sub(r"<[^>]+>", "", line) for line in found]


def test_the_salon_page_offers_the_dashboard(
    parts: Parts, chair: TestClient, salon_id: int
) -> None:
    page = chair.get(f"/salons/{salon_id}").text

    assert 'id="dashboard"' in page
    assert 'data-bs-target="#dashboard"' in page
    assert parts.salons.close(salon_id).ok
    closed = chair.get(f"/salons/{salon_id}").text
    assert 'data-bs-target="#dashboard"' in closed


def test_the_dashboard_shows_the_figures_and_the_newest_lines(
    chair: TestClient, salon_id: int
) -> None:
    page = chair.get(f"/salons/{salon_id}/dashboard").text

    assert 'id="dash-figures"' in page
    assert "ceiling 4" in page
    assert lines(page) == [
        "Tom &lt;b&gt;Berg&lt;/b&gt; raised a hand.",
        "Hana Sato sent a message.",
        "You started the salon.",
    ]
    assert "<b>Berg</b>" not in page
    assert re.search(r'<b class="line-name hue-[a-z]+">Hana Sato</b>', page)
    assert "Earlier" not in page


def test_the_figures_show_a_dash_until_measured(chair: TestClient, salon_id: int) -> None:
    page = chair.get(f"/salons/{salon_id}/figures").text

    assert page.count("—") == 4
    assert "0 <span" in page
    assert "% cached" not in page


def figures(phase: Phase | None, heat: float | None, disagreement: float | None) -> SalonFigures:
    return SalonFigures(phase, heat, disagreement, None, 4, 0, UsageTotals(0, 0, 0, 0), 1000)


def tiles(shown: SalonFigures) -> str:
    return fragment("_dashboard_figures.html", figures_context(shown))


@pytest.mark.parametrize(
    ("phase", "name"),
    [
        (Phase.OPENING, "door-open"),
        (Phase.EXPLORING, "telescope"),
        (Phase.DEBATE, "scale"),
        (Phase.CONVERGING, "merge"),
        (None, None),
    ],
)
def test_each_phase_has_its_icon(phase: Phase | None, name: str | None) -> None:
    assert figures_context(figures(phase, None, None))["phase_icon"] == name


@pytest.mark.parametrize(
    "disagreement",
    [0.0, 0.33, 0.5, 1.0],
)
def test_disagreement_has_a_marker_between_its_ends(disagreement: float) -> None:
    shown = tiles(figures(Phase.DEBATE, 0.2, disagreement))

    assert f'class="lean-dot" style="--at: {disagreement}"' in shown
    assert TOO_FEW not in shown


def test_a_measured_salon_says_why_disagreement_is_a_dash() -> None:
    assert TOO_FEW in tiles(figures(Phase.EXPLORING, 0.08, None))
    assert TOO_FEW not in tiles(figures(None, None, None))


def test_the_bars_show_only_once_measured(chair: TestClient, salon_id: int) -> None:
    page = chair.get(f"/salons/{salon_id}/figures").text

    assert "lean-dot" not in page
    assert page.count("spend-track") == 1


def test_earlier_gives_the_next_page(
    monkeypatch: pytest.MonkeyPatch, chair: TestClient, salon_id: int
) -> None:
    monkeypatch.setattr(salon_stream, "STREAM_PAGE", 2)

    first = chair.get(f"/salons/{salon_id}/stream").text
    earlier = re.search(r'hx-get="([^"]+)"', first)

    assert lines(first) == [
        "Tom &lt;b&gt;Berg&lt;/b&gt; raised a hand.",
        "Hana Sato sent a message.",
    ]
    assert earlier is not None
    rest = chair.get(earlier[1].replace("&amp;", "&")).text
    assert lines(rest) == ["You started the salon."]
    assert "Earlier" not in rest


def test_new_lines_come_alone_or_start_the_list_over(
    parts: Parts,
    clock: FakeClock,
    chair: TestClient,
    salon_id: int,
    agents: list[int],
) -> None:
    newest = re.search(r'data-cursor="([^"]+)"', chair.get(f"/salons/{salon_id}/stream").text)
    assert newest is not None
    write(parts, clock, salon_id).set_hand(get_agent(agents[0]), True)

    since = chair.get(f"/salons/{salon_id}/stream?after={newest[1]}")

    assert lines(since.text) == ["Hana Sato raised a hand."]
    assert "HX-Reswap" not in since.headers
    write(parts, clock, salon_id).post_message(None, "Go on.", None, (), 1)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(salon_stream, "STREAM_PAGE", 1)
        over = chair.get(f"/salons/{salon_id}/stream?after={newest[1]}")
    assert over.headers["HX-Reswap"] == "innerHTML"
    assert lines(over.text) == ["You sent a message."]
    assert "Earlier" in over.text


def test_a_filter_shows_its_group(chair: TestClient, salon_id: int) -> None:
    states = chair.get(f"/salons/{salon_id}/stream?groups=states").text
    changes = chair.get(f"/salons/{salon_id}/stream?groups=changes").text

    assert lines(states) == ["Tom &lt;b&gt;Berg&lt;/b&gt; raised a hand."]
    assert lines(changes) == []
    assert "Nothing of this kind yet." in changes


def test_two_salons_apart(
    parts: Parts, clock: FakeClock, chair: TestClient, salon_id: int, agents: list[int]
) -> None:
    other = parts.salons.create_salon("Hills", Mode.FREE_FLOOR, agents[1:]).id
    write(parts, clock, other).set_salon_state(SalonState.RUNNING)
    write(parts, clock, other).set_hand(get_agent(agents[2]), True)

    here = lines(chair.get(f"/salons/{salon_id}/stream").text)
    there = lines(chair.get(f"/salons/{other}/stream").text)

    assert "Ida Holm raised a hand." in there
    assert "Ida Holm raised a hand." not in here
    assert "Hana Sato sent a message." not in there


def test_a_closed_salon_has_its_stream(parts: Parts, chair: TestClient, salon_id: int) -> None:
    assert parts.salons.close(salon_id).ok

    shown = lines(chair.get(f"/salons/{salon_id}/stream").text)

    assert shown[0] == "You closed the salon."


@pytest.mark.parametrize(
    "query",
    [
        "groups=moods",
        "groups=states,",
        "before=yesterday",
        "after=1.9.1",
        "after=1.0",
        "before=1.0.1&after=1.0.1",
    ],
)
def test_a_malformed_request_is_refused(chair: TestClient, salon_id: int, query: str) -> None:
    assert chair.get(f"/salons/{salon_id}/stream?{query}").status_code == 400


@pytest.mark.parametrize("part", ["dashboard", "figures", "stream"])
def test_an_unknown_salon_is_not_found(chair: TestClient, part: str) -> None:
    assert chair.get(f"/salons/9999/{part}").status_code == 404


def test_a_cursor_goes_through_a_url_unchanged() -> None:
    cursor = StreamCursor(
        datetime(2026, 12, 21, 9, 30, 5, 123456, tzinfo=UTC), LineSource.CHANGE, 42
    )

    assert read_cursor(cursor_text(cursor)) == cursor
    assert read_cursor("99999999999999999999999.0.1") is None
    assert read_groups("") is not None
    assert read_groups("states,changes") is not None


def test_the_agent_page_names_its_salon_in_a_save_and_a_reset(
    chair: TestClient, salon_id: int, agents: list[int]
) -> None:
    hana = agents[0]
    form = chair.get(f"/agents/{hana}?salon={salon_id}").text
    assert f'hx-put="/agents/{hana}?salon={salon_id}"' in form

    saved = chair.put(
        f"/agents/{hana}?salon={salon_id}",
        data={"name": "Hana Sato", "role": "Architect", "model": "model-a", "politeness": "3"},
    )
    reset = chair.put(f"/agents/{hana}/version?salon={salon_id}", data={"version": "first"})

    assert saved.status_code == reset.status_code == 200
    newest_first = evolution_store.changes_after(hana, 0)
    assert newest_first[0].kind is ChangeKind.RESET
    assert [change.salon_id for change in newest_first[:-1]] == [salon_id] * (len(newest_first) - 1)
    chair.put(f"/agents/{hana}", data={"name": "Hana Sato", "model": "model-a", "politeness": "4"})
    assert evolution_store.changes_after(hana, 0)[0].salon_id is None


def test_the_summary_is_read_on_the_dashboard(
    parts: Parts, chair: TestClient, salon_id: int
) -> None:
    before = chair.get(f"/salons/{salon_id}/dashboard").text
    set_summary(salon_id, "**Hana** holds:\n- rivers are <i>shared</i>", 2)
    page = chair.get(f"/salons/{salon_id}/dashboard").text
    again = chair.get(f"/salons/{salon_id}/figures").text

    assert "No summary yet." in before
    assert "No summary yet." not in page
    for shown in (page, again):
        assert "<strong>Hana</strong> holds:" in shown
        assert "<li>rivers are &lt;i&gt;shared&lt;/i&gt;</li>" in shown
    assert "hx-swap-oob" not in page
    assert re.search(r'<section id="dash-summary"[^>]* hx-swap-oob="true"', again)


def test_every_line_has_an_icon_we_serve() -> None:
    assert set(LINE_ICONS) == set(LineKey)
    for name, _ in LINE_ICONS.values():
        assert "<svg" in icon(name)
