"""Spoofed sender checks."""

import re

from detector.domains import BRANDS, domain_of, impersonated_brand, registered_domain
from detector.models import Finding, ParsedEmail

ADDRESS_PATTERN = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

AUTH_FAILURES = {
    ("spf", "fail"): "spf_fail",
    ("spf", "softfail"): "spf_softfail",
    ("dkim", "fail"): "dkim_fail",
    ("dmarc", "fail"): "dmarc_fail",
}


def check_sender(email: ParsedEmail) -> list[Finding]:
    findings = []
    domain = domain_of(email.sender_address)

    if domain:
        if brand := impersonated_brand(domain):
            findings.append(Finding("lookalike_sender", f"{domain} imitates {brand}"))
        findings += _check_display_name(email.sender_name, email.sender_address, domain)

        reply_domain = domain_of(email.reply_to)
        if reply_domain and registered_domain(reply_domain) != registered_domain(domain):
            findings.append(
                Finding("reply_to_mismatch", f"From {domain}, replies go to {reply_domain}")
            )

    # A "pass" never lowers the score: attackers can pass SPF and DKIM on their own domain
    for mechanism, result in email.auth_results.items():
        if indicator := AUTH_FAILURES.get((mechanism, result)):
            findings.append(Finding(indicator, f"{mechanism.upper()} result: {result}"))
    return findings


def _check_display_name(name: str, address: str, domain: str) -> list[Finding]:
    findings = []
    shown = ADDRESS_PATTERN.search(name)
    if shown and shown.group().lower() != address:
        findings.append(
            Finding("display_name_address", f"name shows {shown.group()}, real sender is {address}")
        )

    words = set(re.findall(r"[a-z]+", name.lower()))
    for brand, official_domains in BRANDS.items():
        label = registered_domain(domain).split(".")[0]
        is_official = registered_domain(domain) in official_domains or label == brand
        if brand in words and not is_official:
            findings.append(Finding("display_name_brand", f'"{name}" sent from {domain}'))
            break
    return findings
