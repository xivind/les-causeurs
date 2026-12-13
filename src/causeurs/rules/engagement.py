"""The engagement rules: hearing moves the level, low reports doze, words wake."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from causeurs.facts.enums import AgentState
from causeurs.facts.records import AgentFacts

TRAIT_SCALE = 10


@dataclass(frozen=True)
class EngagementSettings:
    """How listening turns into engagement, dozing and waking. Phase 2d stores them."""

    smoothing: float = 0.3
    sharp_ears_from: float = 7.5
    doze_below: float = 3.0
    doze_after: int = 4
    doze_curiosity_messages: int = 4
    wake_words: int = 2
    wake_word_min_length: int = 5
    wake_curious_from: int = 7
    wake_engagement: float = 5.0
    awake_min: int = 2


@dataclass(frozen=True)
class Engagement:
    """An agent's engagement level and how many low reports it heard in a row."""

    level: float
    low_streak: int


@dataclass(frozen=True)
class WakeCheck:
    """What might wake a dozing agent: a message, a mention of it and a quote of it."""

    text: str
    mentioned: bool
    quotes_agent: bool


COMMON_WORDS: frozenset[str] = frozenset(
    [
        "about",
        "above",
        "after",
        "again",
        "against",
        "being",
        "below",
        "between",
        "could",
        "doing",
        "during",
        "every",
        "first",
        "great",
        "having",
        "their",
        "theirs",
        "there",
        "these",
        "those",
        "think",
        "through",
        "under",
        "until",
        "where",
        "which",
        "while",
        "would",
        "should",
        "other",
        "others",
        "really",
        "something",
        "thing",
        "things",
        "because",
        "maybe",
        "perhaps",
        "still",
        "never",
        "always",
        "might",
        "shall",
        "yours",
        "yourself",
        "itself",
        "himself",
        "herself",
        "ourselves",
        "themselves",
        "without",
        "within",
        "before",
        "people",
        "point",
        "right",
        "salon",
        "chair",
    ]
)


def after_hearing(
    state: Engagement, relevances: Sequence[int], settings: EngagementSettings
) -> Engagement:
    """The level after hearing those reports, in order, and the low streak they leave."""
    level, low_streak = state.level, state.low_streak
    for relevance in relevances:
        level += settings.smoothing * (relevance - level)
        low_streak = low_streak + 1 if level < settings.doze_below else 0
    return Engagement(level, low_streak)


def doze_limit(curiosity: int, settings: EngagementSettings) -> int:
    """How many low reports in a row this agent needs before it may doze."""
    return settings.doze_after + round(settings.doze_curiosity_messages * curiosity / TRAIT_SCALE)


def should_doze(
    state: Engagement, curiosity: int, awake_others: int, settings: EngagementSettings
) -> bool:
    """Whether the agent dozes: its streak is long enough and enough others are awake."""
    return (
        state.low_streak >= doze_limit(curiosity, settings) and awake_others >= settings.awake_min
    )


def awake_state(level: float, settings: EngagementSettings) -> AgentState:
    """The state of an awake agent: sharpening its ears, or just listening."""
    return AgentState.SHARPENING_EARS if level >= settings.sharp_ears_from else AgentState.LISTENING


def content_words(text: str, settings: EngagementSettings) -> set[str]:
    """The text's words worth waking for: long enough and not common."""
    words = re.findall(r"[^\W\d_]+", text.casefold())
    return {
        word
        for word in words
        if len(word) >= settings.wake_word_min_length and word not in COMMON_WORDS
    }


def wakes(check: WakeCheck, agent: AgentFacts, settings: EngagementSettings) -> bool:
    """Whether the message wakes the agent: a mention, a quote, or enough shared words."""
    if check.mentioned or check.quotes_agent:
        return True
    profile = agent.profile
    own = content_words(
        " ".join((profile.role, profile.positions, profile.motivation, profile.assumptions)),
        settings,
    )
    shared = len(content_words(check.text, settings) & own)
    wanted = settings.wake_words
    if profile.curiosity >= settings.wake_curious_from:
        wanted = max(1, wanted - 1)
    return shared >= wanted
