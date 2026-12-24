"""Suspicious wording checks, in English and Hebrew."""

import re
import unicodedata

from detector.models import Finding

PATTERNS: dict[str, tuple[str, ...]] = {
    "wording_urgency": (
        r"\burgent(?:ly)?\b",
        r"\bimmediate(?:ly)? (?:action|attention)\b|\bact now\b",
        r"\bwithin \d+ hours?\b",
        r"\bfinal (?:notice|warning)\b",
        r"דחוף|באופן מיידי|תוך \d+ שעות",
    ),
    "wording_credentials": (
        r"\b(?:verify|confirm|validate|update) your (?:\w+ )?(?:account|identity|password|information|details)\b",
        r"\b(?:enter|provide|send) your (?:\w+ )?(?:password|pin|credentials|card)\b",
        r"(?:אמת|אמתו|לאמת|עדכן|עדכנו|לעדכן) את (?:ה)?(?:חשבון|סיסמה|סיסמתך|פרטי)",
    ),
    "wording_threat": (
        r"\baccount (?:has been|will be|was|is) (?:\w+ )?(?:suspended|locked|closed|limited|disabled|terminated)\b",
        r"\bunusual (?:activity|sign-?in)\b|\bunauthori[sz]ed (?:access|login|transaction)\b",
        r"\blegal action\b",
        r"חשבונך (?:נחסם|ייחסם|הושעה|יושעה)|החשבון שלך (?:נחסם|ייחסם)",
    ),
    "wording_money": (
        r"\bgift cards?\b",
        r"\bwire transfer\b",
        r"\byou(?:'ve| have) won\b|\bclaim your (?:prize|reward|refund)\b",
        r"זכית ב|החזר כספי",
    ),
    "wording_generic_greeting": (
        r"\bdear (?:customer|user|client|sir|madam|account holder|valued customer)\b",
        r"לקוח(?:/ה)? יקר(?:/ה)?",
    ),
}

_COMPILED = {
    indicator: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
    for indicator, patterns in PATTERNS.items()
}


def check_wording(subject: str, body: str) -> list[Finding]:
    """Report each group once, with the phrases that matched."""
    text = _normalize(f"{subject}\n{body}")
    findings = []
    for indicator, patterns in _COMPILED.items():
        phrases = [match.group() for pattern in patterns if (match := pattern.search(text))]
        if phrases:
            findings.append(Finding(indicator, ", ".join(f'"{phrase}"' for phrase in phrases)))
    return findings


def _normalize(text: str) -> str:
    """Undo tricks that hide words from filters: odd Unicode forms and invisible characters."""
    text = unicodedata.normalize("NFKC", text).replace("\u2019", "'")
    visible = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(visible.split())
