"""Suspicious link checks. Links are only parsed as text and never opened."""

import ipaddress
import re
from urllib.parse import urlsplit

from detector.domains import (
    impersonated_brand,
    official_domain_in_subdomain,
    registered_domain,
)
from detector.models import Finding, Link

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly",
    "rebrand.ly", "cutt.ly", "rb.gy", "shorturl.at", "tiny.cc",
}
UNCOMMON_TLDS = {
    "xyz", "top", "click", "zip", "mov", "tk", "ml", "ga", "cf", "gq", "icu",
    "cam", "rest", "quest", "country", "work", "link", "buzz", "monster",
}
# Link text such as "report.pdf" looks like a domain but is a file name
FILE_EXTENSIONS = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "jpg", "png"}

DOMAIN_TEXT = re.compile(r"^(?:https?://)?((?:[\w-]+\.)+[a-z]{2,})(?:[/:?#]\S*)?$", re.IGNORECASE)


def check_links(links: list[Link]) -> list[Finding]:
    return [finding for link in links for finding in _check_link(link)]


def _check_link(link: Link) -> list[Finding]:
    try:
        parts = urlsplit(link.url)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return [Finding("malformed_url", link.url)]

    if parts.scheme in ("javascript", "data"):
        return [Finding("script_link", link.url)]
    if parts.scheme not in ("http", "https") or not host:
        return []  # mailto:, tel:, page anchors

    findings = []
    if "@" in parts.netloc:
        findings.append(Finding("url_userinfo", f"{link.url} really opens {host}"))

    if _is_ip(host):
        findings.append(Finding("ip_url", link.url))
    else:
        findings += _check_domain(host, link.url)

    shown = DOMAIN_TEXT.match(link.text)
    if shown:
        shown_host = shown.group(1).lower()
        is_file_name = shown_host.rpartition(".")[2] in FILE_EXTENSIONS
        if not is_file_name and registered_domain(shown_host) != registered_domain(host):
            findings.append(Finding("text_target_mismatch", f"shows {shown_host}, opens {host}"))
    return findings


def _check_domain(host: str, url: str) -> list[Finding]:
    findings = []
    domain = registered_domain(host)
    if domain in SHORTENERS:
        findings.append(Finding("url_shortener", url))
    if host.rpartition(".")[2] in UNCOMMON_TLDS:
        findings.append(Finding("uncommon_tld", host))
    if any(label.startswith("xn--") for label in host.split(".")):
        findings.append(Finding("punycode_host", host))
    if brand := impersonated_brand(host):
        findings.append(Finding("lookalike_link", f"{host} imitates {brand}"))
    if official := official_domain_in_subdomain(host):
        findings.append(Finding("brand_in_subdomain", f"{host} is not {official}, it is {domain}"))
    return findings


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        # Browsers also accept an IP written as one number: http://3405803786
        return host.isdigit() or re.fullmatch(r"0x[0-9a-f]+", host) is not None
