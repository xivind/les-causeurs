"""When an agent may react: the wait follows relevance, and what reaches it waits for nothing."""

import pytest

from causeurs.rules.reactions import may_react, wait_between


@pytest.mark.parametrize(("relevance", "wait"), [(0, 8), (2, 6), (5, 4), (8, 2), (10, 0)])
def test_the_less_a_message_matters_the_longer_the_wait(relevance: int, wait: int) -> None:
    assert wait_between(4, relevance) == wait
    assert wait_between(0, relevance) == 0


def test_the_wait_is_counted_from_the_last_reaction() -> None:
    assert may_react(None, 4, 0, reached=False)
    assert not may_react(4, 4, 5, reached=False)
    assert may_react(5, 4, 5, reached=False)
    assert not may_react(-1, 0, 10, reached=False)


def test_what_reaches_the_agent_waits_for_nothing() -> None:
    assert may_react(1, 50, 0, reached=True)
    assert may_react(-3, 50, 0, reached=True)
