"""Turn raw email bytes (.eml or plain text) into a ParsedEmail."""

import re
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr
from html.parser import HTMLParser

from detector.models import Attachment, Link, ParsedEmail

URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
AUTH_PATTERN = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*([a-z]+)", re.IGNORECASE)
# Header parsing gets very slow on huge values, which could be used to block the server
MAX_HEADER_LENGTH = 4000
EMAIL_HEADERS = ("From", "To", "Subject", "Received", "Reply-To", "MIME-Version")


class _HtmlExtractor(HTMLParser):
    """Collect the visible text and the links of an HTML body."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[Link] = []
        self._href: str | None = None
        self._anchor_text: list[str] = []
        self._hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._hidden_depth += 1
        elif tag == "a":
            self._close_link()
            self._href = (dict(attrs).get("href") or "").strip()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._hidden_depth = max(0, self._hidden_depth - 1)
        elif tag == "a":
            self._close_link()

    def handle_data(self, data):
        if self._hidden_depth:
            return
        self.text.append(data)
        if self._href is not None:
            self._anchor_text.append(data)

    def close(self):
        super().close()
        self._close_link()

    def _close_link(self):
        if self._href:
            self.links.append(Link(self._href, " ".join("".join(self._anchor_text).split())))
        self._href = None
        self._anchor_text = []


def parse_email(raw: bytes) -> ParsedEmail:
    message = message_from_bytes(raw, policy=policy.default)
    if not any(name in message for name in EMAIL_HEADERS):
        # A plain text file with only the email body
        text = raw.decode("utf-8", errors="replace")
        return ParsedEmail(body=text, links=_links_in_text(text))

    name, address = parseaddr(_header(message, "From"))
    _, reply_to = parseaddr(_header(message, "Reply-To"))
    parsed = ParsedEmail(
        sender_name=name,
        sender_address=address.lower(),
        reply_to=reply_to.lower(),
        subject=_header(message, "Subject"),
        auth_results=_auth_results(message),
    )

    bodies: list[str] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        content = part.get_payload(decode=True) or b""
        if filename or part.get_content_disposition() == "attachment":
            parsed.attachments.append(Attachment(filename or "(no name)", content))
        elif part.get_content_type() == "text/html":
            extractor = _HtmlExtractor()
            extractor.feed(_decode(part, content))
            extractor.close()
            html_text = " ".join(extractor.text)
            bodies.append(html_text)
            parsed.links += extractor.links + _links_in_text(html_text)
        elif part.get_content_type() == "text/plain":
            text = _decode(part, content)
            bodies.append(text)
            parsed.links += _links_in_text(text)

    parsed.body = "\n".join(bodies)
    parsed.links = list(dict.fromkeys(parsed.links))  # remove duplicates, keep order
    return parsed


def _header(message: EmailMessage, name: str) -> str:
    raw = next((str(v) for key, v in message.raw_items() if key.lower() == name.lower()), "")
    if len(raw) > MAX_HEADER_LENGTH:
        half = MAX_HEADER_LENGTH // 2
        return f"{raw[:half]} {raw[-half:]}"  # keep the end: the sender address is there
    try:
        return str(message.get(name, ""))
    except Exception:  # the stdlib parser can raise many error types on malformed headers
        return raw


def _auth_results(message: EmailMessage) -> dict[str, str]:
    """Read SPF, DKIM and DMARC results from the topmost Authentication-Results header.

    Each mail server adds its headers on top, so the first one comes from the server
    closest to the recipient. Lower ones could have been written by the attacker.
    """
    header = _header(message, "Authentication-Results")
    header = re.sub(r"\([^()]*\)", " ", header)  # drop comments such as (p=REJECT)
    results: dict[str, str] = {}
    for mechanism, result in AUTH_PATTERN.findall(header):
        mechanism, result = mechanism.lower(), result.lower()
        # An email can carry several DKIM signatures: one valid signature is enough
        if results.get(mechanism) != "pass":
            results[mechanism] = result
    return results


def _decode(part: EmailMessage, content: bytes) -> str:
    try:
        return content.decode(part.get_content_charset() or "utf-8", errors="replace")
    except LookupError:  # unknown charset name
        return content.decode("utf-8", errors="replace")


def _links_in_text(text: str) -> list[Link]:
    return [Link(url.rstrip(".,;:!?)]}")) for url in URL_PATTERN.findall(text)]
