"""What the salon page says about the salon itself."""

from collections.abc import Mapping

from causeurs.facts.enums import PauseReason

PAUSE_TEXTS: Mapping[PauseReason, str] = {
    PauseReason.CHAIR: "Paused by you.",
    PauseReason.SALON_CAP: "Paused: the salon's token cap is reached.",
    PauseReason.BUDGET: "Paused: the model endpoint says the budget is spent.",
    PauseReason.ERROR: "Paused: something went wrong. The app's log has the details.",
    PauseReason.RESTART: "Paused: the app restarted while the salon was running.",
}
