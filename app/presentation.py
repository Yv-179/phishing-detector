"""Texts and view data for the result page. The detection itself lives in detector/."""

from dataclasses import dataclass, field

from detector.models import Finding
from detector.scoring import CATEGORY_MAX, WEIGHTS, category_points

VERDICTS = {
    "phishing": {
        "title": "Likely phishing",
        "advice": "Do not open links or attachments, and do not reply. Report it to your security team.",
    },
    "suspicious": {
        "title": "Suspicious",
        "advice": "Check with the sender through another channel before you open anything.",
    },
    "clean": {
        "title": "No strong phishing signs",
        "advice": "This does not prove that the email is safe. Stay careful with unexpected requests.",
    },
}

CATEGORIES = {
    "sender": ("Sender", "Lookalike domains, a different reply address, failed SPF, DKIM or DMARC"),
    "links": ("Links", "IP addresses, uncommon endings, shorteners, text that hides the real target"),
    "attachments": ("Attachments", "Programs, double extensions, macros, files that hide their type"),
    "wording": ("Wording", "Urgency, threats and requests for passwords, in English and Hebrew"),
    "history": ("History", "The same sender was already flagged"),
}

LABELS = {
    "ip_url": "Link to an IP address",
    "url_userinfo": "Misleading name before the real address",
    "text_target_mismatch": "Link text hides the real target",
    "lookalike_link": "Lookalike domain in a link",
    "brand_in_subdomain": "Brand name used as a subdomain",
    "script_link": "Link that runs a script",
    "url_shortener": "Link shortener",
    "uncommon_tld": "Uncommon domain ending",
    "punycode_host": "Encoded international domain",
    "malformed_url": "Broken link",
    "lookalike_sender": "Lookalike sender domain",
    "dmarc_fail": "DMARC check failed",
    "display_name_brand": "Brand name on an unrelated address",
    "display_name_address": "Name shows a different address",
    "reply_to_mismatch": "Replies go to another domain",
    "spf_fail": "SPF check failed",
    "dkim_fail": "DKIM check failed",
    "spf_softfail": "SPF check failed softly",
    "attachment_executable": "Program attached",
    "attachment_double_extension": "Program that looks like a document",
    "attachment_disguised_program": "Program behind another file type",
    "attachment_rtl_override": "File name written backwards",
    "attachment_macro": "Document with macros",
    "attachment_html": "Web page attached",
    "attachment_archive": "Archive attached",
    "wording_credentials": "Asks for account details",
    "wording_urgency": "Urgent language",
    "wording_threat": "Threat or warning",
    "wording_money": "Money or prize",
    "wording_generic_greeting": "Impersonal greeting",
    "sender_flagged_before": "Sender flagged before",
}


@dataclass
class Indicator:
    label: str
    weight: int
    details: list[str] = field(default_factory=list)


@dataclass
class CategoryReport:
    key: str
    title: str
    points: int
    maximum: int
    start: int  # where its part of the score bar begins
    indicators: list[Indicator]


def build_report(findings: list[dict]) -> list[CategoryReport]:
    """Group stored findings by category, highest score first."""
    points = category_points([Finding(**finding) for finding in findings])
    report = []
    start = 0
    for category in sorted(points, key=points.get, reverse=True):
        if points[category] == 0:
            continue
        indicators: dict[str, Indicator] = {}
        for finding in findings:
            name = finding["indicator"]
            if WEIGHTS[name][0] == category:
                # The same indicator counts once, so its details are listed together
                entry = indicators.setdefault(name, Indicator(LABELS[name], WEIGHTS[name][1]))
                if finding["detail"] not in entry.details:
                    entry.details.append(finding["detail"])
        report.append(CategoryReport(
            key=category,
            title=CATEGORIES[category][0],
            points=points[category],
            maximum=CATEGORY_MAX[category],
            start=start,
            indicators=sorted(indicators.values(), key=lambda item: item.weight, reverse=True),
        ))
        start += points[category]
    return report
