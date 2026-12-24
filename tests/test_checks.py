"""Unit tests for each group of indicators."""

import pytest

from detector.attachments import check_attachments
from detector.domains import impersonated_brand, registered_domain
from detector.links import check_links
from detector.models import Attachment, Finding, Link, ParsedEmail
from detector.scoring import CATEGORY_MAX, PHISHING_THRESHOLD, WEIGHTS, score_findings, verdict_for
from detector.sender import check_sender
from detector.wording import check_wording


def indicators(findings):
    return {finding.indicator for finding in findings}


@pytest.mark.parametrize("url, expected", [
    ("http://203.0.113.10/login", "ip_url"),
    ("http://[2001:db8::1]/login", "ip_url"),
    ("http://3405803786/login", "ip_url"),
    ("https://bit.ly/abc", "url_shortener"),
    ("https://login.example.xyz", "uncommon_tld"),
    ("https://paypal.com@example.net/", "url_userinfo"),
    ("https://xn--pypal-4ve.com", "punycode_host"),
    ("https://paypal-login.com", "lookalike_link"),
    ("https://paypal.com.example.net/login", "brand_in_subdomain"),
    ("javascript:alert(1)", "script_link"),
    ("http://[broken/", "malformed_url"),
])
def test_suspicious_link(url, expected):
    assert expected in indicators(check_links([Link(url)]))


@pytest.mark.parametrize("url, text", [
    ("https://www.paypal.com/signin", "paypal.com"),
    ("https://docs.example.co.il/a", "www.example.co.il"),
    ("https://example.org/report", "report.pdf"),
    ("https://example.org/", "Click here"),
    ("mailto:someone@example.org", "someone@example.org"),
    ("#top", "Back to top"),
])
def test_normal_link_is_not_flagged(url, text):
    assert check_links([Link(url, text)]) == []


def test_link_text_that_hides_the_real_target():
    findings = check_links([Link("https://example.net/login", "https://www.paypal.com")])
    assert indicators(findings) == {"text_target_mismatch"}


@pytest.mark.parametrize("host, brand", [
    ("paypa1.com", "paypal"),
    ("paypall.com", "paypal"),
    ("rnicrosoft.com", "microsoft"),
    ("secure-paypal.com", "paypal"),
    ("app1e.com", "apple"),
    ("paypal.com", None),
    ("mail.google.com", None),
    ("amazon.fr", None),
    ("apply.com", None),
    ("example.com", None),
])
def test_impersonated_brand(host, brand):
    assert impersonated_brand(host) == brand


def test_registered_domain():
    assert registered_domain("a.b.example.com") == "example.com"
    assert registered_domain("mail.example.co.il") == "example.co.il"


@pytest.mark.parametrize("email, expected", [
    (ParsedEmail(sender_address="a@paypa1.com"), "lookalike_sender"),
    (ParsedEmail(sender_name="PayPal", sender_address="a@example.com"), "display_name_brand"),
    (ParsedEmail(sender_name="ceo@example.com", sender_address="a@example.net"), "display_name_address"),
    (ParsedEmail(sender_address="a@example.com", reply_to="b@example.net"), "reply_to_mismatch"),
    (ParsedEmail(auth_results={"spf": "fail"}), "spf_fail"),
    (ParsedEmail(auth_results={"spf": "softfail"}), "spf_softfail"),
    (ParsedEmail(auth_results={"dkim": "fail"}), "dkim_fail"),
    (ParsedEmail(auth_results={"dmarc": "fail"}), "dmarc_fail"),
])
def test_suspicious_sender(email, expected):
    assert indicators(check_sender(email)) == {expected}


def test_normal_sender_is_not_flagged():
    email = ParsedEmail(
        sender_name="PayPal",
        sender_address="service@mail.paypal.com",
        reply_to="help@paypal.com",
        auth_results={"spf": "pass", "dkim": "pass", "dmarc": "pass"},
    )
    assert check_sender(email) == []


@pytest.mark.parametrize("text, expected", [
    ("Act now", "wording_urgency"),
    ("Please verify your account", "wording_credentials"),
    ("Please ver\u200bify your account", "wording_credentials"),
    ("Your account has been suspended", "wording_threat"),
    ("Buy gift cards", "wording_money"),
    ("Dear customer", "wording_generic_greeting"),
    ("החשבון שלך נחסם", "wording_threat"),
])
def test_suspicious_wording(text, expected):
    assert indicators(check_wording("", text)) == {expected}


def test_normal_wording_is_not_flagged():
    assert check_wording("Lunch tomorrow?", "Hi Dana, see you at 12. I sent the account report.") == []


@pytest.mark.parametrize("name, content, expected", [
    ("setup.exe", b"", {"attachment_executable"}),
    ("setup.exe. ", b"", {"attachment_executable"}),
    ("invoice.pdf.exe", b"", {"attachment_executable", "attachment_double_extension"}),
    ("invoice.pdf", b"MZ\x90\x00", {"attachment_disguised_program"}),
    ("report.docm", b"", {"attachment_macro"}),
    ("login.html", b"", {"attachment_html"}),
    ("files.zip", b"", {"attachment_archive"}),
    ("invoice\u202efdp.exe", b"", {"attachment_executable", "attachment_rtl_override"}),
    ("report.final.pdf", b"%PDF", set()),
    ("README", b"", set()),
])
def test_attachments(name, content, expected):
    assert indicators(check_attachments([Attachment(name, content)])) == expected


def test_repeated_indicator_counts_once():
    one = [Finding("url_shortener", "a")]
    assert score_findings(one * 10) == score_findings(one) == 15


def test_one_category_alone_never_reaches_phishing():
    for category, maximum in CATEGORY_MAX.items():
        findings = [Finding(name, "") for name, (cat, _) in WEIGHTS.items() if cat == category]
        assert score_findings(findings) <= maximum < PHISHING_THRESHOLD


@pytest.mark.parametrize("score, verdict", [
    (0, "clean"), (29, "clean"), (30, "suspicious"), (59, "suspicious"), (60, "phishing"), (100, "phishing"),
])
def test_verdict_thresholds(score, verdict):
    assert verdict_for(score) == verdict


def test_finding_detail_drops_control_characters():
    assert Finding("ip_url", "a\x1b[31mb\nc").detail == "a [31mb c"
