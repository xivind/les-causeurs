"""The web app over in-memory parts: the gate, the screens, and their toasts."""

import json
import re
from pathlib import Path

import pytest
from factories import T0
from fakes import FakeClock, FakeModelClient
from fastapi.testclient import TestClient
from web_rigs import HTMX, PASSWORD, parts_over_a_file, sign_in, toast

from causeurs.catalog.specs import CATALOG
from causeurs.facts.enums import Mode, SalonState, UsageKind
from causeurs.llm.client import ModelCallError
from causeurs.store.salon import NewUsage, record_usage, set_state
from causeurs.store.settings import overrides
from causeurs.texts.agents import FIELD_LABELS
from causeurs.web.app import create_app
from causeurs.web.session import COOKIE
from causeurs.wiring import Parts

LIMITS = {
    "max_agents": "6",
    "token_cap": "200000",
    "conversation_max_tokens": "3000",
    "summary_max_tokens": "600",
}
GATED = (
    ("GET", "/salons"),
    ("GET", "/salons/new"),
    ("POST", "/salons"),
    ("GET", "/salons/1"),
    ("PUT", "/salons/1/state"),
    ("PUT", "/salons/1/floor"),
    ("GET", "/salons/1/events"),
    ("GET", "/salons/1/dashboard"),
    ("GET", "/salons/1/figures"),
    ("GET", "/salons/1/stream"),
    ("POST", "/salons/1/messages"),
    ("POST", "/salons/1/messages/1/reactions"),
    ("PUT", "/salons/1/settings/goal"),
    ("GET", "/salons/1/cast"),
    ("POST", "/salons/1/cast"),
    ("PUT", "/salons/1/cast/1"),
    ("DELETE", "/salons/1"),
    ("GET", "/agents"),
    ("POST", "/agents"),
    ("GET", "/agents/new"),
    ("GET", "/agents/1"),
    ("PUT", "/agents/1"),
    ("DELETE", "/agents/1"),
    ("POST", "/agents/1/copies"),
    ("GET", "/agents/1/log"),
    ("PUT", "/agents/1/version"),
    ("POST", "/model-tests/agent"),
    ("POST", "/model-tests/guard"),
    ("POST", "/model-tests/rapporteur"),
    ("GET", "/settings"),
    ("GET", "/settings/guardrails"),
    ("GET", "/settings/modes"),
    ("GET", "/settings/modes/babylon"),
    ("DELETE", "/settings/modes/babylon/values"),
    ("PUT", "/settings/rapporteur/model"),
    ("PUT", "/settings/rapporteur/effort"),
    ("PUT", "/settings/values/guard.hate"),
    ("DELETE", "/settings/values/guard.hate"),
    ("DELETE", "/session"),
)
OPEN_FILES = ("/favicon.svg", "/apple-touch-icon.png", "/static/css/app.css")
FIRST = {"version": "first"}


def an_agent(chair: TestClient, name: str = "Hana Sato") -> int:
    response = chair.post("/agents", data={"name": name, "model": "model-a"}, headers=HTMX)
    assert response.status_code == 200
    return int(response.headers["HX-Push-Url"].rsplit("/", 1)[1])


def test_the_landing_page_is_open_and_asks_for_the_password(web: TestClient) -> None:
    response = web.get("/")

    assert response.status_code == 200
    assert 'name="password"' in response.text
    assert "Les Causeurs" in response.text


def test_the_files_the_landing_page_needs_are_open(web: TestClient) -> None:
    for path in OPEN_FILES:
        assert web.get(path).status_code == 200, path


def test_the_browser_asks_whether_a_static_file_is_still_current(web: TestClient) -> None:
    first = web.get("/static/js/app.js")
    again = web.get("/static/js/app.js", headers={"If-None-Match": first.headers["etag"]})

    assert first.headers["cache-control"] == again.headers["cache-control"] == "no-cache"
    assert again.status_code == 304


def test_every_other_route_needs_a_session(web: TestClient) -> None:
    for method, path in GATED:
        response = web.request(method, path)
        assert response.status_code == 303, (method, path)
        assert response.headers["location"] == "/", (method, path)


