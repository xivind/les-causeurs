"""The evolution log: every change to an agent, written in one transaction with the change."""

import json
from dataclasses import replace
from datetime import timedelta

from factories import T0, make_agent, make_member, make_salon
from peewee import SqliteDatabase

from causeurs.catalog.blueprint import blueprint_changes, blueprint_of, blueprint_values
from causeurs.facts.enums import AgentKind, ChangeAuthor, ChangeKind, Hue, ReasoningEffort
from causeurs.facts.records import (
    AgentProfile,
    Blueprint,
    Cause,
    ChangeFacts,
    FieldChange,
    Stamp,
)
from causeurs.store.agents import (
    Agent,
    delete_agent,
    get_agent,
    member_hue_counts,
    members,
)
from causeurs.store.evolution import (
    AgentChange,
    add_agent,
    add_note,
    change_agent,
    changes_after,
    first_blueprint,
    last_change_id,
    reset_agent,
    standing_changes,
    tidy_notes,
)
from causeurs.store.salon import invitation_counts

HANA = Blueprint(
    name="Hana Okafor",
    hue=Hue.ROSE,
    profile=AgentProfile(role="Architect", politeness=6),
    model="m",
    temperature=0.8,
    max_tokens=300,
    reasoning_effort=ReasoningEffort.LOW,
    token_cap=100_000,
    takes_notes=True,
    changes_itself=True,
)
YOU = Stamp(ChangeAuthor.YOU, T0, None)


def test_adding_an_agent_writes_its_first_record(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)

    assert facts.kind is AgentKind.MEMBER
    assert blueprint_of(facts) == HANA
    records = changes_after(facts.id, 0)
    assert records == [
        ChangeFacts(
            id=records[0].id,
            agent_id=facts.id,
            kind=ChangeKind.CREATED,
            field="",
            before=None,
            after=None,
            snapshot=blueprint_values(HANA),
            author=ChangeAuthor.YOU,
            salon_id=None,
            reason="",
            created_at=T0,
        )
    ]
    assert first_blueprint(facts.id) == HANA


