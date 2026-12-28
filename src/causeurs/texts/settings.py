"""The settings' words: every setting's label and explanation, keyed by text key, and what the
settings' screens say around them."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class SettingText:
    """A setting's label and its one-line explanation."""

    label: str
    explanation: str


GUARD_MODEL_EMPTY = "each agent's own model"
AGENT_MODEL_EMPTY = "none"
GUARDRAIL_OFF_TITLE = "Turn off the guardrail on {rule}?"
GUARDRAIL_OFF_TEXT = (
    "Agents are no longer told this limit, and messages that break it are no longer withheld, "
    "in every salon and every mode."
)
GUARDRAIL_OFF_ACTION = "Turn off"
CEILING_TITLE = "Raise the ceiling of {mode} to {value}?"
CEILING_TEXT = (
    "At 6, agents may threaten each other in character, and the Rapporteur no longer remarks on "
    "the tone. Threats against real people are still withheld while that guardrail is on."
)
CEILING_ACTION = "Raise the ceiling"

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
    "run.reaction_rest": SettingText(
        "Messages between reactions",
        "How many messages an agent lets pass between its reactions: fewer when a message matters "
        "to it, more when it does not, and none when it is named or challenged. At 0 it may react "
        "to every message, once.",
    ),
    "prompt.quote_max_chars": SettingText(
        "Quote length", "How many characters of a message a quote or a reaction shows."
    ),
    "prompt.reasoning_allowance_tokens": SettingText(
        "Reasoning allowance",
        "Tokens added to every call's limit for hidden reasoning, so a short limit never leaves "
        "an agent speechless. Tidying its notes takes the most thought, so it gets twice as much.",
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
    "evolution.memory_max_tokens": SettingText(
        "Memory size",
        "How many tokens an agent's own notes may take, on memory and on knowledge together. "
        "Past it, the agent tidies them, in a call of its own. Every call it makes carries them.",
    ),
    "evolution.tidied_share": SettingText(
        "Tidied size",
        "How much of the memory size an agent is asked to fill when it tidies its notes, so that "
        "the next note does not set off another tidying.",
    ),
    "evolution.view_max_tokens": SettingText(
        "View length",
        "How many tokens an agent's positions, motivation or assumptions may each grow to by its "
        "own changes. The reason it gives for a change may be as long.",
    ),
    "evolution.trait_step": SettingText(
        "Trait step", "How far an agent may move one of its traits in one change."
    ),
    "evolution.trait_rest": SettingText(
        "Messages between trait changes",
        "How many of its own messages an agent lets pass after changing a trait, before it may "
        "change one again.",
    ),
    "evolution.trait_reach": SettingText(
        "Trait reach",
        "How far an agent may move a trait from the number you gave it. At 10 there is no limit.",
    ),
    "agent.model": SettingText(
        "Model", "The model a new agent listens and speaks with, unless you pick another for it."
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
    "agent.takes_notes": SettingText(
        "Take notes",
        "Whether an agent notes what it wants to keep, and reads its notes in every salon.",
    ),
    "agent.changes_itself": SettingText(
        "Change itself",
        "Whether an agent may change its own views and temperament when it speaks.",
    ),
    "salon.token_cap": SettingText(
        "Salon token cap", "The most tokens a new salon may spend; every salon has one."
    ),
    "salon.max_agents": SettingText(
        "Agent limit",
        "The most agents awake in a new salon; each one adds a listen call to every message.",
    ),
    "salon.conversation_max_tokens": SettingText(
        "Conversation length",
        "How many tokens of conversation the agents of a new salon read word for word. Past it, "
        "the Rapporteur sums up the older part, and the newest half stays. Longer costs more: "
        "every call sends it all.",
    ),
    "salon.summary_max_tokens": SettingText(
        "Summary length",
        "The most tokens the Rapporteur's summary may take in a new salon. Every call carries it "
        "once there is one.",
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
    "guard.temperature": SettingText(
        "Guard temperature",
        "How freely the guard's model picks its answer. Raise it only if the model refuses 0.",
    ),
    "arc.window": SettingText(
        "Window", "How many of the latest messages the salon's state is measured over."
    ),
    "arc.sides_min": SettingText(
        "Taking sides",
        "The share of reports that agree or disagree, at or above which the salon can be in "
        "Debate or Converging.",
    ),
    "arc.disagreement_high": SettingText(
        "Debate from",
        "The share of disagreement among those taking sides at which the salon is in Debate.",
    ),
    "arc.agreement_high": SettingText(
        "Converging from",
        "The share of agreement among those taking sides at which the salon is Converging.",
    ),
    "arc.opening_max": SettingText(
        "Opening length",
        "The most messages the Opening lasts, if not everyone has spoken by then.",
    ),
    "arc.heat_decay": SettingText(
        "Heat decay",
        "How much of the heat each message keeps from the one before: 0.8 keeps four fifths.",
    ),
    "arc.heat_sharp": SettingText(
        "Heat: sharp",
        "What a message adds to the heat when every report on it calls it sharp.",
    ),
    "arc.heat_personal": SettingText(
        "Heat: personal",
        "What a message adds to the heat when every report on it calls it personal.",
    ),
    "arc.heat_humiliating": SettingText(
        "Heat: humiliating",
        "What a message adds to the heat when every report on it calls it humiliating.",
    ),
    "arc.heat_threatening": SettingText(
        "Heat: threatening",
        "What a message adds to the heat when every report on it calls it threatening.",
    ),
    "arc.servile_min": SettingText(
        "Servile reports",
        "How many reports in the window that agree while challenged, without being moved, make "
        "agreement too early.",
    ),
    "arc.repeats_high": SettingText(
        "Circling from",
        "The share of reports saying a message repeats a point at which the salon is circling, "
        "if no one in the window was moved.",
    ),
    "arc.scatter_high": SettingText(
        "Scattering from",
        "The share of reports saying a message forks or ignores the thread at which the salon is "
        "scattering.",
    ),
    "arc.remark_cooldown": SettingText(
        "Remark cooldown",
        "The fewest messages between two of the Rapporteur's remarks; a message over the "
        "ceiling is remarked on at once.",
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
    "mode.interjection_cooldown": SettingText(
        "Interjection cooldown",
        "How many messages must pass after the one an agent cut in on before it cuts in "
        "again; its own cut-in is one of them.",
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
    "mode.early_agreement_factor": SettingText(
        "Early agreement factor",
        "What the minority bonus is multiplied by while the salon agrees too early.",
    ),
    "mode.glasl_ceiling": SettingText(
        "Glasl ceiling",
        "How far the tone may go: 1 calm, 2 sharp, 4 personal, 5 humiliating, 6 threatening. "
        "The Rapporteur remarks at once on a message past it.",
    ),
    "mode.patience": SettingText(
        "Patience",
        "For how many messages a problem must last before the Rapporteur remarks on it.",
    ),
    "mode.heat_challenge": SettingText(
        "Heat: challenged",
        "What a message adds to the heat when every report on it says it challenged the listener.",
    ),
    "mode.acts_on_early_agreement": SettingText(
        "Remarks on early agreement",
        "Whether the Rapporteur remarks when the salon agrees too early.",
    ),
    "mode.acts_on_circling": SettingText(
        "Remarks on circling", "Whether the Rapporteur remarks when the salon goes in circles."
    ),
    "mode.acts_on_scattering": SettingText(
        "Remarks on scattering", "Whether the Rapporteur remarks when the salon scatters."
    ),
    "mode.acts_on_ceiling": SettingText(
        "Remarks on the ceiling",
        "Whether the Rapporteur remarks when a message goes past the Glasl ceiling.",
    ),
    "mode.midpoint_remark": SettingText(
        "Midpoint remark",
        "Whether the Rapporteur asks what has been learned when half the salon's tokens are spent.",
    ),
}

ALL_SETTINGS = "All settings"
NO_SETTINGS = "No such settings here."

SECTION_TITLES: Mapping[str, str] = {
    "rapporteur": "The Rapporteur",
    "calls": "Calls and lengths",
    "agents": "Agent defaults",
    "salons": "Salons",
    "modes": "Modes",
    "guardrails": "Guardrails",
}
SECTION_INTROS: Mapping[str, str] = {
    "rapporteur": (
        "The salon's own voice: it takes no part in the floor. It sums up what the agents no "
        "longer read word for word, and remarks on how the conversation is going."
    ),
    "calls": (
        "How many model calls run at once, and how much each may read and write. A running salon "
        "takes up a change at its next beat; Calls at once, at its next start."
    ),
    "agents": (
        "A new agent starts with a copy of these. Changing one changes no agent you already have."
    ),
    "salons": "What a new salon starts with. You can set each anew for every salon you make.",
    "modes": (
        "Each mode is a preset, shared by every salon that uses it. A running salon takes up a "
        "change at its next beat."
    ),
    "guardrails": (
        "What no agent may write, in any mode. A running salon takes up a change at its next beat."
    ),
}

WHO_SPEAKS = "Who speaks"
THE_ARC = "The arc"
THE_ARC_NOTE = "Read-only, except the Glasl ceiling and patience."
SHARED = "Same in every mode"
SHARED_NOTE = "How engagement and the arc are measured. Read-only."
THE_GUARD = "The guard"
GUARD_MODEL_NOTE = "Each agent's model is tested on the agent's own page."
GUARD_TEMPERATURE_NOTE = (
    "0 keeps the guard as steady as it can be: the same message should get the same verdict."
)
HOW_IT_WRITES = "How it writes"
CALLS = "Calls"
LENGTHS = "Lengths"
REACTIONS = "Reactions"
MODEL_DEFAULTS = "Model defaults"
MEMORY_AND_CHANGE = "Memory and change"
EVERY_NEW_SALON = "Every new salon"
THE_HARD_LIMITS = "The hard limits"

RAPPORTEUR_MODEL = SettingText(
    "Model",
    "The model that writes the summary of a long conversation. Without one there is no summary: "
    "the older part just leaves what the agents read. The remarks are fixed texts and need none.",
)
RAPPORTEUR_TEMPERATURE = SettingText(
    "Temperature",
    "How freely the model writes. Low keeps the summary close to what was said.",
)
RAPPORTEUR_EFFORT = SettingText(
    "Reasoning effort",
    "How hard the model thinks before it writes; model default sends nothing. The floor waits "
    "while a summary is written.",
)
FLOOR_RULES: Mapping[str, str] = {
    "score": "By score",
    "queue": "By the queue of hands",
    "chair": "By the Chair",
}

LIMITS = "{minimum} to {maximum}"
LIMITS_AND_DEFAULT = "{limits}. Default {default}."
LIMITS_THEN_DEFAULT = "{limits} · default {default}"
DEFAULT = "Default: {default}"
CONFIRMS_ABOVE = "; above {value} asks you to confirm"
