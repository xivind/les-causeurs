"""The web app over in-memory parts: the gate, the agent screens, and the toasts they send."""

import json
import random
from collections.abc import Iterator
from pathlib import Path

import pytest
from fakes import FakeClock, FakeModelClient
from fastapi.testclient import TestClient

from causeurs.facts.enums import Mode
from causeurs.llm.client import ModelCallError
from causeurs.store import init_db
from causeurs.web.app import create_app
from causeurs.web.session import COOKIE
from causeurs.wiring import Parts, build_in_memory

PASSWORD = "open sesame"
GATED = (
    ("GET", "/agents"),
    ("POST", "/agents"),
    ("GET", "/agents/new"),
    ("GET", "/agents/1"),
    ("PUT", "/agents/1"),
    ("DELETE", "/agents/1"),
    ("POST", "/agents/1/copies"),
    ("GET", "/agents/1/log"),
    ("POST", "/agents/1/reset"),
    ("DELETE", "/session"),
)
OPEN_FILES = ("/favicon.svg", "/apple-touch-icon.png", "/static/css/app.css")
HTMX = {"HX-Request": "true"}


def parts_over_a_file(tmp_path: Path, client: FakeModelClient) -> Parts:
    """In-memory parts moved onto a file: the app serves each request on a worker thread,
    and an in-memory database is one per thread."""
    parts = build_in_memory(client, FakeClock(), random.Random(7), password=PASSWORD)
    init_db(tmp_path / "web.db")
    return parts


@pytest.fixture
def parts(tmp_path: Path) -> Parts:
    return parts_over_a_file(tmp_path, FakeModelClient(model_list=("model-a", "model-b")))


@pytest.fixture
def web(parts: Parts) -> Iterator[TestClient]:
    with TestClient(create_app(parts=parts), follow_redirects=False) as client:
        yield client


@pytest.fixture
def chair(web: TestClient) -> TestClient:
    """A client signed in."""
    assert web.post("/session", data={"password": PASSWORD}).status_code == 303
    return web


def toast(response: object) -> dict[str, str]:
    headers = response.headers  # type: ignore[attr-defined]  # an httpx Response
    found: dict[str, str] = json.loads(headers["HX-Trigger"])["toast"]
    return found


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
    assert response.headers["location"] == "/agents"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Max-Age=2592000" in cookie
    assert "Path=/" in cookie
    assert "Secure" not in cookie


def test_signed_in_the_landing_page_goes_to_the_agents(chair: TestClient) -> None:
    response = chair.get("/")

    assert response.status_code == 303
    assert response.headers["location"] == "/agents"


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
    parts = parts_over_a_file(tmp_path, FakeModelClient(model_list=ModelCallError("down")))
    with TestClient(create_app(parts=parts), follow_redirects=False) as web:
        web.post("/session", data={"password": PASSWORD})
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

    first = chair.post(f"/agents/{agent_id}/reset", headers=HTMX)
    second = chair.post(f"/agents/{agent_id}/reset", headers=HTMX)

    assert toast(first) == {"kind": "ok", "text": "Hana Sato is back to the first record."}
    assert "Reset to the first record." in first.text
    assert toast(second) == {"kind": "warning", "text": "Hana Sato is already as first defined."}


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
