"""The evolution log: every change to an agent, written in one transaction with the change."""

import json
from dataclasses import replace
from datetime import timedelta

from factories import T0, make_agent, make_salon
from peewee import SqliteDatabase

from causeurs.catalog.blueprint import blueprint_changes, blueprint_of, blueprint_values
from causeurs.catalog.records import AgentTech
from causeurs.facts.enums import AgentKind, ChangeAuthor, ChangeKind, Hue, ReasoningEffort
from causeurs.facts.records import AgentProfile, Blueprint, ChangeFacts
from causeurs.store.agents import (
    Agent,
    create_agent,
    delete_agent,
    get_agent,
    member_hue_counts,
    members,
)
from causeurs.store.evolution import (
    AgentChange,
    add_agent,
    changes,
    first_blueprint,
    reset_agent,
    update_agent,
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
)


def test_adding_an_agent_writes_its_first_record(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, T0)

    assert facts.kind is AgentKind.MEMBER
    assert blueprint_of(facts) == HANA
    records = changes(facts.id)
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
    facts = add_agent(HANA, T0)
    new = replace(HANA, temperature=1.1, profile=replace(HANA.profile, politeness=2))

    update_agent(facts.id, new, blueprint_changes(HANA, new), T0 + timedelta(minutes=1))

    assert blueprint_of(get_agent(facts.id)) == new
    records = changes(facts.id)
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


def test_a_reset_writes_the_blueprint_and_a_record(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, T0)
    new = replace(HANA, temperature=1.1, profile=replace(HANA.profile, politeness=2))
    update_agent(facts.id, new, blueprint_changes(HANA, new), T0 + timedelta(minutes=1))

    reset_agent(facts.id, HANA, T0 + timedelta(minutes=2))

    assert blueprint_of(get_agent(facts.id)) == HANA
    records = changes(facts.id)
    assert len(records) == 4
    assert records[0].kind is ChangeKind.RESET
    assert records[0].snapshot == blueprint_values(HANA)


def test_members_are_sorted_by_name(db: SqliteDatabase) -> None:
    for name in ("tom Berg", "ana Ruiz", "Sally Fisher"):
        create_agent(name, "m", AgentProfile(), AgentTech(), T0)

    assert [agent.name for agent in members()] == ["ana Ruiz", "Sally Fisher", "tom Berg"]


def test_hue_counts_are_the_members_own(db: SqliteDatabase) -> None:
    make_agent("A", hue="rose")
    make_agent("B", hue="rose")
    make_agent("C", hue="teal")

    assert member_hue_counts() == {Hue.ROSE: 2, Hue.TEAL: 1}


def test_deleting_an_agent_deletes_its_log(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, T0)

    delete_agent(facts.id)

    assert Agent.get_or_none(Agent.id == facts.id) is None
    assert changes(facts.id) == []


def test_a_deleted_salon_leaves_the_record_without_it(db: SqliteDatabase) -> None:
    facts = add_agent(HANA, T0)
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

    assert changes(facts.id)[0].salon_id is None


def test_invitation_counts(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    make_agent("Ana Ruiz")
    make_salon(sally)
    make_salon(sally, tom)

    assert invitation_counts() == {sally.id: 2, tom.id: 1}
