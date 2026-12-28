"""What the screens show of an agent's notes and changes, and what the user can do about them."""

from factories import T0
from fastapi.testclient import TestClient
from web_rigs import HTMX, add_agents, toast

from causeurs.facts.enums import ChangeAuthor, Mode
from causeurs.facts.records import Cause, FieldChange, Stamp
from causeurs.services.agents import LOG_PAGE
from causeurs.store.agents import get_agent
from causeurs.store.evolution import add_note, change_agent, tidy_notes
from causeurs.web.render import icon
from causeurs.wiring import Parts

BY_AGENT = Stamp(ChangeAuthor.AGENT, T0, None)
MOVED = Cause("His example <b>held</b>.", 12, "Fred Faraday")


def words(page: str) -> str:
    """The page with the agent's first name as plain text."""
    return page.replace('<span class="first-name">Nina</span>', "Nina")


def nina(parts: Parts) -> int:
    """An agent that has changed a view and a trait, and noted something."""
    (agent_id,) = add_agents(parts, ["Nina Holm"])
    parts.agents.save(agent_id, {"positions": "Definitions come first."})
    view = FieldChange("positions", "Definitions come first.", "Use comes first.")
    change_agent(agent_id, [view], BY_AGENT, MOVED)
    trait = FieldChange("politeness", 5, 6)
    change_agent(agent_id, [trait], BY_AGENT, Cause("The talk was kind."))
    add_note(agent_id, "memory_notes", "Fred quoted Peirce.", BY_AGENT)
    return agent_id


def test_a_changed_field_says_what_was_the_users(parts: Parts, chair: TestClient) -> None:
    page = words(chair.get(f"/agents/{nina(parts)}").text)

    assert page.count("Changed by Nina</span>") == 2
    assert "You wrote: “Definitions come first.”" in page
    assert "Moved by #12, Fred Faraday: “His example &lt;b&gt;held&lt;/b&gt;.”" in page
    assert "You set 5. The reason: “The talk was kind.”" in page
    assert page.count("Undo Nina's changes") == 2


def test_an_undo_answers_with_the_users_text(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)

    view = chair.delete(f"/agents/{agent_id}/changes/positions", headers=HTMX)
    trait = chair.delete(f"/agents/{agent_id}/changes/politeness", headers=HTMX)
    again = chair.delete(f"/agents/{agent_id}/changes/politeness", headers=HTMX)

    assert "Definitions come first.</textarea>" in view.text
    assert "Changed by" not in view.text
    assert toast(view)["text"] == "Nina Holm: positions as you last wrote it."
    assert 'value="5"' in trait.text
    assert toast(again)["kind"] == "warning"
    assert again.text == ""
    assert "Changed by" not in chair.get(f"/agents/{agent_id}").text


def test_an_edit_takes_the_badge_away(parts: Parts, chair: TestClient) -> None:
    saved = chair.put(f"/agents/{nina(parts)}", data={"positions": "Mine."}, headers=HTMX).text

    assert 'id="positions-badge"' in saved
    assert 'id="positions-own"' in saved
    assert "Changed by" not in saved


