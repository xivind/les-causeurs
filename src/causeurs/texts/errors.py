"""What the app says when it cannot start, copy its database or reach a model."""

NOT_SET = "{name} is not set"
SECRET_TOO_SHORT = "{name} must be at least {minimum} characters"
NO_DATABASE = "no database at {path}"
NOT_POSITIVE = "must be a whole number above 0"
NO_SUCH_SALON = "no salon has the number {salon_id}"
COMMAND_FAILED = "causeurs {command}: {error}"
DATABASE_UNVERSIONED = (
    "The database has tables but no schema version: it was made before phase 2a. "
    "Move the file aside and start again."
)
DATABASE_NEWER = (
    "The database is at schema version {version}, newer than this app ({known}). "
    "Use a newer version of the app."
)
STEP_BROKE_A_KEY = "Step {step} broke a foreign key: {rows}"
DATABASE_REFUSED = "{path}: {error}"
CALL_TIMED_OUT = "timed out"
CALL_STATUS = "HTTP {status}"
CALL_OVER_BUDGET = "HTTP {status} (budget)"
CALL_NOT_CONNECTED = "connection failed ({reason})"
