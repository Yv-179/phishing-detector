"""Tests against a real PostgreSQL. Run with: docker compose run --rm tests"""

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import psycopg
import pytest

from app.config import load_settings
from app.db import Database, DatabaseUnavailable
from detector.analyzer import analyze

pytestmark = pytest.mark.skipif("RUN_DB_TESTS" not in os.environ, reason="needs PostgreSQL")

TEST_DB = "phishing_test"
RAW = (Path(__file__).parent.parent / "samples" / "phishing_paypal.eml").read_bytes()


@pytest.fixture
def settings():
    """A new empty database for each test, separate from the development data."""
    main = load_settings()
    with psycopg.connect(
        host=main.db_host, dbname=main.db_name, user=main.db_user,
        password=main.db_password, sslmode=main.db_sslmode, autocommit=True,
    ) as connection:
        connection.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        connection.execute(f"CREATE DATABASE {TEST_DB}")
        yield replace(main, db_name=TEST_DB)
        connection.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture
def database(settings):
    db = Database(settings, lambda: settings.db_password)
    db.open()
    yield db
    db.close()


def test_scan_survives_a_round_trip(database):
    result = analyze(RAW, database)
    scan_id = database.save(result)
    record = database.get(scan_id)
    assert (record["verdict"], record["score"]) == ("phishing", result.score)
    assert record["findings"] == result.to_dict()["findings"]
    assert [row["id"] for row in database.recent()] == [scan_id]
    assert database.get(scan_id + 1) is None


def test_known_bad_sender_is_flagged_but_not_the_same_email(database):
    first = analyze(RAW, database)
    database.save(first)
    assert not database.was_flagged_before(first.sender, first.sha256)
    assert database.was_flagged_before(first.sender, "0" * 64)
    assert not database.was_flagged_before("other@example.com", "0" * 64)


def test_unusual_characters_can_be_saved(database):
    raw = b"From: a@example.com\r\nSubject: nul \x00 bad \xff\xfe\r\n\r\nhttp://203.0.113.10/\x00\xff"
    assert database.get(database.save(analyze(raw, database)))


def test_two_servers_can_start_together(settings):
    servers = [Database(settings, lambda: settings.db_password) for _ in range(4)]
    for server in servers:
        server.open()
    with ThreadPoolExecutor() as executor:
        list(executor.map(lambda server: server.ping(), servers))
    for server in servers:
        server.close()


def test_unreachable_database_fails_fast(settings):
    database = Database(replace(settings, db_port=1), lambda: "")
    database.open()
    with pytest.raises(DatabaseUnavailable):
        database.ping()
    database.close()


def test_rotated_password_is_picked_up(settings):
    """RDS changes the password while the app runs. New connections must use the new one."""
    secret = {"password": "old-value"}
    with psycopg.connect(
        host=settings.db_host, dbname=settings.db_name, user=settings.db_user,
        password=settings.db_password, sslmode=settings.db_sslmode, autocommit=True,
    ) as admin:
        admin.execute("DROP ROLE IF EXISTS rotation_test")
        admin.execute("CREATE ROLE rotation_test LOGIN SUPERUSER PASSWORD 'old-value'")
        database = Database(replace(settings, db_user="rotation_test"), lambda: secret["password"])
        try:
            database.open()
            database.ping()

            admin.execute("ALTER ROLE rotation_test PASSWORD 'new-value'")
            secret["password"] = "new-value"
            admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE usename = 'rotation_test'"
            )
            database.ping()
        finally:
            database.close()
            admin.execute("DROP OWNED BY rotation_test")
            admin.execute("DROP ROLE rotation_test")


def test_secrets_manager_outage_is_temporary(settings):
    answers = iter([RuntimeError("Secrets Manager is down")])

    def get_password():
        for error in answers:
            raise error
        return settings.db_password

    database = Database(settings, get_password)
    database.open()
    database.ping()
    database.close()
