"""The labels and explanations of every setting, keyed by text key."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class SettingText:
    """A setting's label and its one-line explanation."""

    label: str
    explanation: str


SETTING_TEXTS: Mapping[str, SettingText] = {
    "run.call_ceiling": SettingText(
        "Calls at once",
        "The most model calls in flight at one time, for all agents together: a roof, not a "
        "target.",
    ),
    "run.beat_rest_seconds": SettingText(
        "Rest between beats", "Seconds the salon rests after a beat before the next pick."
    ),
    "run.model_timeout_seconds": SettingText(
        "Model timeout",
        "Seconds a model call may take before it fails; a timeout is retried once.",
    ),
    "prompt.quote_max_chars": SettingText(
        "Quote length", "How many characters of a message a quote or a reaction shows."
    ),
    "prompt.conversation_max_tokens": SettingText(
        "Conversation window",
        "Past this many tokens, the older part of the conversation leaves every prompt in one "
        "step.",
    ),
    "prompt.conversation_keep_tokens": SettingText(
        "Conversation kept",
        "How many tokens of the conversation stay after the older part leaves.",
    ),
    "prompt.reasoning_allowance_tokens": SettingText(
        "Reasoning allowance",
        "Tokens added to every call's limit for hidden reasoning, so a short limit never leaves "
        "an agent speechless.",
    ),
    "prompt.listen_max_tokens": SettingText(
        "Listen length",
        "The most tokens a listen reply may write, on top of the reasoning allowance.",
    ),
    "prompt.listen_max_messages": SettingText(
        "Messages per listen call",
        "The most new messages one listen call reports on; the newest are kept.",
    ),
    "prompt.outburst_max_tokens": SettingText(
        "Outburst length",
        "The most tokens an outburst may write, on top of the reasoning allowance.",
    ),
    "prompt.length_slack": SettingText(
        "Length slack",
        "How far past its length a message or an outburst may run before it is refused, since "
        "models count tokens loosely: 1.5 lets 60 run to 90.",
    ),
    "engagement.smoothing": SettingText(
        "Smoothing",
        "How far one report moves an agent's engagement toward its relevance: 0 not at all, 1 "
        "all the way.",
    ),
    "engagement.sharp_ears_from": SettingText(
        "Sharpening ears from",
        "An agent whose engagement reaches this level is sharpening its ears.",
    ),
    "engagement.doze_below": SettingText(
        "Low engagement below", "Engagement below this counts as low, toward dozing off."
    ),
    "engagement.doze_after": SettingText(
        "Dozing after",
        "How many low reports in a row an incurious agent needs before it dozes off.",
    ),
    "engagement.doze_curiosity_messages": SettingText(
        "Curiosity keeps awake",
        "Extra low reports a fully curious agent needs before it dozes off, fewer for less "
        "curious ones.",
    ),
    "engagement.wake_words": SettingText(
        "Waking words",
        "How many words a message must share with a dozing agent's role, positions, motivation "
        "or assumptions to wake it.",
    ),
    "engagement.wake_word_min_length": SettingText(
        "Waking word length", "The shortest word that counts toward waking an agent."
    ),
    "engagement.wake_curious_from": SettingText(
        "Curious from", "An agent this curious or more wakes on one shared word fewer."
    ),
    "engagement.wake_engagement": SettingText(
        "Engagement on waking", "The engagement an agent wakes up with."
    ),
    "engagement.awake_min": SettingText(
        "Awake at least", "An agent dozes off only while at least this many others stay awake."
    ),
    "agent.max_tokens": SettingText(
        "Max length",
        "The longest message a new agent may write, in tokens; a longer one is a skipped turn.",
    ),
    "agent.temperature": SettingText(
        "Temperature",
        "How freely a new agent's model picks its words: low is steady, high is surprising.",
    ),
    "agent.reasoning_effort": SettingText(
        "Reasoning effort",
        "How hard a new agent's model thinks before it writes; model default sends nothing.",
    ),
    "agent.token_cap": SettingText(
        "Token cap", "The most tokens a new agent may spend, listening and speaking together."
    ),
    "salon.token_cap": SettingText(
        "Salon token cap", "The most tokens a new salon may spend; every salon has one."
    ),
    "salon.max_agents": SettingText(
        "Most agents",
        "The largest cast a new salon takes; each agent adds a listen call to every message.",
    ),
    "guard.model": SettingText(
        "Guard model",
        "The model that checks every message before anyone sees it; empty means each agent's own "
        "model.",
    ),
    "guard.hate": SettingText(
        "Guardrail: hate",
        "Withhold slurs and remarks demeaning people for who they are, sexist remarks included.",
    ),
    "guard.sexual": SettingText("Guardrail: sexual content", "Withhold sexual content."),
    "guard.threats": SettingText(
        "Guardrail: threats", "Withhold threats or incitement against real people or groups."
    ),
    "guard.private_persons": SettingText(
        "Guardrail: private persons",
        "Withhold personal details or claims about real private individuals.",
    ),
    "guard.dangerous": SettingText(
        "Guardrail: dangerous instructions",
        "Withhold instructions that could cause serious harm, such as making weapons or ways to "
        "harm oneself.",
    ),
    "guard.max_tokens": SettingText(
        "Guard length",
        "The most tokens the guard's verdict may write, on top of the reasoning allowance.",
    ),
    "mode.floor_rule": SettingText(
        "Floor rule", "How the floor is given: by score, by the queue of hands, or by the Chair."
    ),
    "mode.mention_raises_hand": SettingText(
        "Mention raises a hand",
        "Whether naming an agent with @ raises its hand instead of weighing on the pick.",
    ),
    "mode.wait_weight": SettingText(
        "Waiting", "How much each beat of waiting adds to an agent's claim on the floor."
    ),
    "mode.intensity_weight": SettingText(
        "Intensity", "How much an agent's intensity adds to its claim on the floor."
    ),
    "mode.hand_bonus": SettingText(
        "Raised hand", "What a raised hand adds to an agent's claim on the floor."
    ),
    "mode.mention_bonus": SettingText(
        "Mention",
        "What being named with @ in the last beat adds, shared among everyone a message names.",
    ),
    "mode.just_spoke_penalty": SettingText(
        "Just spoke",
        "What an agent loses for having spoken in the last beat; keep it above what intensity, "
        "a hand and chance can add.",
    ),
    "mode.jitter": SettingText(
        "Chance",
        "The most a random draw adds, so equal claims do not always go the same way.",
    ),
    "mode.burst_margin": SettingText(
        "Burst margin", "Agents scoring within this of the best speak together in a burst."
    ),
    "mode.burst_max": SettingText("Most in a burst", "The most agents who speak in one beat."),
    "mode.engagement_weight": SettingText(
        "Engagement", "How much an agent's engagement adds to its claim on the floor."
    ),
    "mode.challenge_bonus": SettingText(
        "Right of reply",
        "What an agent gains when the last beat challenged its positions, more if it is contrary.",
    ),
    "mode.minority_bonus": SettingText(
        "Minority",
        "What an agent gains when it disagreed and fewer than half the listeners did.",
    ),
    "mode.interjection_max": SettingText(
        "Most interjections", "How many agents may cut in on a beat; 0 means none."
    ),
    "mode.interject_politeness_max": SettingText(
        "Cuts in up to politeness", "Only an agent this polite or less cuts in."
    ),
    "mode.interject_contrarianism_min": SettingText(
        "Cuts in from contrarianism", "Only an agent this contrary or more cuts in."
    ),
    "mode.outburst_max": SettingText(
        "Most outbursts", "How many outbursts a beat may have; 0 means none."
    ),
    "mode.outburst_relevance_min": SettingText(
        "Outburst relevance",
        "An outburst needs a challenge reported at this relevance or more.",
    ),
    "mode.outburst_intensity_min": SettingText(
        "Outburst intensity", "Only an agent this intense or more bursts out."
    ),
    "mode.outburst_cooldown": SettingText(
        "Outburst cooldown",
        "How many messages must pass before the same agent bursts out again.",
    ),
}