def test_the_api_documentation_is_not_served(web: TestClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert web.get(path).status_code == 404, path


def test_htmx_without_a_session_is_told_to_go_to_the_landing_page(web: TestClient) -> None:
    response = web.get("/agents", headers=HTMX)

    assert response.status_code == 401
    assert response.headers["HX-Redirect"] == "/"


def test_a_wrong_password_stays_on_the_landing_page(web: TestClient) -> None:
    response = web.post("/session", data={"password": "open sesame "})

    assert response.status_code == 401
    assert "Wrong password." in response.text
    assert COOKIE not in response.cookies


def test_the_right_password_sets_the_session_cookie(web: TestClient) -> None:
    response = web.post("/session", data={"password": PASSWORD})

    assert response.status_code == 303
    assert response.headers["location"] == "/salons"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Max-Age=2592000" in cookie
    assert "Path=/" in cookie
    assert "Secure" not in cookie


def test_signed_in_the_landing_page_goes_to_the_salons(chair: TestClient) -> None:
    response = chair.get("/")

    assert response.status_code == 303
    assert response.headers["location"] == "/salons"


def test_logging_out_ends_the_session(chair: TestClient) -> None:
    response = chair.delete("/session", headers=HTMX)

    assert response.status_code == 204
    assert response.headers["HX-Redirect"] == "/"
    assert chair.get("/agents").status_code == 303


def test_a_forged_cookie_is_refused(web: TestClient) -> None:
    web.cookies.set(COOKIE, "1.forged")

    assert web.get("/agents").status_code == 303


def test_no_agents_yet_invites_the_first(chair: TestClient) -> None:
    response = chair.get("/agents")

    assert response.status_code == 200
    assert "No agents yet." in response.text
    assert 'href="/agents/new"' in response.text


def test_the_new_agent_page_offers_the_model_list(chair: TestClient) -> None:
    response = chair.get("/agents/new")

    assert response.status_code == 200
    assert "New agent" in response.text
    assert '<option value="model-a"' in response.text
    assert '<option value="model-b"' in response.text


def test_without_a_model_list_the_model_is_typed(tmp_path: Path) -> None:
    client = FakeModelClient(model_list=ModelCallError("down"))
    parts = parts_over_a_file(tmp_path, client, FakeClock())
    with TestClient(create_app(parts=parts), follow_redirects=False) as web:
        sign_in(web)
        response = web.get("/agents/new")

    assert '<input id="f-model"' in response.text
    assert "Type the model's name instead." in response.text


def test_creating_an_agent_lists_it_and_says_so(chair: TestClient) -> None:
    response = chair.post("/agents", data={"name": "Hana Sato", "model": "model-a"}, headers=HTMX)

    assert response.status_code == 200
    assert toast(response) == {"kind": "ok", "text": "Hana Sato is created."}
    assert response.headers["HX-Push-Url"].startswith("/agents/")
    listed = chair.get("/agents").text
    assert "Hana Sato" in listed
    assert "In no salon" in listed


def test_a_refused_field_is_marked_and_the_entries_kept(chair: TestClient) -> None:
    data = {"name": "Hana Sato", "model": "", "temperature": "3", "role": "Architect"}
    response = chair.post("/agents", data=data, headers=HTMX)

    assert response.status_code == 200
    assert toast(response) == {"kind": "warning", "text": "Not saved: check the marked fields."}
    assert "HX-Push-Url" not in response.headers
    assert 'value="Architect"' in response.text
    assert 'value="3"' in response.text
    assert response.text.count('aria-invalid="true"') == 2


def test_a_taken_name_is_refused(chair: TestClient) -> None:
    an_agent(chair)
    response = chair.post("/agents", data={"name": "hana sato", "model": "model-a"}, headers=HTMX)

    assert toast(response)["kind"] == "warning"
    assert "Another agent is already called hana sato." in response.text


def test_saving_logs_the_change_and_says_so(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    response = chair.put(
        f"/agents/{agent_id}", data={"name": "Hana Sato", "politeness": "2"}, headers=HTMX
    )

    assert toast(response) == {"kind": "ok", "text": "Hana Sato is saved."}
    log = chair.get(f"/agents/{agent_id}/log").text
    assert "Politeness" in log
    assert "The first record: the agent as you defined it." in log


def test_a_saved_field_answers_with_what_it_changes_on_the_page(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    saved = chair.put(f"/agents/{agent_id}", data={"name": "Ida Holm"}, headers=HTMX).text

    assert "<title>Ida Holm · Les Causeurs</title>" in saved
    assert 'id="agent-who"' in saved
    assert "Delete Ida Holm?" in saved
    assert '<div id="name-said" class="said" hx-swap-oob="true"></div>' in saved
    assert "politeness-said" not in saved
    assert "<input" not in saved


def test_a_refused_field_says_why_and_the_agent_stays(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    before = chair.get(f"/agents/{agent_id}").text
    refused = chair.put(f"/agents/{agent_id}", data={"temperature": "3"}, headers=HTMX)

    assert toast(refused) == {"kind": "warning", "text": "Not saved: check the marked fields."}
    assert 'id="temperature-said"' in refused.text
    assert 'class="err small"' in refused.text
    assert chair.get(f"/agents/{agent_id}").text == before


def test_an_agent_saves_by_field_and_a_new_one_by_its_button(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    page = chair.get(f"/agents/{agent_id}").text
    new = chair.get("/agents/new").text

    assert page.count(f'hx-put="/agents/{agent_id}" ') == len(FIELD_LABELS)  # the memory's too
    assert "Save agent" not in page
    assert '<form id="builder"' not in page
    assert "hx-put" not in new
    assert '<form id="builder"' in new
    assert "Create agent" in new
    assert "data-unsaved" not in new


def test_a_refused_new_agent_is_still_unsaved(chair: TestClient) -> None:
    refused = chair.post("/agents", data={"name": "Hana Sato", "model": ""}, headers=HTMX)

    assert "data-unsaved" in refused.text


def test_the_agent_page_resets_the_whole_agent_and_stays(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    chair.put(f"/agents/{agent_id}", data={"role": "Judge"}, headers=HTMX)
    page = chair.get(f"/agents/{agent_id}").text
    reset = chair.put(f"/agents/{agent_id}/version", data={**FIRST, "from": "agent"}, headers=HTMX)

    assert f'hx-put="/agents/{agent_id}/version"' in page
    assert '"from": "agent"' in page
    assert toast(reset) == {"kind": "ok", "text": "Hana Sato is back to the first record."}
    assert 'id="builder"' in reset.text
    assert "Judge" not in reset.text


def test_saving_nothing_new_says_so(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    response = chair.put(f"/agents/{agent_id}", data={"name": "Hana Sato"}, headers=HTMX)

    assert toast(response) == {"kind": "ok", "text": "Nothing to save: Hana Sato is as it was."}


def test_the_log_filters_by_author(chair: TestClient) -> None:
    agent_id = an_agent(chair)

    by_agent = chair.get(f"/agents/{agent_id}/log?by=agent").text
    by_you = chair.get(f"/agents/{agent_id}/log?by=you").text

    assert "No records by Hana yet: so far only you have changed it." in by_agent
    assert "The first record" in by_you


def test_reset_returns_to_the_first_record(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    chair.put(f"/agents/{agent_id}", data={"name": "Hana Sato", "politeness": "2"}, headers=HTMX)

    first = chair.put(f"/agents/{agent_id}/version", data=FIRST, headers=HTMX)
    second = chair.put(f"/agents/{agent_id}/version", data=FIRST, headers=HTMX)

    assert toast(first) == {"kind": "ok", "text": "Hana Sato is back to the first record."}
    assert "Reset to the first record." in first.text
    assert toast(second) == {"kind": "warning", "text": "Hana Sato is already as first defined."}


def test_an_agent_goes_back_to_no_other_version(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    chair.put(f"/agents/{agent_id}", data={"name": "Hana Sato", "politeness": "2"}, headers=HTMX)

    for data in ({}, {"version": "2"}):
        refused = chair.put(f"/agents/{agent_id}/version", data=data, headers=HTMX)
        assert refused.status_code == 422
    assert "Reset to the first record." not in chair.get(f"/agents/{agent_id}/log").text


def test_the_reset_buttons_name_their_routes(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    log = chair.get(f"/agents/{agent_id}/log").text
    mode = chair.get("/settings/modes/babylon").text

    assert f'hx-put="/agents/{agent_id}/version" hx-vals=\'{{"version": "first"}}\'' in log
    assert 'hx-delete="/settings/modes/babylon/values"' in mode


def test_duplicating_opens_the_copy(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    response = chair.post(f"/agents/{agent_id}/copies", headers=HTMX)

    assert toast(response)["kind"] == "ok"
    assert toast(response)["text"].endswith(" is made from Hana Sato's first record.")
    assert response.headers["HX-Push-Url"] != f"/agents/{agent_id}"


def test_deleting_an_agent_returns_to_the_list(chair: TestClient) -> None:
    agent_id = an_agent(chair)
    response = chair.delete(f"/agents/{agent_id}", headers=HTMX)

    assert toast(response) == {"kind": "ok", "text": "Hana Sato is deleted."}
    assert response.headers["HX-Push-Url"] == "/agents"
    assert "No agents yet." in response.text


def test_an_agent_in_a_salon_is_not_deleted_and_the_page_stays(
    chair: TestClient, parts: Parts
) -> None:
    agent_id = an_agent(chair)
    parts.salons.create_salon("A topic", Mode.FREE_FLOOR, [agent_id])

    response = chair.delete(f"/agents/{agent_id}", headers=HTMX)

    assert toast(response) == {
        "kind": "warning",
        "text": "Hana Sato is in a salon. Delete that salon first.",
    }
    assert response.headers["HX-Reswap"] == "none"
    assert "In 1 salon" in chair.get("/agents").text


def test_an_unknown_agent_is_a_404_page(chair: TestClient) -> None:
    for path in ("/agents/99", "/agents/99/log"):
        response = chair.get(path)
        assert response.status_code == 404, path
        assert "No agent here: it may have been deleted." in response.text


def test_agent_text_is_escaped(chair: TestClient) -> None:
    agent_id = an_agent(chair, "Hana <b>Sato</b>")

    page = chair.get(f"/agents/{agent_id}").text

    assert "<b>Sato</b>" not in page
    assert "Hana &lt;b&gt;Sato&lt;/b&gt;" in page


def a_salon(
    chair: TestClient,
    topic: str = "Who owns a river?",
    goal: str = "",
    cast: list[int] | None = None,
) -> int:
    """A salon made through the screens, of two new agents unless a cast is given; its id."""
    ids = cast or [an_agent(chair, "Hana Sato"), an_agent(chair, "Tom Berg")]
    data = {"topic": topic, "goal": goal, "mode": "montaigne"}
    form = {**data, **LIMITS, "cast": [str(agent_id) for agent_id in ids]}
    response = chair.post("/salons", data=form, headers=HTMX)
    assert response.status_code == 200
    return int(response.headers["HX-Push-Url"].rsplit("/", 1)[1])


def archive(chair: TestClient, salon_id: int) -> None:
    for state in ("closed", "archived"):
        assert chair.put(
            f"/salons/{salon_id}/state", data={"state": state}, headers=HTMX
        ).is_success


def test_no_salons_yet_asks_for_agents_first(chair: TestClient) -> None:
    response = chair.get("/salons")

    assert response.status_code == 200
    assert "No salons yet." in response.text
    assert "Make an agent first" in response.text
    assert 'href="/salons/new"' not in response.text


def test_with_two_agents_the_overview_offers_a_new_salon(chair: TestClient) -> None:
    an_agent(chair, "Hana Sato")
    an_agent(chair, "Tom Berg")

    response = chair.get("/salons")

    assert "No salons yet." in response.text
    assert 'href="/salons/new"' in response.text
    assert "Make an agent first" not in response.text


def test_the_new_salon_page_offers_the_cast_the_modes_and_the_defaults(chair: TestClient) -> None:
    hana = an_agent(chair, "Hana Sato")

    response = chair.get("/salons/new")

    assert response.status_code == 200
    assert f'name="cast" value="{hana}"' in response.text
    for mode in ("babylon", "free_floor", "town_hall", "montaigne", "chair_led"):
        assert f'name="mode" value="{mode}"' in response.text
    assert 'name="max_agents" class="field body num" inputmode="numeric" value="6"' in response.text
    assert 'value="500000"' in response.text
    assert "2 to 20. Default 6." in response.text
    assert "10,000 to 10,000,000. Default 500,000." in response.text
    assert (
        'name="conversation_max_tokens" class="field body num" inputmode="numeric" value="3000"'
        in (response.text)
    )
    assert "the older part is summed up. 2,000 to 8,000. Default 3,000." in response.text
    assert "summary may take. 200 to 2,000. Default 600." in response.text


def test_creating_a_salon_opens_it_and_lists_it(chair: TestClient) -> None:
    hana, tom = an_agent(chair, "Hana Sato"), an_agent(chair, "Tom Berg")
    data = {"topic": "Who owns a river?", "goal": "A map", "mode": "montaigne"}
    form = {**data, **LIMITS, "cast": [str(hana), str(tom)]}

    response = chair.post("/salons", data=form, headers=HTMX)

    assert toast(response) == {"kind": "ok", "text": "Who owns a river? is created."}
    salon_id = int(response.headers["HX-Push-Url"].rsplit("/", 1)[1])
    assert "Who owns a river?" in response.text
    assert "Montaigne" in response.text
    assert "0 of 200,000 tokens" in response.text
    overview = chair.get("/salons").text
    assert f'href="/salons/{salon_id}"' in overview
    assert "Paused" in overview
    assert "2 agents" in overview


@pytest.mark.parametrize(
    ("used", "level"),
    [
        (0, ""),
        (149_999, ""),
        (150_000, " spend-warning"),
        (179_999, " spend-warning"),
        (180_000, " spend-error"),
        (250_000, " spend-error"),
    ],
)
def test_the_token_bar_warns_at_75_and_90_percent(chair: TestClient, used: int, level: str) -> None:
    hana = an_agent(chair, "Hana Sato")
    salon_id = a_salon(chair, cast=[hana, an_agent(chair, "Tom Berg")])
    record_usage(salon_id, NewUsage(hana, UsageKind.SPEAKING, used, 0, 0, T0))

    for path in ("/salons", f"/salons/{salon_id}"):
        shown = chair.get(path).text
        assert f'<div class="spend-fill{level}"' in shown, path
        assert f"{used:,} of 200,000 tokens" in shown, path


def the_poll(shown: str) -> tuple[str, str]:
    """The element that asks for the tiles again, and the address it asks."""
    poll = re.search(r'<div id="tiles-poll" hx-get="([^"]+)" [^>]*>', shown)
    assert poll is not None
    return poll[0], poll[1]


def test_the_overview_keeps_its_tiles_current(chair: TestClient) -> None:
    salon_id = a_salon(chair)
    poll, address = the_poll(chair.get("/salons").text)

    set_state(salon_id, SalonState.RUNNING)
    after = chair.get(address, headers=HTMX)

    assert f'hx-select-oob="#tile-top-{salon_id},#tile-foot-{salon_id}"' in poll
    assert 'hx-select="#tiles-poll"' in poll
    assert 'hx-swap="outerHTML"' in poll
    assert after.status_code == 200
    top = after.text[after.text.index(f'id="tile-top-{salon_id}"') :]
    assert "Running" in top[: top.index(f'id="tile-foot-{salon_id}"')]


def test_the_overview_asks_only_while_its_tab_is_seen(chair: TestClient) -> None:
    a_salon(chair)

    poll, _ = the_poll(chair.get("/salons").text)

    assert 'hx-trigger="every 5s [!document.hidden]"' in poll


def test_tiles_that_are_the_same_are_not_sent_again(chair: TestClient) -> None:
    salon_id = a_salon(chair)
    _, address = the_poll(chair.get("/salons").text)

    same = chair.get(address, headers=HTMX)
    set_state(salon_id, SalonState.RUNNING)
    changed = chair.get(address, headers=HTMX)
    _, next_address = the_poll(changed.text)
    same_again = chair.get(next_address, headers=HTMX)

    assert (same.status_code, same.content) == (204, b"")
    assert changed.status_code == 200
    assert next_address != address
    assert same_again.status_code == 204


def test_changed_tiles_come_without_the_rest_of_the_page(chair: TestClient) -> None:
    a_salon(chair)

    sent = chair.get("/salons/tiles", headers=HTMX).text

    assert "tile-top" in sent
    assert "<html" not in sent
    assert "<nav" not in sent
    assert "Who owns a river?" not in sent


def test_an_empty_overview_asks_for_nothing(chair: TestClient) -> None:
    assert "every 5s" not in chair.get("/salons").text


def test_a_refused_salon_marks_its_fields_and_keeps_the_entries(chair: TestClient) -> None:
    hana = an_agent(chair, "Hana Sato")
    form = {"topic": "Kept", "mode": "", **LIMITS}

    response = chair.post("/salons", data={**form, "cast": [str(hana)]}, headers=HTMX)

    assert toast(response) == {"kind": "warning", "text": "Not created: check the marked fields."}
    assert "HX-Push-Url" not in response.headers
    assert "A salon needs at least 2 agents." in response.text
    assert "Pick a mode." in response.text
    assert 'value="Kept"' in response.text
    assert f'name="cast" value="{hana}" checked' in response.text


def test_close_archive_restore_and_delete(chair: TestClient) -> None:
    salon_id = a_salon(chair)
    state = f"/salons/{salon_id}/state"

    closed = chair.put(state, data={"state": "closed"}, headers=HTMX)
    archived = chair.put(state, data={"state": "archived"}, headers=HTMX)
    in_the_archive = chair.get("/salons").text
    restored = chair.put(state, data={"state": "closed"}, headers=HTMX)
    deleted = chair.delete(f"/salons/{salon_id}", headers=HTMX)

    assert toast(closed) == {"kind": "ok", "text": "Who owns a river? closed."}
    assert toast(archived) == {"kind": "ok", "text": "Who owns a river? is archived."}
    assert "Archived: read-only." in archived.text
    assert "Archived salons" in in_the_archive
    assert "No open salons." in in_the_archive
    assert toast(restored) == {
        "kind": "ok",
        "text": "Who owns a river? is restored: it is closed again.",
    }
    assert toast(deleted) == {"kind": "ok", "text": "Who owns a river? is deleted."}
    assert deleted.headers["HX-Push-Url"] == "/salons"
    assert "No salons yet." in deleted.text


def test_a_refused_move_leaves_the_page_as_it_is(chair: TestClient) -> None:
    salon_id = a_salon(chair)

    response = chair.put(f"/salons/{salon_id}/state", data={"state": "archived"}, headers=HTMX)

    assert toast(response) == {
        "kind": "warning",
        "text": "Only a closed salon can be archived. Close Who owns a river? first.",
    }
    assert response.headers["HX-Reswap"] == "none"


def test_moves_from_the_archive_keep_it_open(chair: TestClient) -> None:
    cast = [an_agent(chair, "Hana Sato"), an_agent(chair, "Tom Berg")]
    first, second = a_salon(chair, "First", cast=cast), a_salon(chair, "Second", cast=cast)
    archive(chair, first)
    archive(chair, second)
    overview = {"state": "closed", "view": "overview"}

    shut = chair.get("/salons").text
    restored = chair.put(f"/salons/{first}/state", data=overview, headers=HTMX)
    deleted = chair.delete(f"/salons/{first}", params={"view": "overview"}, headers=HTMX)

    assert '<details class="archive">' in shut
    assert '<details class="archive" open>' in restored.text
    assert '<details class="archive" open>' in deleted.text


def test_an_unknown_state_is_refused(chair: TestClient) -> None:
    salon_id = a_salon(chair)

    assert chair.put(f"/salons/{salon_id}/state", data={"state": "asleep"}).status_code == 422


def test_an_unknown_salon_is_a_404_page(chair: TestClient) -> None:
    for method, path in (
        ("GET", "/salons/99"),
        ("PUT", "/salons/99/state"),
        ("DELETE", "/salons/99"),
    ):
        response = chair.request(
            method, path, data={"state": "archived"} if method == "PUT" else None
        )
        assert response.status_code == 404, path
        assert "No salon here: it may have been deleted." in response.text


def test_salon_text_is_escaped(chair: TestClient) -> None:
    salon_id = a_salon(chair, topic="A <b>river</b>", goal="<i>map</i>")

    for path in ("/salons", f"/salons/{salon_id}"):
        page = chair.get(path).text
        assert "<b>river</b>" not in page, path
        assert "A &lt;b&gt;river&lt;/b&gt;" in page, path
        assert "&lt;i&gt;map&lt;/i&gt;" in page, path


MODES = ("babylon", "free_floor", "town_hall", "montaigne", "chair_led")
SECTIONS = ("rapporteur", "calls", "agents", "salons", "guardrails")
MENTION = "/settings/values/mode.free_floor.mention_bonus"


def asked(response: object) -> dict[str, str]:
    """The question the confirm dialog is told to ask."""
    headers = response.headers  # type: ignore[attr-defined]  # an httpx Response
    found: dict[str, str] = json.loads(headers["HX-Trigger-After-Settle"])["ask"]
    return found


def rows_on(page: str) -> list[str]:
    return re.findall(r'<div id="(s-[^"]+)" class="setting', page)


def test_the_settings_open_on_their_first_section_and_mode(chair: TestClient) -> None:
    assert chair.get("/settings").headers["location"] == "/settings/rapporteur"
    assert chair.get("/settings/modes").headers["location"] == "/settings/modes/babylon"


def test_every_setting_is_shown_in_one_place(chair: TestClient) -> None:
    shown = [row for name in SECTIONS for row in rows_on(chair.get(f"/settings/{name}").text)]
    shared = {"engagement", "arc"}
    for number, mode in enumerate(MODES):
        rows = rows_on(chair.get(f"/settings/modes/{mode}").text)
        own = [row for row in rows if row.split("-")[1] not in shared]
        assert all(row.startswith(f"s-mode-{mode}-") for row in own)
        shown += rows if number == 0 else own

    expected = ["s-" + spec.key.replace(".", "-") for spec in CATALOG]
    assert sorted(shown) == sorted(
        [*expected, *(f"s-rapporteur-{field}" for field in ("model", "temperature", "effort"))]
    )


def test_a_mode_shows_who_speaks_before_the_arc(chair: TestClient) -> None:
    page = chair.get("/settings/modes/free_floor").text
    floor, rest = page.split("The arc</h2>")
    arc, shared = rest.split("Same in every mode")

    assert len(rows_on(floor)) == 20
    assert rows_on(arc)[:2] == ["s-mode-free_floor-glasl_ceiling", "s-mode-free_floor-patience"]
    assert len(rows_on(shared)) == 24
    assert "By score" in floor
    assert "1 to 6; above 5 asks you to confirm · default 4" in arc


def test_every_dropdown_draws_our_own_arrow(chair: TestClient) -> None:
    for path, count in (("/settings/agents", 2), ("/agents/new", 2)):
        page = chair.get(path).text
        assert page.count("<select") == page.count('<span class="select"><select') == count
        assert len(re.findall(r"</select><svg[^>]*>.*?</svg></span>", page)) == count


def test_a_field_holds_the_raw_value(chair: TestClient) -> None:
    page = chair.get("/settings/agents").text

    assert 'value="100000"' in page
    assert "1,000 to 10,000,000 · default 100,000" in page


def test_reset_to_default_shows_only_where_a_value_differs(chair: TestClient) -> None:
    before = chair.get("/settings/agents").text
    saved = chair.put("/settings/values/agent.max_tokens", data={"value": "500"}, headers=HTMX)
    page = chair.get("/agents/new").text
    links = re.findall(r'data-reset="f-(\w+)"[^>]*?( hidden)?>Reset to default</button>', page)

    assert "Reset to default" not in before
    assert saved.text.count(">Reset to default</button>") == 1
    badges = re.findall(r'data-changed="f-(\w+)"( hidden)?>Changed</span>', page)
    assert len(links) == 6
    assert {name for name, _ in badges} == {name for name, _ in links}
    assert all(hidden for _, hidden in badges)
    assert all(hidden for _, hidden in links)  # app.js alone shows one


@pytest.mark.parametrize(
    ("field", "value", "default"),
    [("temperature", "0.9", 'value="0.3"'), ("effort", "off", 'value="model_default" selected')],
)
def test_the_rapporteurs_own_settings_go_back_to_their_defaults(
    chair: TestClient, field: str, value: str, default: str
) -> None:
    url = f"/settings/rapporteur/{field}"
    before = chair.get("/settings/rapporteur").text
    saved = chair.put(url, data={"value": value}, headers=HTMX).text
    kept = chair.get("/settings/rapporteur").text
    reset = chair.delete(url, headers=HTMX).text

    assert default in before
    assert "Reset to default" not in before
    assert f'hx-delete="{url}"' in saved
    assert f'hx-delete="{url}"' in kept
    assert default in reset
    assert "Reset to default" not in reset


def test_a_temperature_out_of_range_is_refused(chair: TestClient) -> None:
    answer = chair.put("/settings/rapporteur/temperature", data={"value": "9"}, headers=HTMX)

    assert "Temperature must be from 0 to 2." in answer.text
    assert 'value="0.3"' in chair.get("/settings/rapporteur").text


def test_saving_a_setting_answers_with_its_row_and_reset_takes_it_back(chair: TestClient) -> None:
    saved = chair.put(MENTION, data={"value": "8"}, headers=HTMX)
    reset = chair.delete(MENTION, headers=HTMX)

    assert toast(saved) == {"kind": "ok", "text": "Free floor: Mention is now 8."}
    assert rows_on(saved.text) == ["s-mode-free_floor-mention_bonus"]
    assert 'value="8"' in saved.text
    assert "Changed" in saved.text
    assert f'hx-delete="{MENTION}"' in saved.text
    assert toast(reset) == {
        "kind": "ok",
        "text": "Free floor: Mention is back to its default, 6.",
    }
    assert 'value="6"' in reset.text
    assert "Changed" not in reset.text


def test_a_refused_setting_keeps_the_typed_text_and_says_why(chair: TestClient) -> None:
    response = chair.put(MENTION, data={"value": '"><b>51'}, headers=HTMX)

    assert "HX-Trigger" not in response.headers
    assert "Free floor: Mention must be a number." in response.text
    assert 'aria-invalid="true"' in response.text
    assert 'value="&#34;&gt;&lt;b&gt;51"' in response.text
    assert overrides() == {}


def test_turning_a_guardrail_off_is_asked_about_first(chair: TestClient) -> None:
    url = "/settings/values/guard.hate"

    # An unchecked checkbox sends no value.
    first = chair.put(url, headers=HTMX)
    stored = dict(overrides())
    second = chair.put(url, data={"value": "off", "confirmed": "yes"}, headers=HTMX)
    back = chair.put(url, data={"value": "on"}, headers=HTMX)

    assert asked(first)["title"] == "Turn off the guardrail on hate?"
    assert asked(first)["action"] == "Turn off"
    assert asked(first)["value"] == "off"
    assert asked(first)["url"] == url
    assert asked(first)["row"] in rows_on(first.text)
    assert "HX-Trigger" not in first.headers
    assert " checked" in first.text
    assert stored == {}
    assert toast(second) == {"kind": "ok", "text": "Guardrail: hate is now off."}
    assert " checked" not in second.text
    assert toast(back)["text"] == "Guardrail: hate is back to its default, on."


def test_raising_a_ceiling_above_five_is_asked_about_first(chair: TestClient) -> None:
    url = "/settings/values/mode.babylon.glasl_ceiling"
    chair.put(url, data={"value": "3"}, headers=HTMX)

    first = chair.put(url, data={"value": "6"}, headers=HTMX)
    stored = dict(overrides())
    second = chair.put(url, data={"value": "6", "confirmed": "yes"}, headers=HTMX)

    assert asked(first)["title"] == "Raise the ceiling of Babylon to 6?"
    assert 'value="3"' in first.text
    assert stored == {"mode.babylon.glasl_ceiling": 3}
    assert toast(second) == {"kind": "ok", "text": "Babylon: Glasl ceiling is now 6."}


def test_resetting_a_mode(chair: TestClient) -> None:
    chair.put(MENTION, data={"value": "8"}, headers=HTMX)

    first = chair.delete("/settings/modes/free_floor/values", headers=HTMX)
    second = chair.delete("/settings/modes/free_floor/values", headers=HTMX)

    assert toast(first) == {"kind": "ok", "text": "Free floor is back to its defaults."}
    assert "Changed" not in first.text
    assert toast(second) == {"kind": "warning", "text": "Free floor is already at its defaults."}


def test_the_guard_and_the_rapporteur_pick_from_the_model_list(chair: TestClient) -> None:
    guard = chair.put("/settings/values/guard.model", data={"value": "model-b"}, headers=HTMX)
    none = chair.put("/settings/rapporteur/model", data={"value": ""}, headers=HTMX)
    picked = chair.put("/settings/rapporteur/model", data={"value": "model-a"}, headers=HTMX)

    assert "Each agent&#39;s own model</option>" in chair.get("/settings/guardrails").text
    assert toast(guard) == {"kind": "ok", "text": "Guard model is now model-b."}
    assert '<option value="model-b" selected>' in guard.text
    assert "Pick a model first." in none.text
    assert toast(picked) == {"kind": "ok", "text": "The Rapporteur now uses model-a."}
    assert '<option value="model-a" selected>' in chair.get("/settings/rapporteur").text


def test_the_rapporteurs_effort_is_saved(chair: TestClient) -> None:
    url = "/settings/rapporteur/effort"
    saved = chair.put(url, data={"value": "low"}, headers=HTMX)
    refused = chair.put(url, data={"value": "<b>huge</b>"}, headers=HTMX)

    assert toast(saved) == {"kind": "ok", "text": "The Rapporteur now reasons at: low."}
    assert rows_on(saved.text) == ["s-rapporteur-effort"]
    assert '<option value="low" selected>Low</option>' in saved.text
    assert "HX-Trigger" not in refused.headers
    assert "Reasoning effort must be one of" in refused.text
    assert '<option value="low" selected>' in chair.get("/settings/rapporteur").text


def test_without_a_model_list_the_guard_model_is_typed(tmp_path: Path) -> None:
    client = FakeModelClient(model_list=ModelCallError("down"))
    parts = parts_over_a_file(tmp_path, client, FakeClock())
    with TestClient(create_app(parts=parts), follow_redirects=False) as web:
        sign_in(web)
        web.put("/settings/values/guard.model", data={"value": "<i>m</i>"}, headers=HTMX)
        page = web.get("/settings/guardrails").text

    assert "Type the model's name instead." in page
    assert 'value="&lt;i&gt;m&lt;/i&gt;"' in page
    assert "<i>m</i>" not in page


def test_a_read_only_setting_is_refused(chair: TestClient) -> None:
    url = "/settings/values/arc.window"
    saved = chair.put(url, data={"value": "9"}, headers=HTMX)
    reset = chair.delete(url, headers=HTMX)

    assert "Window is read-only." in saved.text
    assert toast(reset) == {"kind": "warning", "text": "Window is read-only."}
    assert "<input" not in saved.text


def test_unknown_settings_are_a_404_page(chair: TestClient) -> None:
    for method, path in (
        ("GET", "/settings/nonsense"),
        ("GET", "/settings/modes/nonsense"),
        ("DELETE", "/settings/modes/nonsense/values"),
        ("PUT", "/settings/values/nonsense"),
        ("DELETE", "/settings/values/nonsense"),
    ):
        response = chair.request(method, path)
        assert response.status_code == 404, path
        assert "No such settings here." in response.text


def test_the_guards_temperature_says_why_it_is_0(chair: TestClient) -> None:
    url = "/settings/values/guard.temperature"
    why = "0 keeps the guard as steady as it can be: the same message should get the same verdict."
    before = chair.get("/settings/guardrails").text
    saved = chair.put(url, data={"value": "1"}, headers=HTMX).text
    reset = chair.delete(url, headers=HTMX).text

    assert "0 to 2 · default 0<" in before
    for shown in (before, saved, reset):
        assert why in shown
    assert f'hx-delete="{url}"' in saved
    assert ">Changed<" in saved
    assert f'hx-delete="{url}"' not in before + reset
