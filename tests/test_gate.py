"""The gate: only the right password is admitted, and the session token is signed and expires."""

import hashlib
import hmac

from fakes import FakeClock

from causeurs.services.gate import SESSION_SECONDS, Gate

SECRET = "s" * 32


def a_gate(clock: FakeClock, secret: str = SECRET) -> Gate:
    return Gate("open sesame", secret, clock)


def test_only_the_password_is_admitted() -> None:
    gate = a_gate(FakeClock())

    assert gate.admits("open sesame") is True
    assert gate.admits("open sesame ") is False
    assert gate.admits("Open sesame") is False
    assert gate.admits("") is False


def test_a_token_is_valid_for_thirty_days() -> None:
    clock = FakeClock()
    gate = a_gate(clock)
    token = gate.issue()

    assert gate.valid(token) is True
    clock.advance(SESSION_SECONDS - 1)
    assert gate.valid(token) is True
    clock.advance(1)
    assert gate.valid(token) is False


def test_a_token_is_its_expiry_and_signature() -> None:
    gate = a_gate(FakeClock())

    signature = hmac.new(SECRET.encode(), b"1799020800", hashlib.sha256).hexdigest()

    assert gate.issue() == f"1799020800.{signature}"


def test_a_tampered_token_is_refused() -> None:
    gate = a_gate(FakeClock())
    expires, signature = gate.issue().split(".")
    flipped = "1" if signature.endswith("0") else "0"

    assert gate.valid(f"{int(expires) + 1}.{signature}") is False
    assert gate.valid(f"{expires}.{signature[:-1]}{flipped}") is False


def test_a_token_from_another_secret_is_refused() -> None:
    clock = FakeClock()
    gate = a_gate(clock)

    assert gate.valid(a_gate(clock, "t" * 32).issue()) is False


def test_a_correctly_signed_absurd_expiry_is_refused() -> None:
    gate = a_gate(FakeClock())
    expires = "9" * 5000
    signature = hmac.new(SECRET.encode(), expires.encode(), hashlib.sha256).hexdigest()

    assert gate.valid(f"{expires}.{signature}") is False


def test_any_string_is_answered() -> None:
    gate = a_gate(FakeClock())

    for token in ("", ".", "abc", "1.2.3", "x.y", "-1.ab", "١٢٣.ab", "1.é", gate.issue() + ".1"):
        assert gate.valid(token) is False


def test_only_ascii_digits_are_an_expiry() -> None:
    gate = a_gate(FakeClock())
    expires = "٢٠٠٠٠٠٠٠٠٠"
    signature = hmac.new(SECRET.encode(), expires.encode(), hashlib.sha256).hexdigest()

    assert gate.valid(f"{expires}.{signature}") is False
