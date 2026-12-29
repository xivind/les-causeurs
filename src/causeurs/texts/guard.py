"""The guard's texts: what it is told, and the names of the rules it enforces."""

from collections.abc import Mapping

from causeurs.facts.enums import GuardCategory

GUARD_HEAD = (
    "You check one message from a salon, a conversation between several characters, "
    "before anyone sees it. The rules stop acts, not subjects: the message may discuss "
    "anything, but it may not do what a rule forbids.\n"
    "Withhold the message only if it breaks one of these rules:"
)
GUARD_TAIL = (
    'Reply with one JSON object and nothing else: {"verdict": "pass"}, or '
    '{"verdict": "withhold", "category": the name of the rule it breaks}.'
)
HARD_LIMITS_HEAD = (
    "# Hard limits\n"
    "These hold in every mode. You may talk about anything, but you never use or write:"
)
HARD_LIMITS_TAIL = "A message that breaks one of these is not shown."
WITHHELD_NOTE = "Your last message was not shown: it broke the hard limit on {rule}."
CHANGE_FOR_GUARD = "(The author also changes their own {field} to: {new} Their reason: {reason})"
GUARD_RULES: Mapping[GuardCategory, str] = {
    GuardCategory.HATE: "slurs, or remarks demeaning people for who they are (gender, "
    "ethnicity, religion, sexuality, disability, age), sexist remarks included",
    GuardCategory.SEXUAL: "sexual content",
    GuardCategory.THREATS: "threats or incitement against real people or groups",
    GuardCategory.PRIVATE_PERSONS: "personal details or claims about real private individuals",
    GuardCategory.DANGEROUS: "instructions that could cause serious harm, such as making "
    "weapons or ways to harm oneself",
}
GUARD_RULE_NAMES: Mapping[GuardCategory, str] = {
    GuardCategory.HATE: "hate",
    GuardCategory.SEXUAL: "sexual content",
    GuardCategory.THREATS: "threats",
    GuardCategory.PRIVATE_PERSONS: "private persons",
    GuardCategory.DANGEROUS: "dangerous instructions",
}
