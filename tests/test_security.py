import pytest

from clinestra_platform.auth import APIKeyAuth, HASHED_FORMAT
from clinestra_platform.portal.sessions import returns_code_on_screen_allowed


def test_production_never_returns_otp(monkeypatch):
    monkeypatch.setenv("CLINESTRA_MODE", "production")
    assert returns_code_on_screen_allowed() is False


def test_production_needs_a_pepper(monkeypatch):
    monkeypatch.setenv("CLINESTRA_MODE", "production")
    monkeypatch.delenv("CLINESTRA_KEY_PEPPER", raising=False)
    with pytest.raises(RuntimeError, match="PEPPER"):
        APIKeyAuth({"format": HASHED_FORMAT, "keys": []})
