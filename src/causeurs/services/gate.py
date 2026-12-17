"""The gate: the password check and the session token, signed with the session secret."""

import hashlib
import hmac
import re

from causeurs.clock import Clock

SESSION_SECONDS = 30 * 24 * 60 * 60
TOKEN_PATTERN = re.compile(r"[0-9]+\.[0-9a-f]{64}")


class Gate:
    """Admits the one user by password and signs the session token."""

    def __init__(self, password: str, secret: str, clock: Clock) -> None:
        self._password = password
        self._secret = secret
        self._clock = clock

    def admits(self, password: str) -> bool:
        """Whether that password is the one the app was given."""
        return hmac.compare_digest(password.encode(), self._password.encode())

    def issue(self) -> str:
        """A token for a session that starts now and lasts SESSION_SECONDS."""
        expires = int(self._clock.now().timestamp()) + SESSION_SECONDS
        return f"{expires}.{self._sign(str(expires))}"

    def valid(self, token: str) -> bool:
        """Whether that token carries our signature and has not expired; never raises."""
        if TOKEN_PATTERN.fullmatch(token) is None:
            return False
        expires, signature = token.split(".")
        if not hmac.compare_digest(signature.encode(), self._sign(expires).encode()):
            return False
        try:
            return int(expires) > self._clock.now().timestamp()
        except ValueError:  # int() refuses a number of more than 4300 digits
            return False

    def _sign(self, expires: str) -> str:
        return hmac.new(self._secret.encode(), expires.encode(), hashlib.sha256).hexdigest()
