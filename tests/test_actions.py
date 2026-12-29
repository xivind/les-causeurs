"""Action handlers: speaking, quoting, @-mentions, reacting and raising a hand."""

import json

import pytest
from factories import make_agent, make_salon, member
from fakes import FakeClock, RecordingHub
from peewee import SqliteDatabase

from causeurs.actions import ACTIONS, apply_reply, is_emoji, resolve_mentions, specs_for
from causeurs.actions.base import Action, ActionContext
from causeurs.engine.recorder import Recorder
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import Mode, Stance, UsageKind
from causeurs.facts.records import AgentFacts
from causeurs.modes import PRESETS
from causeurs.prompts.builder import PromptInput, build_request
from causeurs.prompts.reply import parse_reply
from causeurs.prompts.settings import PromptSettings
from causeurs.rules.evolution import EvolutionSettings
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import Mention, Message, Reaction, Report, cast, get_salon, reports

LISTENED = UsageKind.LISTENING


def setup(mode: Mode = Mode.FREE_FLOOR) -> tuple[int, Agent, Agent, Agent]:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    return make_salon(sally, tom, ida, mode=mode.value).id, sally, tom, ida


def context(
    salon_id: int,
    agent: Agent,
    beat: int = 1,
    heard: tuple[int, ...] = (),
    reaction_rest: int = 4,
) -> ActionContext:
    salon = get_salon(salon_id)
    return ActionContext(
        recorder=Recorder(salon_id, RecordingHub(), FakeClock()),
        salon=salon,
        preset_raises_hand=PRESETS[salon.mode].mention_raises_hand,
        cast=tuple(m.agent for m in cast(salon_id) if not m.snoozed),
        agent=get_agent(agent.id),
        beat=beat,
        reaction_rest=reaction_rest,
        evolution=EvolutionSettings(),
        notes_limit=900,
        heard=heard,
    )


def cast_facts(salon_id: int) -> tuple[AgentFacts, ...]:
    return tuple(m.agent for m in cast(salon_id))


def post(salon_id: int, agent: Agent, text: str, seq_beat: int = 1) -> None:
    recorder = Recorder(salon_id, RecordingHub(), FakeClock())
    recorder.post_message(get_agent(agent.id), text, quote_seq=None, mention_ids=(), beat=seq_beat)


def reacting(*seqs: int) -> str:
    """A reply that reacts to those messages, each time with another emoji."""
    emoji = "🤔👏🔥"
    items = [{"message": seq, "emoji": emoji[at]} for at, seq in enumerate(seqs)]
    return json.dumps({"reactions": items})


def test_actions_run_message_then_reactions_then_hand() -> None:
    assert [action.spec.name for action in ACTIONS] == [
        "message",
        "reactions",
        "hand",
        "reports",
        "notes",
        "change",
    ]


