"""The agents' screens' words: labels, the traits' ends, the effort levels, the Tech help."""

from collections.abc import Mapping

ALL_AGENTS = "All agents"
NO_AGENT = "No agent here: it may have been deleted."

FIELD_LABELS: Mapping[str, str] = {
    "name": "Name",
    "hue": "Colour",
    "role": "Role",
    "company": "Company",
    "politeness": "Politeness",
    "intensity": "Intensity",
    "verbosity": "Verbosity",
    "curiosity": "Curiosity",
    "contrarianism": "Contrarianism",
    "knowledge": "Knowledge",
    "positions": "Positions",
    "motivation": "Motivation",
    "assumptions": "Assumptions",
    "model": "Model",
    "temperature": "Temperature",
    "max_tokens": "Max length",
    "reasoning_effort": "Reasoning effort",
    "token_cap": "Token cap",
    "takes_notes": "Take notes",
    "changes_itself": "Change itself",
    "memory": "Memories",
    "memory_notes": "Stored memories",
    "knowledge_notes": "Stored knowledge",
}

TRAIT_ENDS: Mapping[str, tuple[str, str]] = {
    "politeness": ("Blunt", "Courteous"),
    "intensity": ("Mild", "Fierce"),
    "verbosity": ("Terse", "Expansive"),
    "curiosity": ("Settled", "Searching"),
    "contrarianism": ("Agreeable", "Contrary"),
}

EFFORT_LABELS: Mapping[str, str] = {
    "model_default": "Model default",
    "off": "Off",
    "low": "Low",
    "medium": "Medium",
    "high": "High",
}

TECH_HELP: Mapping[str, str] = {
    "temperature": "{minimum} to {maximum}. Default {default}.",
    "max_tokens": "Tokens per message, {minimum} to {maximum}. Default {default}.",
    "reasoning_effort": "Default: {default}.",
    "token_cap": "Listening and speaking together, {minimum} to {maximum}. Default {default}.",
    "takes_notes": "The agent notes what it wants to keep, and reads its notes in every salon. "
    "Default: {default}.",
    "changes_itself": "The agent may change its views and its temperament when it speaks. "
    "Default: {default}.",
}
