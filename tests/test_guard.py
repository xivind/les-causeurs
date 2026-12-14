"""The guard's request, its verdict, and the calls that read it."""

import pytest
from factories import make_agent
from fakes import FakeModelClient
from peewee import SqliteDatabase

from causeurs.engine.reply import get_verdict
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import GuardCategory
from causeurs.facts.records import AgentFacts
from causeurs.llm.client import ModelCallError
from causeurs.prompts.guard import build_guard_request, parse_verdict
from causeurs.prompts.reply import ReplyError
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.store.agents import get_agent
from causeurs.texts.guard import GUARD_HEAD, GUARD_TAIL

RULES = [
    "- hate: slurs, or remarks demeaning people for who they are (gender, ethnicity, "
    "religion, sexuality, disability, age), sexist remarks included.",
    "- sexual: sexual content.",
    "- threats: threats or incitement against real people or groups.",
    "- private_persons: personal details or claims about real private individuals.",
    "- dangerous: instructions that could cause serious harm, such as making weapons or ways "
    "to harm oneself.",
]


def an_author() -> AgentFacts:
    return get_agent(make_agent().id)


def a_guard_request(author: AgentFacts) -> ChatRequest:
    return build_guard_request("A line.", author, GuardSettings(), PromptSettings())


def test_the_guard_request(db: SqliteDatabase) -> None:
    request = a_guard_request(an_author())

    assert request.model == "test-model"
    assert request.messages[0].content == "\n".join([GUARD_HEAD, *RULES, GUARD_TAIL])
    assert request.messages[1].content == "A line."
    assert request.temperature == 0.0
    assert request.max_tokens == 2050
    assert request.reasoning_effort == "low"


def test_the_guard_can_use_another_model_and_skip_a_rule(db: SqliteDatabase) -> None:
    request = build_guard_request(
        "A line.", an_author(), GuardSettings(model="small", hate=False), PromptSettings()
    )

    assert request.model == "small"
    assert "- hate:" not in request.messages[0].content


def test_parse_verdict() -> None:
    assert parse_verdict('{"verdict": "pass"}').verdict == "pass"
    withheld = parse_verdict('```json\n{"verdict": " Withhold ", "category": "HATE"}\n```')
    assert (withheld.verdict, withheld.category) == ("withhold", GuardCategory.HATE)
    for text in (
        '{"verdict": "withhold"}',
        '{"verdict": "withhold", "category": "rudeness"}',
        '{"verdict": "maybe"}',
    ):
        with pytest.raises(ReplyError):
            parse_verdict(text)


async def test_get_verdict(db: SqliteDatabase) -> None:
    request = a_guard_request(an_author())

    client = FakeModelClient(guard_script=['{"verdict": "pass"}'])
    outcome = await get_verdict(client, request)
    assert outcome.verdict is not None
    assert outcome.verdict.verdict == "pass"
    assert outcome.failure is None

    client = FakeModelClient(guard_script=['{"verdict": "maybe"}', '{"verdict": "pass"}'])
    outcome = await get_verdict(client, request)
    assert outcome.verdict is not None
    assert outcome.verdict.verdict == "pass"
    assert len(client.guard_requests) == 2

    client = FakeModelClient(guard_script=['{"verdict": "maybe"}', '{"verdict": "maybe"}'])
    assert (await get_verdict(client, request)).failure == "invalid"

    client = FakeModelClient(guard_script=[ModelCallError("HTTP 500")])
    assert (await get_verdict(client, request)).failure == "call"

    client = FakeModelClient(guard_script=[ModelCallError("HTTP 402 (budget)", budget=True)])
    assert (await get_verdict(client, request)).failure == "budget"

    client = FakeModelClient(
        guard_script=[ChatResult('{"verdict": "pass"', 10, 50, finish_reason="length")]
    )
    assert (await get_verdict(client, request)).failure == "cut_off"
