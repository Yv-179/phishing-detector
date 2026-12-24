"""Web tests with a fake database, so they run without PostgreSQL."""

import json
import logging
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DatabaseUnavailable
from app.logs import JsonFormatter
from app.main import MAX_EMAIL_BYTES, create_app

SAMPLES = Path(__file__).parent.parent / "samples"


class FakeDatabase:
    def __init__(self):
        self.rows = []
        self.is_down = False

    def open(self): ...

    def close(self): ...

    def ping(self):
        if self.is_down:
            raise DatabaseUnavailable("down")

    def was_flagged_before(self, sender, sha256):
        self.ping()
        return False

    def save(self, result):
        self.ping()
        row = result.to_dict() | {
            "id": len(self.rows) + 1,
            "scanned_at": datetime.fromisoformat(result.scanned_at),
        }
        self.rows.append(row)
        return row["id"]

    def get(self, scan_id):
        self.ping()
        return next((row for row in self.rows if row["id"] == scan_id), None)

    def recent(self, limit=50):
        self.ping()
        return self.rows[::-1][:limit]


@pytest.fixture
def database():
    return FakeDatabase()


@pytest.fixture
def client(database):
    with TestClient(create_app(database, "server-1")) as test_client:
        yield test_client


def upload(client, content, **options):
    return client.post("/scan", files={"file": ("email.eml", content)}, **options)


def test_home_page_shows_the_form_and_the_server(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "Scan an email" in page.text and "server-1" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]


def test_scan_is_saved_and_shown(client, database):
    raw = (SAMPLES / "phishing_paypal.eml").read_bytes()
    assert upload(client, raw, follow_redirects=False).headers["location"] == "/scans/1"
    page = client.get("/scans/1")
    assert "Likely phishing" in page.text and "Lookalike sender domain" in page.text
    assert "service@paypa1.com" in client.get("/history").text
    assert "body" not in database.rows[0]


def test_email_content_is_escaped(client):
    page = upload(client, b"From: a@example.com\r\nSubject: <script>alert(1)</script>\r\n\r\nHi")
    assert "<script>" not in page.text
    assert "&lt;script&gt;" in page.text


def test_scanning_works_when_the_database_is_down(client, database, caplog):
    database.is_down = True
    with caplog.at_level(logging.ERROR, logger="phishing"):
        page = upload(client, (SAMPLES / "phishing_paypal.eml").read_bytes())
    assert page.status_code == 200
    assert "Likely phishing" in page.text and "was not saved" in page.text
    assert "scan_not_saved" in caplog.messages


def test_health_ignores_the_database_and_ready_checks_it(client, database):
    assert client.get("/ready").status_code == 200
    database.is_down = True
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503
    assert client.get("/history").status_code == 503


@pytest.mark.parametrize("content", [b"", b"  \n"])
def test_empty_file_is_rejected(client, content):
    assert upload(client, content).status_code == 400


def test_missing_file_is_rejected(client):
    assert client.post("/scan").status_code == 400
    assert client.post("/scan", files={"file": ("", b"")}).status_code == 400


def test_large_file_is_rejected(client):
    assert upload(client, b"a" * MAX_EMAIL_BYTES).status_code == 200
    assert upload(client, b"a" * (MAX_EMAIL_BYTES + 20_000)).status_code == 413


def test_upload_without_a_declared_size_is_rejected(client):
    assert client.post("/scan", content=iter([b"chunk"])).status_code == 411


def test_unknown_scan_returns_404(client):
    assert client.get("/scans/99").status_code == 404


def test_unexpected_error_returns_500_and_is_logged(client, database, caplog):
    database.recent = lambda: 1 / 0
    assert client.get("/history").status_code == 500
    assert "unhandled_error" in caplog.messages


def test_health_checks_do_not_fill_the_log(client, caplog):
    with caplog.at_level(logging.INFO, logger="phishing"):
        client.get("/health")
        assert caplog.messages == []
        client.get("/")
    assert caplog.messages == ["request"]


def test_log_line_is_json():
    record = logging.LogRecord("phishing", logging.INFO, "", 0, "scan", None, None)
    record.fields = {"score": 40}
    entry = json.loads(JsonFormatter("server-1").format(record))
    assert (entry["event"], entry["score"], entry["server"]) == ("scan", 40, "server-1")


def test_api_returns_the_report_and_saves_nothing(client, database):
    raw = (SAMPLES / "phishing_paypal.eml").read_bytes()
    report = client.post("/api/scan", content=raw).json()
    assert (report["verdict"], report["score"], report["title"]) == ("phishing", 100, "Likely phishing")
    assert report["categories"][0]["points"] == 45
    assert report["categories"][0]["indicators"][0]["label"]
    assert database.rows == []


def test_api_works_without_the_database(client, database):
    database.is_down = True
    raw = (SAMPLES / "phishing_paypal.eml").read_bytes()
    assert client.post("/api/scan", content=raw).json()["score"] == 100


def test_api_errors_are_json(client):
    empty = client.post("/api/scan", content=b"")
    assert (empty.status_code, "error" in empty.json()) == (400, True)
    assert client.post("/api/scan", content=b"a" * (MAX_EMAIL_BYTES + 20_000)).status_code == 413
