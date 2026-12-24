"""Tests for settings and the source of the database password."""

import json

import boto3
import pytest

from app.config import load_settings
from app.passwords import password_source


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    for name in ("DB_PASSWORD", "DB_SECRET_ARN", "DB_SSLMODE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("DB_HOST", "DB_NAME", "DB_USER"):
        monkeypatch.setenv(name, "value")


def test_password_from_the_environment(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "local-value")
    settings = load_settings()
    assert password_source(settings)() == "local-value"
    assert "local-value" not in repr(settings)


def test_password_is_read_from_secrets_manager_every_time(monkeypatch):
    values = iter(["first", "second"])

    class FakeClient:
        def get_secret_value(self, SecretId):
            assert SecretId == "arn:example"
            return {"SecretString": json.dumps({"username": "u", "password": next(values)})}

    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: FakeClient())
    monkeypatch.setenv("DB_SECRET_ARN", "arn:example")
    get_password = password_source(load_settings())
    assert [get_password(), get_password()] == ["first", "second"]


def test_missing_password_setting_stops_the_start():
    with pytest.raises(RuntimeError):
        load_settings()


def test_database_connection_is_verified_by_default(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "x")
    assert load_settings().db_sslmode == "verify-full"
