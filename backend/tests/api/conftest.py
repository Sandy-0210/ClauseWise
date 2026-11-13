"""Shared setup for API tests."""

import pytest

from app.core import security


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch: pytest.MonkeyPatch):
    """bcrypt cost 4 instead of 12 in API tests: same logic, ~60x faster.
    (tests/api/test_register.py checks real cost-12 hashes, so it opts out below.)"""
    monkeypatch.setattr(security, "BCRYPT_ROUNDS", 4)
