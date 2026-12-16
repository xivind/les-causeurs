"""The agent builder's words: each field's label."""

from collections.abc import Mapping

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
}