def test_a_switched_off_action_leaves_the_prompt_and_the_reply(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    salon_id, sally, _, _ = setup()
    shape = '  "stand_in": "a field"'
    guide = "# Stand-in\nOnly when switched on."
    stand_in = Action(
        ActionSpec("stand_in", (shape,), switch="takes_notes", guide=guide),
        lambda ctx, reply: ctx.recorder.set_hand(ctx.agent, raised=True),
    )
    monkeypatch.setattr("causeurs.actions.ACTIONS", (*ACTIONS, stand_in))

    def prompt_of() -> str:
        agent = get_agent(sally.id)
        prompt = PromptInput(
            agent, get_salon(salon_id), (), (), False, glasl_ceiling=2, trait_step=1
        )
        return build_request(prompt, specs_for(agent), PromptSettings()).messages[0].content

    Agent.update(takes_notes=False).where(Agent.id == sally.id).execute()
    off_system = prompt_of()
    apply_reply(context(salon_id, sally), parse_reply('{"message": null}'))
    off_hand = member(salon_id, sally).hand_raised_at

    Agent.update(takes_notes=True).where(Agent.id == sally.id).execute()
    on_system = prompt_of()
    apply_reply(context(salon_id, sally), parse_reply('{"message": null}'))
    on_hand = member(salon_id, sally).hand_raised_at

    assert shape not in off_system
    assert guide not in off_system
    assert off_hand is None
    assert shape in on_system
    assert guide in on_system
    assert on_hand is not None


def test_resolves_full_and_first_names_ignoring_case_and_at(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = setup()

    found = resolve_mentions(
        ["@tom berg", " IDA ", "Nobody"], cast_facts(salon_id), get_agent(sally.id)
    )

    assert found == [get_agent(tom.id), get_agent(ida.id)]


def test_an_agent_cannot_mention_itself(db: SqliteDatabase) -> None:
    salon_id, sally, _, _ = setup()

    assert (
        resolve_mentions(["Sally Fisher", "Sally"], cast_facts(salon_id), get_agent(sally.id)) == []
    )


def test_is_emoji() -> None:
    assert is_emoji("👍")
    assert is_emoji("❤️")
    assert is_emoji("👨‍👩‍👧")
    assert not is_emoji("")
    assert not is_emoji("lol")
    assert not is_emoji("👍 yes")
    assert not is_emoji("🎉" * 17)


def test_speaking_posts_a_message_with_quote_and_mentions(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "Words are labels.")

    reply = parse_reply('{"message": "Not quite, @Tom.", "quote": 1, "mentions": ["Tom"]}')
    apply_reply(context(salon_id, sally, beat=2), reply)

    message = Message.get(Message.seq == 2)
    assert (message.author, message.text, message.quote_seq, message.beat) == (
        sally, "Not quite, @Tom.", 1, 2,
    )  # fmt: skip
    assert [m.agent for m in Mention.select().where(Mention.message == message)] == [tom]


def test_silence_posts_nothing(db: SqliteDatabase) -> None:
    salon_id, sally, _, _ = setup()

    apply_reply(context(salon_id, sally), parse_reply('{"message": null, "mentions": ["Tom"]}'))

    assert Message.select().count() == 0


def test_unknown_quotes_and_names_are_dropped_but_the_message_stays(db: SqliteDatabase) -> None:
    salon_id, sally, _, _ = setup()

    reply = parse_reply('{"message": "Hm.", "quote": 99, "mentions": ["Nobody", "Sally"]}')
    apply_reply(context(salon_id, sally), reply)

    message = Message.get(Message.seq == 1)
    assert message.quote_seq is None
    assert Mention.select().where(Mention.message == message).count() == 0


def test_in_chair_led_a_mention_raises_the_named_agents_hand(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = setup(Mode.CHAIR_LED)

    apply_reply(
        context(salon_id, sally), parse_reply('{"message": "Tom?", "mentions": ["Tom Berg"]}')
    )

    assert member(salon_id, tom).hand_raised_at is not None
    assert member(salon_id, ida).hand_raised_at is None


def test_outside_chair_led_a_mention_raises_no_hand(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup(Mode.TOWN_HALL)

    apply_reply(
        context(salon_id, sally), parse_reply('{"message": "Tom?", "mentions": ["Tom Berg"]}')
    )

    assert member(salon_id, tom).hand_raised_at is None


def test_reactions_skip_unknown_messages_and_words(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "A claim.")

    reply = parse_reply(
        '{"reactions": [{"message": 1, "emoji": "🤔"}, {"message": 1, "emoji": "wow"},'
        ' {"message": 7, "emoji": "👍"}]}'
    )
    apply_reply(context(salon_id, sally, beat=2), reply)

    assert [(r.author, r.emoji) for r in Reaction.select()] == [(sally, "🤔")]


def test_a_reaction_to_ones_own_message_is_dropped(db: SqliteDatabase) -> None:
    salon_id, sally, _, _ = setup()

    reply = parse_reply('{"message": "Ha.", "reactions": [{"message": 1, "emoji": "😄"}]}')
    apply_reply(context(salon_id, sally), reply)

    assert Reaction.select().count() == 0


def test_an_agent_lets_messages_pass_between_its_reactions(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = setup()
    other_id = make_salon(sally, tom).id
    for _ in range(12):
        post(salon_id, tom, "A claim.")
        post(other_id, tom, "A claim.")
    apply_reply(context(other_id, sally), parse_reply(reacting(11)))

    def reacted(agent: Agent, *seqs: int, rest: int = 4) -> list[int]:
        """Those messages the agent's reactions then stand on, in this salon."""
        for seq in seqs:
            apply_reply(
                context(salon_id, agent, reaction_rest=rest),
                parse_reply(reacting(seq)),
                UsageKind.LISTENING,
            )
        rows = Reaction.select().join(Message).where(Message.salon == salon_id)
        return [row.message.seq for row in rows.where(Reaction.author == agent.id)]

    assert reacted(sally, 1, 2, 5, 6, 7) == [1, 6]
    assert reacted(ida, 2) == [2]
    assert reacted(sally, 10) == [1, 6]
    assert reacted(sally, 7, 7, 8, rest=0) == [1, 6, 7, 8]


def hearing(*reports: tuple[int, int, bool], react_to: int) -> str:
    """A listen reply with those reports (message, relevance, challenged) and one reaction."""
    plain = {"stance": "neither", "thread": "answers", "moved": False, "tone": "calm"}
    return json.dumps(
        {
            "reports": [
                {"message": seq, "relevance": relevance, "challenged": challenged, **plain}
                for seq, relevance, challenged in reports
            ],
            "reactions": [{"message": react_to, "emoji": "🤔"}],
        }
    )


def test_what_a_message_means_to_the_agent_sets_the_wait(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = setup()
    recorder = Recorder(salon_id, RecordingHub(), FakeClock())
    for seq in range(1, 8):
        names = [sally.id] if seq == 3 else [ida.id]
        recorder.post_message(get_agent(tom.id), "A claim.", None, names, 1)

    def reacts(*heard: tuple[int, int, bool], to: int, call: UsageKind) -> bool:
        """Whether that reply, after a reaction to message 1 alone, adds one to that message."""
        Reaction.delete().execute()
        Report.delete().execute()
        apply_reply(context(salon_id, sally), parse_reply(reacting(1)))
        seqs = tuple(seq for seq, _, _ in heard)
        reply = parse_reply(hearing(*heard, react_to=to))
        apply_reply(context(salon_id, sally, heard=seqs if call is LISTENED else ()), reply, call)
        return Reaction.select().count() == 2

    listening, speaking = LISTENED, UsageKind.SPEAKING
    assert reacts((2, 10, False), to=2, call=listening)
    assert not reacts((2, 5, False), to=2, call=listening)
    assert reacts((2, 0, True), to=2, call=listening)
    assert reacts((3, 0, False), to=3, call=listening)
    assert reacts(to=3, call=speaking)
    assert reacts((6, 5, False), to=6, call=listening)
    assert not reacts((6, 0, False), to=6, call=listening)
    assert not reacts((2, 10, False), to=2, call=speaking)


def test_a_speaking_reply_goes_by_what_the_agent_reported_before(db: SqliteDatabase) -> None:
    salon_id, sally, tom, ida = setup()
    for _ in range(2):
        post(salon_id, tom, "A claim.")
    for agent, challenged in ((sally, True), (ida, False)):
        listened = context(salon_id, agent, heard=(2,))
        apply_reply(listened, parse_reply(hearing((2, 5, challenged), react_to=1)), LISTENED)

    for agent in (sally, ida):
        apply_reply(context(salon_id, agent), parse_reply(reacting(2)))

    rows = [(row.author, row.message.seq) for row in Reaction.select().order_by(Reaction.id)]
    assert rows == [(sally, 1), (ida, 1), (sally, 2)]


def test_a_named_agent_still_reacts_to_a_message_once(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    recorder = Recorder(salon_id, RecordingHub(), FakeClock())
    recorder.post_message(get_agent(tom.id), "@Sally?", None, [sally.id], 1)

    for _ in range(2):
        apply_reply(context(salon_id, sally), parse_reply(reacting(1, 1)))

    assert Reaction.select().count() == 1


def test_one_reply_reacts_to_a_message_once(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "A claim.")
    post(salon_id, tom, "Another.")

    apply_reply(context(salon_id, sally), parse_reply(reacting(1, 1, 2)))

    assert [(r.message.seq, r.emoji) for r in Reaction.select()] == [(1, "🤔")]


def test_hand_up_and_down(db: SqliteDatabase) -> None:
    salon_id, sally, _, _ = setup()

    apply_reply(context(salon_id, sally), parse_reply('{"hand": "up"}'))
    raised = member(salon_id, sally).hand_raised_at
    apply_reply(context(salon_id, sally, beat=2), parse_reply('{"hand": "down"}'))

    assert raised is not None
    assert member(salon_id, sally).hand_raised_at is None


def test_reports_are_stored_for_the_messages_heard(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "First.")
    post(salon_id, tom, "Second.")

    reply = parse_reply(
        '{"reports": ['
        '{"message": 1, "relevance": 7, "challenged": false, "stance": "agree",'
        ' "thread": "answers", "moved": false, "tone": "calm"},'
        '{"message": 2, "relevance": 3, "challenged": true, "stance": "disagree",'
        ' "thread": "forks", "moved": true, "tone": "sharp"},'
        '{"message": 9, "relevance": 5, "challenged": false, "stance": "neither",'
        ' "thread": "repeats", "moved": false, "tone": "calm"}]}'
    )
    apply_reply(context(salon_id, sally, heard=(1, 2)), reply, call=UsageKind.LISTENING)

    stored = reports(salon_id, (1, 2, 9))
    assert [(report.message_seq, report.relevance) for report in stored] == [(1, 7), (2, 3)]
    assert all(report.agent_id == sally.id for report in stored)


def test_a_second_report_on_one_message_is_dropped(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "A claim.")

    reply = parse_reply(
        '{"reports": ['
        '{"message": 1, "relevance": 7, "challenged": false, "stance": "agree",'
        ' "thread": "answers", "moved": false, "tone": "calm"},'
        '{"message": 1, "relevance": 2, "challenged": true, "stance": "disagree",'
        ' "thread": "forks", "moved": true, "tone": "sharp"}]}'
    )
    apply_reply(context(salon_id, sally, heard=(1,)), reply, call=UsageKind.LISTENING)

    assert [(report.relevance, report.stance) for report in reports(salon_id, (1,))] == [
        (7, Stance.AGREE)
    ]


def test_listening_applies_no_message(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "A claim.")

    reply = parse_reply(
        '{"message": "I have the floor.", "reactions": [{"message": 1, "emoji": "👍"}]}'
    )
    apply_reply(context(salon_id, sally, beat=2, heard=(1,)), reply, call=UsageKind.LISTENING)

    assert Message.select().count() == 1
    assert [(reaction.author, reaction.emoji) for reaction in Reaction.select()] == [(sally, "👍")]


def test_speaking_applies_no_reports(db: SqliteDatabase) -> None:
    salon_id, sally, tom, _ = setup()
    post(salon_id, tom, "A claim.")

    reply = parse_reply(
        '{"reports": [{"message": 1, "relevance": 7, "challenged": false,'
        ' "stance": "agree", "thread": "answers", "moved": false, "tone": "calm"}]}'
    )
    apply_reply(context(salon_id, sally, heard=(1,)), reply)

    assert reports(salon_id, (1,)) == []
