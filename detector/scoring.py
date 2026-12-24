"""Weighted risk score. This file is the single place to tune the detector.

Rules:
1. Each indicator counts once, however many times it appears.
2. Each category has a maximum, so one category alone can reach "suspicious" but
   never "phishing". A phishing verdict needs evidence from two categories.
"""

from detector.models import Finding

SUSPICIOUS_THRESHOLD = 30
PHISHING_THRESHOLD = 60

CATEGORY_MAX = {
    "links": 45,
    "sender": 45,
    "attachments": 45,
    "wording": 25,
    "history": 15,
}

# indicator -> (category, weight)
WEIGHTS: dict[str, tuple[str, int]] = {
    "ip_url": ("links", 25),
    "url_userinfo": ("links", 25),
    "text_target_mismatch": ("links", 25),
    "lookalike_link": ("links", 25),
    "brand_in_subdomain": ("links", 25),
    "script_link": ("links", 25),
    "url_shortener": ("links", 15),
    "uncommon_tld": ("links", 15),
    "punycode_host": ("links", 15),
    "malformed_url": ("links", 10),
    "lookalike_sender": ("sender", 30),
    "dmarc_fail": ("sender", 25),
    "display_name_brand": ("sender", 20),
    "display_name_address": ("sender", 20),
    "reply_to_mismatch": ("sender", 15),
    "spf_fail": ("sender", 15),
    "dkim_fail": ("sender", 10),
    "spf_softfail": ("sender", 5),
    "attachment_executable": ("attachments", 35),
    "attachment_double_extension": ("attachments", 35),
    "attachment_disguised_program": ("attachments", 35),
    "attachment_rtl_override": ("attachments", 30),
    "attachment_macro": ("attachments", 20),
    "attachment_html": ("attachments", 20),
    "attachment_archive": ("attachments", 10),
    "wording_credentials": ("wording", 15),
    "wording_urgency": ("wording", 10),
    "wording_threat": ("wording", 10),
    "wording_money": ("wording", 10),
    "wording_generic_greeting": ("wording", 5),
    "sender_flagged_before": ("history", 15),
}


def category_points(findings: list[Finding]) -> dict[str, int]:
    """Return the points of each category, after applying its maximum."""
    totals = dict.fromkeys(CATEGORY_MAX, 0)
    for indicator in {finding.indicator for finding in findings}:
        category, weight = WEIGHTS[indicator]
        totals[category] += weight
    return {category: min(total, CATEGORY_MAX[category]) for category, total in totals.items()}


def score_findings(findings: list[Finding]) -> int:
    """Return a risk score from 0 to 100."""
    return min(100, sum(category_points(findings).values()))


def verdict_for(score: int) -> str:
    if score >= PHISHING_THRESHOLD:
        return "phishing"
    if score >= SUSPICIOUS_THRESHOLD:
        return "suspicious"
    return "clean"
