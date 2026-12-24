"""Run every check on one email and build the result."""

import hashlib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Protocol

from detector.attachments import check_attachments
from detector.links import check_links
from detector.models import Finding, clean
from detector.parser import parse_email
from detector.scoring import score_findings, verdict_for
from detector.sender import check_sender
from detector.wording import check_wording


class History(Protocol):
    def was_flagged_before(self, sender: str, sha256: str) -> bool: ...


@dataclass(frozen=True)
class ScanResult:
    """What we keep about a scan. The email body itself is never stored."""

    scanned_at: str
    sha256: str
    sender: str
    subject: str
    score: int
    verdict: str
    findings: list[Finding]

    def to_dict(self) -> dict:
        return asdict(self)


def analyze(raw: bytes, history: History | None = None) -> ScanResult:
    email = parse_email(raw)
    sha256 = hashlib.sha256(raw).hexdigest()
    sender = clean(email.sender_address)

    findings = [
        *check_sender(email),
        *check_links(email.links),
        *check_wording(email.subject, email.body),
        *check_attachments(email.attachments),
    ]
    if history and sender and history.was_flagged_before(sender, sha256):
        findings.append(Finding("sender_flagged_before", sender))

    score = score_findings(findings)
    return ScanResult(
        scanned_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        sha256=sha256,
        sender=sender,
        subject=clean(email.subject),
        score=score,
        verdict=verdict_for(score),
        findings=findings,
    )
