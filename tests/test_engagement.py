"""The engagement rules: hearing moves the level, low reports doze, words wake."""

from causeurs.facts.enums import AgentKind, AgentState, ReasoningEffort
from causeurs.facts.records import AgentFacts, AgentProfile
from causeurs.rules.engagement import (
    Engagement,
    EngagementSettings,
    WakeCheck,
    after_hearing,
    awake_state,
    content_words,
    doze_limit,
    should_doze,
    wakes,
)

SETTINGS = EngagementSettings()


def agent_facts(*, curiosity: int = 5, role: str = "", positions: str = "") -> AgentFacts:
    return AgentFacts(
        id=1,
        name="Ida Holm",
        profile=AgentProfile(curiosity=curiosity, role=role, positions=positions),
        model="test-model",
        temperature=0.8,
        max_tokens=600,
        reasoning_effort=ReasoningEffort.MODEL_DEFAULT,
        token_cap=10_000,
        kind=AgentKind.MEMBER,
    )


def test_engagement_moves_halfway_to_each_relevance() -> None:
    state = after_hearing(Engagement(5.0, 0), [9], SETTINGS)

    assert state.level == 7.0
    assert after_hearing(state, [1], SETTINGS).level == 4.0


def test_the_low_streak_counts_and_resets() -> None:
    state = Engagement(5.0, 0)
    levels, streaks = [], []
    for relevance in (0, 0, 0):
        state = after_hearing(state, [relevance], SETTINGS)
        levels.append(state.level)
        streaks.append(state.low_streak)

    assert levels == [2.5, 1.25, 0.625]
    assert streaks == [1, 2, 3]
    state = after_hearing(state, [9], SETTINGS)
    assert state.level == 4.8125
    assert state.low_streak == 0


def test_curiosity_holds_off_dozing() -> None:
    assert doze_limit(0, SETTINGS) == 4
    assert doze_limit(5, SETTINGS) == 6
    assert doze_limit(10, SETTINGS) == 8


def test_no_doze_below_the_awake_minimum() -> None:
    state = Engagement(1.0, doze_limit(5, SETTINGS))

    assert should_doze(state, 5, 2, SETTINGS)
    assert not should_doze(state, 5, 1, SETTINGS)


def test_sharpening_ears() -> None:
    assert awake_state(7.0, SETTINGS) == AgentState.SHARPENING_EARS
    assert awake_state(6.9, SETTINGS) == AgentState.LISTENING


def test_content_words() -> None:
    assert content_words("The Semiotician's triangle, again and again: 42 meanings!", SETTINGS) == {
        "semiotician",
        "triangle",
        "meanings",
    }


def test_named_or_quoted_always_wakes() -> None:
    agent = agent_facts(role="software architect")

    assert wakes(WakeCheck("anything at all", True, False), agent, SETTINGS)
    assert wakes(WakeCheck("anything at all", False, True), agent, SETTINGS)
    assert not wakes(WakeCheck("anything at all", False, False), agent, SETTINGS)


def test_two_shared_words_wake() -> None:
    agent = agent_facts(role="software architect")

    assert wakes(WakeCheck("software and the architect agree", False, False), agent, SETTINGS)
    assert not wakes(WakeCheck("software alone", False, False), agent, SETTINGS)


def test_a_curious_agent_wakes_on_one_word() -> None:
    agent = agent_facts(curiosity=7, role="software architect")

    assert wakes(WakeCheck("software alone", False, False), agent, SETTINGS)
