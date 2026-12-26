"""Tests for the cached history. The last one needs a real cache (docker compose)."""

import os
import time
from datetime import datetime
from pathlib import Path

import pytest
import redis
from fastapi.testclient import TestClient

from app import cache, main
from app.main import create_app
from tests.test_web import FakeDatabase, upload

RAW = (Path(__file__).parent.parent / "samples" / "phishing_paypal.eml").read_bytes()


class FakeCache:
    def __init__(self):
        self.values = {}
        self.is_down = False
        self.calls = 0

    def _check(self):
        self.calls += 1
        if self.is_down:
            raise redis.ConnectionError("down")

    def get(self, key):
        self._check()
        return self.values.get(key)

    def ping(self):
        self._check()

    def set(self, key, value, ex):
        self._check()
        assert ex == cache.KEEP_SECONDS
        self.values[key] = value


@pytest.fixture
def database():
    return FakeDatabase()


@pytest.fixture
def store():
    return FakeCache()


@pytest.fixture
def client(database, store):
    with TestClient(create_app(database, "server-1", store)) as test_client:
        yield test_client


def expire(monkeypatch):
    monkeypatch.setattr(cache, "FRESH_SECONDS", 0)


def test_a_fresh_copy_is_used_without_the_database(client, database, caplog):
    upload(client, RAW)
    database.recent = lambda: pytest.fail("the database was asked")
    assert "service@paypa1.com" in client.get("/history").text


def test_a_new_scan_is_in_the_history_at_once(client):
    client.get("/history")
    upload(client, RAW)
    assert "service@paypa1.com" in client.get("/history").text


def test_an_old_copy_is_replaced(client, database, monkeypatch):
    upload(client, RAW)
    database.rows.clear()
    expire(monkeypatch)
    assert "Nothing here yet" in client.get("/history").text


def test_history_works_when_the_database_is_down(client, database, monkeypatch, caplog):
    upload(client, RAW)
    expire(monkeypatch)
    database.is_down = True
    page = client.get("/history")
    assert page.status_code == 200
    assert "service@paypa1.com" in page.text and "The database is unavailable" in page.text
    assert "database_unavailable" in caplog.messages  # the alarm counts this event


def test_only_one_request_waits_for_a_database_that_is_down(client, database, monkeypatch, caplog):
    upload(client, RAW)
    expire(monkeypatch)
    monkeypatch.setattr(cache, "PAUSE_SECONDS", 0.25)
    database.is_down = True
    for _ in range(3):
        assert "The database is unavailable" in client.get("/history").text
    assert caplog.messages.count("database_unavailable") == 1
    database.is_down = False
    time.sleep(0.3)
    assert "The database is unavailable" not in client.get("/history").text


def test_history_works_when_the_cache_is_down(client, store, caplog):
    store.is_down = True
    upload(client, RAW)
    calls = store.calls
    page = client.get("/history")
    assert page.status_code == 200
    assert "service@paypa1.com" in page.text and "unavailable" not in page.text
    assert caplog.messages.count("cache_unavailable") == 1
    assert store.calls == calls  # paused, so this request did not wait for the cache


def test_a_cache_failure_is_reported_without_any_request(database, store, caplog, monkeypatch):
    monkeypatch.setattr(main, "CHECK_SECONDS", 0.01)
    store.is_down = True
    with TestClient(create_app(database, "server-1", store)):
        time.sleep(0.2)
    assert "cache_unavailable" in caplog.messages


def test_both_down_is_an_error(client, database, store):
    database.is_down = store.is_down = True
    assert client.get("/history").status_code == 503


def test_a_scan_counts_as_saved_when_only_the_refresh_fails(client, database):
    def fail():
        database.is_down = True
        database.ping()

    database.recent = fail
    page = upload(client, RAW, follow_redirects=False)
    assert page.status_code == 303


@pytest.mark.skipif("RUN_DB_TESTS" not in os.environ, reason="needs a cache")
def test_round_trip_through_a_real_cache(database):
    client = cache.connect(os.environ["CACHE_URL"])
    client.delete(cache.KEY)
    row = {
        "id": 1, "sender": "a@example.com", "subject": "שלום", "score": 10,
        "verdict": "clean", "scanned_at": datetime.fromisoformat("2026-12-26T10:00:00+00:00"),
    }
    database.rows.append(row)
    history = cache.History(database, client)
    assert history.recent().source == "database"
    page = history.recent()
    assert (page.source, page.scans) == ("cache", [row])
    client.delete(cache.KEY)
