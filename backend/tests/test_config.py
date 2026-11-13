"""Settings: required values are enforced and the password never leaks."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

SECRET = "x" * 40


def test_password_is_required(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    with pytest.raises(ValidationError, match="db_password"):
        Settings(_env_file=None, jwt_secret_key=SECRET)  # ignore backend/.env for this test


def test_password_is_masked_when_printed():
    settings = Settings(_env_file=None, jwt_secret_key=SECRET, db_password="s3cret-value")
    assert "s3cret-value" not in repr(settings)
    assert "s3cret-value" not in settings.database_url().render_as_string(hide_password=True)


def test_special_characters_in_the_password_are_escaped():
    """URL.create() escapes '@', '/' and ':' — string formatting would produce a broken URL."""
    url = Settings(_env_file=None, jwt_secret_key=SECRET, db_password="p@ss/w:rd").database_url()
    assert url.password == "p@ss/w:rd"
    assert url.host == "localhost" and url.database == "clausewise"


def test_test_flag_switches_database():
    settings = Settings(_env_file=None, jwt_secret_key=SECRET, db_password="x")
    assert settings.database_url(test=True).database == "clausewise_test"


def test_jwt_secret_is_required_and_long(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError, match="jwt_secret_key"):
        Settings(_env_file=None, db_password="x")
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(_env_file=None, db_password="x", jwt_secret_key="too-short")