def test_an_update_writes_one_record_per_change(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    new = replace(HANA, temperature=1.1, profile=replace(HANA.profile, politeness=2))

    change_agent(
        facts.id, blueprint_changes(HANA, new), replace(YOU, now=T0 + timedelta(minutes=1))
    )

    assert blueprint_of(get_agent(facts.id)) == new
    records = changes_after(facts.id, 0)
    assert [record.kind for record in records] == [
        ChangeKind.CHANGED,
        ChangeKind.CHANGED,
        ChangeKind.CREATED,
    ]
    assert (records[0].field, records[0].before, records[0].after) == (
        "temperature",
        0.8,
        1.1,
    )
    assert (records[1].field, records[1].before, records[1].after) == ("politeness", 6, 2)
    assert first_blueprint(facts.id) == HANA


def test_a_change_writes_only_its_own_fields(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    salon = make_salon()
    at = T0 + timedelta(minutes=5)
    stamp = Stamp(ChangeAuthor.AGENT, at, salon.id)
    cause = Cause("The argument moved me.", moved_by_seq=7, moved_by="Fred Faraday")
    Agent.update(name="Hana Berg").where(Agent.id == facts.id).execute()

    after = change_agent(
        facts.id,
        [
            FieldChange("politeness", 6, 7),
            FieldChange("positions", "", "- Meaning is use."),
        ],
        stamp,
        cause,
    )

    assert after.name == "Hana Berg"
    assert after.profile.politeness == 7
    assert after.profile.positions == "- Meaning is use."
    assert after.profile.intensity == HANA.profile.intensity
    assert after.model == HANA.model
    records = changes_after(facts.id, 0)
    assert [(record.field, record.before, record.after) for record in records[:2]] == [
        ("positions", "", "- Meaning is use."),
        ("politeness", 6, 7),
    ]
    for record in records[:2]:
        assert record.kind is ChangeKind.CHANGED
        assert record.author is ChangeAuthor.AGENT
        assert record.salon_id == salon.id
        assert record.reason == "The argument moved me."
        assert record.moved_by_seq == 7
        assert record.moved_by == "Fred Faraday"


def test_a_note_is_a_record_of_its_own(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    first_stamp = Stamp(ChangeAuthor.AGENT, T0 + timedelta(minutes=1), None)
    second_stamp = Stamp(ChangeAuthor.AGENT, T0 + timedelta(minutes=2), None)

    add_note(facts.id, "memory_notes", "  Sally argued   for use. ", first_stamp)
    after = add_note(facts.id, "memory_notes", "Tom disagreed.", second_stamp)

    assert after.memory_notes == "- Sally argued for use.\n- Tom disagreed."
    assert after.knowledge_notes == ""
    noted = [record for record in changes_after(facts.id, 0) if record.kind is ChangeKind.NOTED]
    assert [(record.field, record.before, record.after) for record in noted] == [
        ("memory_notes", None, "Tom disagreed."),
        ("memory_notes", None, "Sally argued for use."),
    ]
    assert all(record.author is ChangeAuthor.AGENT for record in noted)


def test_a_tidying_keeps_the_text_before(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    note_stamp = Stamp(ChangeAuthor.AGENT, T0 + timedelta(minutes=1), None)
    add_note(facts.id, "memory_notes", "first", note_stamp)
    add_note(facts.id, "memory_notes", "second", note_stamp)
    read = get_agent(facts.id)
    at = T0 + timedelta(minutes=3)
    stamp = Stamp(ChangeAuthor.AGENT, at, None)

    stored = tidy_notes(
        facts.id,
        [
            FieldChange("memory_notes", read.memory_notes, "- second"),
            FieldChange("knowledge_notes", "", ""),
        ],
        stamp,
    )

    assert stored is True
    after = get_agent(facts.id)
    assert after.memory_notes == "- second"
    assert after.knowledge_notes == ""
    tidied = [record for record in changes_after(facts.id, 0) if record.kind is ChangeKind.TIDIED]
    assert len(tidied) == 1
    assert (tidied[0].field, tidied[0].before, tidied[0].after) == (
        "memory_notes",
        "- first\n- second",
        "- second",
    )
    assert tidied[0].author is ChangeAuthor.AGENT
    assert tidied[0].created_at == at


def test_an_edit_while_it_tidies_wins(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    note_stamp = Stamp(ChangeAuthor.AGENT, T0 + timedelta(minutes=1), None)
    add_note(facts.id, "memory_notes", "first", note_stamp)
    add_note(facts.id, "memory_notes", "second", note_stamp)
    add_note(facts.id, "knowledge_notes", "fact", note_stamp)
    read = get_agent(facts.id)
    change_agent(
        facts.id,
        [FieldChange("memory_notes", read.memory_notes, "- the user's text")],
        Stamp(ChangeAuthor.YOU, T0 + timedelta(minutes=3), None),
    )
    before = get_agent(facts.id)
    before_records = changes_after(facts.id, 0)

    stored = tidy_notes(
        facts.id,
        [
            FieldChange("memory_notes", read.memory_notes, "- tidied"),
            FieldChange("knowledge_notes", read.knowledge_notes, "- tidied fact"),
        ],
        Stamp(ChangeAuthor.AGENT, T0 + timedelta(minutes=4), None),
    )

    assert stored is False
    assert get_agent(facts.id) == before
    assert before.knowledge_notes == "- fact"
    assert changes_after(facts.id, 0) == before_records


def test_a_reset_clears_what_it_is_given(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    note_stamp = Stamp(ChangeAuthor.AGENT, T0 + timedelta(minutes=1), None)
    add_note(facts.id, "memory_notes", "kept", note_stamp)
    add_note(facts.id, "knowledge_notes", "forgotten", note_stamp)
    change_agent(
        facts.id,
        [FieldChange("politeness", 6, 7)],
        Stamp(ChangeAuthor.YOU, T0 + timedelta(minutes=2), None),
    )
    before = get_agent(facts.id)
    at = T0 + timedelta(minutes=5)

    after = reset_agent(
        facts.id,
        HANA,
        [FieldChange("knowledge_notes", before.knowledge_notes, "")],
        Stamp(ChangeAuthor.YOU, at, None),
    )

    assert blueprint_of(after) == HANA
    assert after.memory_notes == "- kept"
    assert after.knowledge_notes == ""
    records = changes_after(facts.id, 0)
    assert records[0].kind is ChangeKind.RESET
    assert records[0].snapshot == blueprint_values(HANA)
    assert records[0].created_at == at
    assert (records[1].kind, records[1].field, records[1].before, records[1].after) == (
        ChangeKind.CHANGED,
        "knowledge_notes",
        "- forgotten",
        "",
    )
    assert records[1].created_at == at


def test_the_records_since_and_how_the_agent_stands(db: SqliteDatabase) -> None:
    assert last_change_id() == 0
    facts = add_agent(HANA, YOU)
    created_id = last_change_id()
    assert created_id == changes_after(facts.id, 0)[0].id
    at = T0 + timedelta(minutes=1)
    user_stamp = Stamp(ChangeAuthor.YOU, at, None)
    agent_stamp = Stamp(ChangeAuthor.AGENT, at, None)
    change_agent(facts.id, [FieldChange("politeness", 6, 7)], user_stamp)
    add_note(facts.id, "memory_notes", "a note", agent_stamp)
    read = get_agent(facts.id)
    tidy_notes(
        facts.id,
        [FieldChange("memory_notes", read.memory_notes, "- shorter")],
        agent_stamp,
    )
    reset_agent(facts.id, HANA, [], user_stamp)
    newest = last_change_id()

    assert newest == changes_after(facts.id, 0)[0].id
    assert [record.kind for record in changes_after(facts.id, created_id)] == [
        ChangeKind.RESET,
        ChangeKind.TIDIED,
        ChangeKind.NOTED,
        ChangeKind.CHANGED,
    ]
    assert changes_after(facts.id, newest) == []
    assert [record.kind for record in standing_changes(facts.id)] == [
        ChangeKind.RESET,
        ChangeKind.CHANGED,
        ChangeKind.CREATED,
    ]


def test_a_reset_writes_the_blueprint_and_a_record(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    new = replace(HANA, temperature=1.1, profile=replace(HANA.profile, politeness=2))
    change_agent(
        facts.id, blueprint_changes(HANA, new), replace(YOU, now=T0 + timedelta(minutes=1))
    )

    reset_agent(facts.id, HANA, [], replace(YOU, now=T0 + timedelta(minutes=2)))

    assert blueprint_of(get_agent(facts.id)) == HANA
    records = changes_after(facts.id, 0)
    assert len(records) == 4
    assert records[0].kind is ChangeKind.RESET
    assert records[0].snapshot == blueprint_values(HANA)


def test_members_are_sorted_by_name(db: SqliteDatabase) -> None:
    for name in ("tom Berg", "ana Ruiz", "Sally Fisher"):
        make_member(name, model="m")

    assert [agent.name for agent in members()] == ["ana Ruiz", "Sally Fisher", "tom Berg"]


def test_hue_counts_are_the_members_own(db: SqliteDatabase) -> None:
    make_agent("A", hue="rose")
    make_agent("B", hue="rose")
    make_agent("C", hue="teal")

    assert member_hue_counts() == {Hue.ROSE: 2, Hue.TEAL: 1}


def test_deleting_an_agent_deletes_its_log(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)

    delete_agent(facts.id)

    assert Agent.get_or_none(Agent.id == facts.id) is None
    assert changes_after(facts.id, 0) == []


def test_a_deleted_salon_leaves_the_record_without_it(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, YOU)
    salon = make_salon()
    AgentChange.create(
        agent=facts.id,
        kind=ChangeKind.CHANGED.value,
        field="name",
        before=json.dumps("Hana Okafor"),
        after=json.dumps("Hana Berg"),
        author=ChangeAuthor.YOU.value,
        salon=salon.id,
        created_at=T0,
    )

    salon.delete_instance()

    assert changes_after(facts.id, 0)[0].salon_id is None


def test_invitation_counts(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    make_agent("Ana Ruiz")
    make_salon(sally)
    make_salon(sally, tom)

    assert invitation_counts() == {sally.id: 2, tom.id: 1}
