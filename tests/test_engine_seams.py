"""What holds between the engine's parts: who is woken when, and what a turn was given."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from factories import T0, make_agent, make_salon, member
from fakes import (
    FakeModelClient,
    ScriptedDirector,
    agent_name,
    is_listen_request,
    is_outburst_request,
)
from peewee import SqliteDatabase
from rigs import rig, with_director

from causeurs.engine.orders import Post, SetMode, Snooze
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import Mode
from causeurs.prompts.settings import PromptSettings
from causeurs.store.salon import messages, set_hand
from causeurs.texts.guard import WITHHELD_NOTE
from causeurs.texts.prompt import HAND_UP


class HeldClient(FakeModelClient):
    """Holds the first call that fits: does something, lets everyone else go on, and notes who
    had listened by the time it answers."""

    def __init__(
        self,
        *args: Any,
        when: Callable[[ChatRequest], bool],
        act: Callable[[], object] = lambda: None,
        **more: Any,
    ) -> None:
        super().__init__(*args, **more)
        self._when, self._act, self._held = when, act, False
        self.listened: list[str] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not self._held and self._when(request):
            self._held = True
            self._act()
            for _ in range(50):
                await asyncio.sleep(0)
            self.listened = [agent_name(heard) for heard in self.listen_requests]
        return await super().chat(request)


def speaks(name: str) -> Callable[[ChatRequest], bool]:
    return lambda request: agent_name(request) == name and not is_listen_request(request)


def listens(name: str) -> Callable[[ChatRequest], bool]:
    return lambda request: agent_name(request) == name and is_listen_request(request)


def provoked(seq: int) -> str:
    """A listen reply whose report says the message challenged the agent."""
    report = {
        "message": seq,
        "relevance": 9,
        "challenged": True,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    return json.dumps({"reports": [report]})


async def test_a_message_is_heard_while_another_agent_still_writes(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(when=speaks("Tom Berg"))
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]]))

    await r.engine.run_beat()

    assert client.listened == ["Ida Holm"]


async def test_an_outburst_is_heard_while_another_agent_still_listens(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(when=listens("Ida Holm"), listen_scripts={"Tom Berg": [provoked(1)]})
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert client.listened == ["Tom Berg", "Sally Fisher"]


async def test_the_chairs_message_is_heard_at_once_and_answered_later(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = HeldClient(
        when=speaks("Sally Fisher"), act=lambda: r.engine.apply(Post("And @Sally?"))
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert [message.author_id for message in messages(salon.id)] == [None, sally.id]
    assert client.listened == ["Tom Berg"]
    assert member(salon.id, sally).turn_seq == 0


async def test_a_raised_hand_is_told_until_the_floor_is_given(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    for agent in (sally, tom):
        set_hand(salon.id, agent.id, T0)
    client = FakeModelClient(listen_scripts={"Tom Berg": [provoked(1)]})
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    turn, outburst = client.requests
    listening = next(item for item in client.listen_requests if agent_name(item) == "Tom Berg")
    assert is_outburst_request(outburst)
    assert HAND_UP not in turn.messages[2].content
    assert HAND_UP in listening.messages[2].content
    assert HAND_UP in outburst.messages[2].content


async def test_the_guard_is_not_asked_about_an_overlong_outburst(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', json.dumps({"message": "x" * 400})],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert len(client.requests) == 2
    assert len(client.guard_requests) == 1


async def test_a_waiting_outburst_is_told_the_length_it_is_held_to(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    options = replace(with_director(outburst_max=1), ceiling=1)
    longer = replace(options, prompt=PromptSettings(outburst_max_tokens=200))
    text = "x" * 400
    client = HeldClient(
        ['{"message": "First point."}', json.dumps({"message": text})],
        when=listens("Ida Holm"),
        act=lambda: r.engine.use_options(longer),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options)

    await r.engine.run(max_beats=1)

    assert "200 tokens" in client.requests[1].messages[2].content
    assert messages(salon.id)[-1].text == text


async def test_a_beat_keeps_the_mode_it_began_in(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(
        [
            '{"message": "First point."}',
            '{"message": "Second point."}',
            '{"message": "No, @Sally.", "mentions": ["Sally Fisher"]}',
        ],
        when=speaks("Ida Holm"),
        act=lambda: r.engine.apply(SetMode(Mode.CHAIR_LED)),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    options = with_director(interjection_max=1, outburst_max=0)
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [ida.id]]), options)

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id, tom.id]
    assert messages(salon.id)[-1].mention_ids == (sally.id,)
    assert member(salon.id, sally).hand_raised_at is None


async def test_an_agent_hears_a_message_once_after_its_outburst(db: SqliteDatabase) -> None:
    """It stays busy until its listener ends, so no second listener starts beside the first."""
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = HeldClient(
        when=is_outburst_request,
        act=lambda: r.engine.apply(Post("Go on.")),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert [message.author_id for message in messages(salon.id)] == [sally.id, None, tom.id]
    assert [agent_name(item) for item in client.listen_requests].count("Tom Berg") == 2


async def test_an_agent_kept_from_cutting_in_hears_at_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(
        ['{"message": "First point."}', "{}"],
        when=speaks("Ida Holm"),
        act=lambda: r.engine.apply(Post("Go on.")),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    options = with_director(interjection_max=1, outburst_max=0)
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [ida.id]]), options)

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id]
    assert "Tom Berg" not in client.listened[2:]
    assert tom.id in r.engine.listening.tasks
    await r.engine.listening.finish()


async def test_a_turn_waiting_for_a_slot_has_not_read_what_came_since(db: SqliteDatabase) -> None:
    """Its prompt is built before it waits, so a message that comes meanwhile stays unanswered."""
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = HeldClient(
        when=speaks("Sally Fisher"),
        act=lambda: asyncio.get_running_loop().call_soon(r.engine.apply, Post("And @Tom?")),
    )
    options = replace(with_director(), ceiling=1)
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]]), options)

    await r.engine.run_beat()

    assert [message.author_id for message in messages(salon.id)] == [None, sally.id, tom.id]
    assert "And @Tom?" not in "".join(item.content for item in client.requests[1].messages)
    assert member(salon.id, tom).turn_seq == 0


async def test_an_outburst_names_only_who_is_awake_when_it_lands(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = HeldClient(
        [
            '{"message": "First point."}',
            '{"message": "No, @Ida.", "mentions": ["Ida Holm"]}',
        ],
        when=is_outburst_request,
        act=lambda: r.engine.apply(Snooze(ida.id)),
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert messages(salon.id)[-1].author_id == tom.id
    assert messages(salon.id)[-1].mention_ids == ()


async def test_an_outburst_is_told_why_the_last_message_was_withheld(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        ['{"message": "A bad line."}', '{"message": "First point."}'],
        guard_script=['{"verdict": "withhold", "category": "hate"}'],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    director = ScriptedDirector([[tom.id], [sally.id]])
    r = rig(salon.id, client, director, with_director(outburst_max=1))

    await r.engine.run(max_beats=2)

    outburst = client.requests[2]
    assert is_outburst_request(outburst)
    assert outburst.messages[2].content.startswith(WITHHELD_NOTE.format(rule="hate"))


async def test_an_outburst_goes_before_the_waiting_listeners(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    eva = make_agent("Eva Lind")
    salon = make_salon(sally, tom, ida, eva)
    client = FakeModelClient(listen_scripts={"Tom Berg": [provoked(1)]})
    options = replace(with_director(outburst_max=1), ceiling=1)
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options)

    await r.engine.run(max_beats=1)

    calls = [(agent_name(item), is_listen_request(item)) for item in client.all_requests]
    assert calls[:5] == [
        ("Sally Fisher", False),
        ("Tom Berg", True),
        ("Ida Holm", True),
        ("Tom Berg", False),
        ("Eva Lind", True),
    ]


async def test_an_interjection_goes_before_the_waiting_listeners(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida, eva = make_agent("Ida Holm"), make_agent("Eva Lind")
    salon = make_salon(sally, tom, ida, eva)
    client = FakeModelClient(listen_scripts={"Tom Berg": [provoked(1)]})
    options = replace(with_director(interjection_max=1, outburst_max=0), ceiling=1)
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [ida.id]]), options)

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id, tom.id]
    calls = [(agent_name(item), is_listen_request(item)) for item in client.all_requests]
    spoke = calls.index(("Ida Holm", False))
    assert calls[spoke + 1 : spoke + 4] == [
        ("Sally Fisher", True),
        ("Tom Berg", False),
        ("Eva Lind", True),
    ]
