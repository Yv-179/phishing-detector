"""End-to-end tests: raw email bytes in, verdict and history out."""

import time
from email.message import EmailMessage
from pathlib import Path

import pytest

from detector.analyzer import analyze
from detector.history import FileHistory
from detector.parser import parse_email

SAMPLES = Path(__file__).parent.parent / "samples"


@pytest.mark.parametrize("filename, verdict", [
    ("phishing_paypal.eml", "phishing"),
    ("phishing_invoice_attachment.eml", "suspicious"),  # the sample has no attachment part
    ("suspicious_short_link.txt", "suspicious"),
    ("clean_newsletter.eml", "clean"),
])
def test_sample_verdict(filename, verdict):
    assert analyze((SAMPLES / filename).read_bytes()).verdict == verdict


def test_clean_sample_has_no_findings():
    assert analyze((SAMPLES / "clean_newsletter.eml").read_bytes()).findings == []


def test_dangerous_attachment_raises_the_verdict_to_phishing():
    # Built in code, so no file with a dangerous name has to exist on disk
    message = EmailMessage()
    message["Authentication-Results"] = "mx.example.com; spf=softfail; dmarc=fail"
    message["From"] = "Accounting <billing@example.org>"
    message["Subject"] = "Final notice: unpaid invoice"
    message.set_content("The invoice is attached.")
    message.add_attachment(
        b"harmless", maintype="application", subtype="octet-stream", filename="invoice.pdf.exe"
    )
    result = analyze(message.as_bytes())
    assert result.verdict == "phishing"
    assert "attachment_double_extension" in {finding.indicator for finding in result.findings}


def test_only_the_top_authentication_header_is_trusted():
    raw = (
        b"Authentication-Results: mx.example.com; spf=fail; dmarc=fail\r\n"
        b"Authentication-Results: attacker.example; spf=pass; dmarc=pass\r\n"
        b"From: a@example.com\r\n\r\nHello"
    )
    assert parse_email(raw).auth_results == {"spf": "fail", "dmarc": "fail"}


def test_one_valid_dkim_signature_is_enough():
    raw = b"Authentication-Results: mx; dkim=pass; dkim=fail\r\nFrom: a@example.com\r\n\r\nHi"
    assert parse_email(raw).auth_results == {"dkim": "pass"}


def test_base64_html_body_is_decoded():
    raw = (
        b"From: a@example.com\r\nContent-Type: text/html; charset=utf-8\r\n"
        b"Content-Transfer-Encoding: base64\r\n\r\n"
        b"PGEgaHJlZj0iaHR0cDovLzIwMy4wLjExMy4xMC8iPkhpPC9hPg==\r\n"
    )
    assert [link.url for link in parse_email(raw).links] == ["http://203.0.113.10/"]


@pytest.mark.parametrize("raw", [
    b"",
    b"\x00\xff\xfe\x80",
    b"From: \r\nSubject: =?bad?q?x?=\r\n\r\n",
    b"From: <<<@@>>\r\n\r\nHello",
    b"From: a@example.com\r\nContent-Type: text/plain; charset=not-a-charset\r\n\r\nHello",
    b"From: a@example.com\r\nContent-Type: multipart/mixed; boundary=x\r\n\r\nno parts",
])
def test_broken_input_does_not_crash(raw):
    assert analyze(raw).verdict == "clean"


def test_huge_sender_name_is_fast_and_keeps_the_address():
    raw = b"From: " + b"a" * 200_000 + b" <service@paypa1.com>\r\n\r\nHello"
    started = time.perf_counter()
    result = analyze(raw)
    assert time.perf_counter() - started < 2
    assert result.sender == "service@paypa1.com"


def test_history_flags_a_new_email_from_a_known_bad_sender(tmp_path):
    history = FileHistory(tmp_path / "history.jsonl")
    raw = (SAMPLES / "phishing_paypal.eml").read_bytes()
    first = analyze(raw, history)
    history.add(first.to_dict())

    assert analyze(raw, history).findings == first.findings  # the same email scores the same
    follow_up = analyze(b"From: service@paypa1.com\r\nSubject: Hi\r\n\r\nHello", history)
    assert "sender_flagged_before" in {finding.indicator for finding in follow_up.findings}
    assert analyze(b"From: b@example.com\r\n\r\nHello", history).findings == []


def test_history_returns_newest_first(tmp_path):
    history = FileHistory(tmp_path / "history.jsonl")
    assert history.recent() == []
    for number in range(3):
        history.add({"id": number})
    assert [record["id"] for record in history.recent(2)] == [2, 1]