def test_the_memory_has_two_writers(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    page = words(chair.get(f"/agents/{agent_id}").text)
    data = {"memory": "You met Fred.", "memory_notes": ""}
    for field, value in data.items():
        saved = chair.put(f"/agents/{agent_id}", data={field: value}, headers=HTMX)
        assert saved.status_code == 200

    assert "Memories written by you</label>" in page
    assert "Memories stored by Nina</label>" in page
    assert "Knowledge added by you</label>" in page
    assert "Knowledge stored by Nina</label>" in page
    assert "- Fred quoted Peirce.</textarea>" in page
    assert '<span class="num">6 of 600</span> tokens used for memories and' in page
    assert '<span class="num">0 of 600</span> tokens' in saved.text
    assert page.index('id="notes-size"') < page.index('id="f-memory"')
    assert (get_agent(agent_id).memory, get_agent(agent_id).memory_notes) == ("You met Fred.", "")


def test_each_notes_field_says_its_part_of_the_shared_size(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    add_note(agent_id, "knowledge_notes", "Signs need an interpreter.", BY_AGENT)
    page = words(chair.get(f"/agents/{agent_id}").text)
    saved = chair.put(f"/agents/{agent_id}", data={"knowledge_notes": ""}, headers=HTMX).text

    for text, memory, knowledge in ((page, 6, 7), (saved, 6, 0)):
        assert '<span id="memory_notes-size" class="num"' in text
        assert f">{memory}</span>" in text.split('id="memory_notes-size"')[1][:60]
        assert f">{knowledge}</span>" in text.split('id="knowledge_notes-size"')[1][:60]
    assert "of the 600 tokens for stored memories and knowledge" in page


def test_the_page_says_who_can_change_what(parts: Parts, chair: TestClient) -> None:
    url = f"/agents/{nina(parts)}"
    page = words(chair.get(url).text)
    no_change = words(chair.put(url, data={"changes_itself": "off"}, headers=HTMX).text)
    no_notes = words(chair.put(url, data={"takes_notes": "off"}, headers=HTMX).text)
    after = words(chair.get(url).text)

    assert page.count("Only you can change these.") == 2
    assert page.count("Only you can change this.") == 2
    assert page.count("Both you and Nina can change these.") == 1
    assert page.count("Both you and Nina can change this.") == 5
    assert no_change.count("Only you can change this while Change itself is off.") == 3
    assert no_change.count("Only you can change these while Change itself is off.") == 1
    assert no_change.count("Both you and Nina can change this.") == 2
    assert no_notes.count("Only you can change this while Take notes is off.") == 2
    assert "Both you and Nina" not in after
    assert "can change" not in chair.get("/agents/new").text


def test_the_way_back_is_the_salon_or_all_agents(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    salon = parts.salons.create_salon("Signs", Mode.FREE_FLOOR, [agent_id])
    alone = chair.get(f"/agents/{agent_id}").text
    from_salon = chair.get(f"/agents/{agent_id}?salon={salon.id}").text

    assert 'href="/agents" class="small back"' in alone
    assert "Back to agents</a>" in alone
    assert "Back to the salon</a>" in from_salon
    assert "Back to agents" not in from_salon


def test_a_new_agent_has_no_memory_yet(chair: TestClient) -> None:
    page = chair.get("/agents/new").text

    assert 'id="memory"' not in page
    assert "knowledge_notes" not in page


def test_a_switch_is_saved_off_and_on(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)

    chair.put(f"/agents/{agent_id}", data={"takes_notes": "off"}, headers=HTMX)
    assert get_agent(agent_id).takes_notes is False
    chair.put(f"/agents/{agent_id}", data={"takes_notes": ["off", "on"]}, headers=HTMX)
    assert get_agent(agent_id).takes_notes is True
    assert "off" in chair.get(f"/agents/{agent_id}/log").text


def test_the_hard_reset_clears_the_memory_notes(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    url = f"/agents/{agent_id}/version"

    chair.put(url, data={"version": "first"}, headers=HTMX)
    kept = get_agent(agent_id).memory_notes
    chair.put(url, data={"version": "first", "hard": "yes"}, headers=HTMX)

    assert kept == "- Fred quoted Peirce."
    assert get_agent(agent_id).memory_notes == ""
    for page in (f"/agents/{agent_id}", f"/agents/{agent_id}/log"):
        assert 'data-confirm-choice="Clear Nina\'s stored memories too"' in chair.get(page).text


def test_the_log_tells_notes_tidyings_and_causes(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    tidied = FieldChange("memory_notes", "- Fred quoted Peirce.", "- Fred reads Peirce.")
    tidy_notes(agent_id, [tidied], BY_AGENT)
    log = chair.get(f"/agents/{agent_id}/log").text

    assert "Moved by #12, Fred Faraday" in log
    assert "Tidied" in log
    assert "Before the tidying" in log
    assert '<span class="tag small">Stored memories</span>' in log
    assert "Earlier" not in log


def test_the_log_comes_a_page_at_a_time(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    for number in range(LOG_PAGE):
        add_note(agent_id, "memory_notes", f"Note {number}.", BY_AGENT)
    log = chair.get(f"/agents/{agent_id}/log?by=agent").text
    before = parts.agents.log_page(agent_id, ChangeAuthor.AGENT).records[-1].id
    url = f"/agents/{agent_id}/log/records?by=agent&before={before}"

    assert log.count("timeline-dot") == LOG_PAGE
    assert url.replace("&", "&amp;") in log
    rest = chair.get(url, headers=HTMX).text
    assert rest.count("timeline-dot") == 3
    assert "Earlier" not in rest


def test_the_mark_leads_to_the_log(parts: Parts, chair: TestClient) -> None:
    ids = add_agents(parts, ["Nina Holm", "Fred Faraday"])
    salon = parts.salons.create_salon("Signs", Mode.FREE_FLOOR, ids)
    stamp = Stamp(ChangeAuthor.AGENT, T0, salon.id)
    change_agent(ids[0], [FieldChange("politeness", 5, 6)], stamp, Cause("Kind talk."))
    page = chair.get(f"/salons/{salon.id}").text

    assert page.count('class="seat-mark') == 1
    assert f'href="/agents/{ids[0]}/log?salon={salon.id}"' in page
    assert "Politeness 5 to 6" in page


def test_a_mark_that_comes_moves_no_other_agent(parts: Parts, chair: TestClient) -> None:
    ids = add_agents(parts, ["Nina Holm", "Fred Faraday"])
    salon = parts.salons.create_salon("Signs", Mode.FREE_FLOOR, ids)
    before = chair.get(f"/salons/{salon.id}").text
    add_note(ids[0], "memory_notes", "Fred.", Stamp(ChangeAuthor.AGENT, T0, salon.id))
    after = chair.get(f"/salons/{salon.id}").text

    assert (before.count('class="seat-mark'), before.count('class="seat-room')) == (0, 2)
    assert (after.count('class="seat-mark'), after.count('class="seat-room')) == (1, 1)


def test_a_note_and_a_change_have_marks_of_their_own(parts: Parts, chair: TestClient) -> None:
    ids = add_agents(parts, ["Nina Holm", "Fred Faraday"])
    salon = parts.salons.create_salon("Signs", Mode.FREE_FLOOR, ids)
    stamp = Stamp(ChangeAuthor.AGENT, T0, salon.id)
    change_agent(ids[0], [FieldChange("politeness", 5, 6)], stamp, Cause("Kind talk."))
    add_note(ids[1], "memory_notes", "Nina was kind.", stamp)
    page = chair.get(f"/salons/{salon.id}").text
    changed, noted = (part.split("</a>")[0] for part in page.split('class="seat-mark')[1:])

    assert str(icon("sparkles", "ico-sm")) in changed
    assert str(icon("notebook-pen", "ico-sm")) in noted
    assert "Took a note" in noted


def test_a_save_never_drops_what_the_agent_wrote_meanwhile(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)
    url = f"/agents/{agent_id}"
    shown = "- Fred quoted Peirce."
    add_note(agent_id, "memory_notes", "Ida <i>left</i>.", BY_AGENT)
    mine = {"memory_notes": "- Fred quoted Peirce well."}

    refused = chair.put(url, data={**mine, "seen": shown}, headers=HTMX)
    kept = get_agent(agent_id).memory_notes
    newer = f"{shown}\n- Ida <i>left</i>."
    saved = chair.put(url, data={**mine, "seen": newer.replace("\n", "\r\n")}, headers=HTMX)

    assert toast(refused)["kind"] == "warning"
    assert "Nina changed this while the page was open, so yours is not saved." in refused.text
    assert ">Use Nina&#39;s</button>" in refused.text
    assert "- Ida &lt;i&gt;left&lt;/i&gt;.</p>" in refused.text
    assert 'data-save="f-memory_notes"' in refused.text
    assert kept == newer
    assert "data-save" not in saved.text
    assert get_agent(agent_id).memory_notes == mine["memory_notes"]


def test_the_users_own_change_from_another_page_is_not_called_the_agents(
    parts: Parts, chair: TestClient
) -> None:
    agent_id = nina(parts)
    url = f"/agents/{agent_id}"
    chair.put(url, data={"positions": "From my phone."}, headers=HTMX)

    edited = chair.put(url, data={"positions": "Mine.", "seen": "Use comes first."}, headers=HTMX)
    chair.put(f"{url}/version", data={"version": "first", "hard": "yes"}, headers=HTMX)
    notes = {"memory_notes": "- Fred.", "seen": "- Fred quoted Peirce."}
    reset = chair.put(url, data=notes, headers=HTMX)

    for refused in (edited, reset):
        assert "This changed while the page was open, so yours is not saved." in refused.text
        assert ">Use the new one</button>" in refused.text


def test_a_view_and_a_trait_changed_meanwhile_are_refused_too(
    parts: Parts, chair: TestClient
) -> None:
    url = f"/agents/{nina(parts)}"

    view = {"positions": "Mine.", "seen": "Definitions come first."}
    trait = {"politeness": "2", "seen": "5"}
    same = {"politeness": "6", "seen": "5"}
    others = {"role": "Judge", "seen": "Something else"}

    assert "Use comes first.</p>" in chair.put(url, data=view, headers=HTMX).text
    assert 'data-default="6"' in chair.put(url, data=trait, headers=HTMX).text
    assert "data-save" not in chair.put(url, data=same, headers=HTMX).text
    assert "data-save" not in chair.put(url, data=others, headers=HTMX).text


def test_the_user_is_you_as_the_one_who_moved_an_agent(parts: Parts, chair: TestClient) -> None:
    (agent_id,) = add_agents(parts, ["Nina Holm"])
    view = FieldChange("positions", "", "Use comes first.")
    change_agent(agent_id, [view], BY_AGENT, Cause("Well put.", 3, "The Chair"))

    assert "Moved by #3, you: “Well put.”" in chair.get(f"/agents/{agent_id}").text
    assert "Moved by #3, you</p>" in chair.get(f"/agents/{agent_id}/log").text


def test_a_new_name_reaches_every_text_of_the_page(parts: Parts, chair: TestClient) -> None:
    agent_id = nina(parts)

    saved = chair.put(f"/agents/{agent_id}", data={"name": "Zoe Holm"}, headers=HTMX).text

    assert '<span hx-swap-oob="innerHTML:.first-name">Zoe</span>' in saved
