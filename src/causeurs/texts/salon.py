"""What the salon's screens say of a salon: its state, its mode, its seats and its changes."""

from collections.abc import Mapping

from causeurs.facts.enums import AgentState, Mode, PauseReason, SalonChange, SalonState

PAUSE_TEXTS: Mapping[PauseReason, str] = {
    PauseReason.CHAIR: "Paused by you.",
    PauseReason.SALON_CAP: "Paused: the salon's token cap is reached.",
    PauseReason.BUDGET: "Paused: the model endpoint says the budget is spent.",
    PauseReason.ERROR: "Paused: something went wrong. The app's log has the details.",
    PauseReason.RESTART: "Paused: the app restarted while the salon was running.",
}

ALL_SALONS = "All salons"
NO_SALON = "No salon here: it may have been deleted."

STATE_NAMES: Mapping[SalonState, str] = {
    SalonState.RUNNING: "Running",
    SalonState.RUNNING_UNATTENDED: "Running, Chair away",
    SalonState.PAUSED: "Paused",
    SalonState.CLOSED: "Closed",
    SalonState.ARCHIVED: "Archived",
}
MODE_LINES: Mapping[Mode, str] = {
    Mode.BABYLON: "Everyone talks: big bursts, jabs allowed. Chaos, on purpose.",
    Mode.FREE_FLOOR: "Whoever is provoked speaks; bursts of up to three.",
    Mode.TOWN_HALL: "One main speaker at a time; hands set the order.",
    Mode.MONTAIGNE: "Frank, in good faith, and self-governing. A good hunt, not a verdict.",
    Mode.CHAIR_LED: "Strictly one at a time, in your order.",
}

SEAT_WORDS: Mapping[AgentState, str] = {
    AgentState.LISTENING: "Listening",
    AgentState.COMPOSING: "Composing",
    AgentState.SHARPENING_EARS: "Sharpening ears",
    AgentState.DOZING: "Dozing",
    AgentState.SPENT: "Cap reached",
    AgentState.UPDATING_MEMORY: "Updating memory",
}
HAND_UP = "Hand up"
SNOOZED = "Snoozed"

LENGTH_HELP: Mapping[str, str] = {
    "conversation_max_tokens": "Tokens the agents read word for word; the older part is summed up.",
    "summary_max_tokens": "Tokens the Rapporteur's summary may take.",
}

CHANGE_TEXTS: Mapping[SalonChange, str] = {
    SalonChange.CHAIR_LEFT: "You left the salon; it carried on without you.",
    SalonChange.CHAIR_RETURNED: "You came back.",
    SalonChange.TOPIC: "The topic is now “{value}”.",
    SalonChange.MODE: "The mode is now {value}.",
    SalonChange.GOAL: "The goal is now “{value}”.",
    SalonChange.INVITED: "You invited {value}.",
    SalonChange.SNOOZED: "You snoozed {value}.",
    SalonChange.WOKEN: "You woke {value}.",
}
CLEARED_TEXTS: Mapping[SalonChange, str] = {
    SalonChange.TOPIC: "The topic was cleared.",
    SalonChange.GOAL: "The goal was cleared.",
}
