"""Tests of the password policy."""

import pytest

from app.dependencies import password_meets_policy


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("Correct-Horse9", True),
        ("Short-Pass9", False),  # 11 characters
        ("correct-horse9", False),  # no uppercase letter
        ("CORRECT-HORSE9", False),  # no lowercase letter
        ("Correct-Horse", False),  # no digit
        ("CorrectHorse99", False),  # no symbol
    ],
)
def test_password_policy(password: str, expected: bool) -> None:
    """Each rule of the policy is enforced."""
    assert password_meets_policy(password) is expected


def test_password_policy_rejects_more_than_72_bytes() -> None:
    """bcrypt hashes at most 72 bytes: a longer password cannot be stored."""
    assert password_meets_policy("Aa1-" + "x" * 68) is True  # 72 bytes
    assert password_meets_policy("Aa1-" + "x" * 69) is False  # 73 bytes
    assert password_meets_policy("Aa1-" + "é" * 35) is False  # 74 bytes, 39 characters
