"""Data classes shared by all detector modules."""

from dataclasses import dataclass, field

MAX_DETAIL_LENGTH = 200


def clean(text: str) -> str:
    """Drop control characters: email content is untrusted and gets printed and logged."""
    printable = "".join(ch if ch.isprintable() else " " for ch in text)
    return " ".join(printable.split())[:MAX_DETAIL_LENGTH]


@dataclass(frozen=True)
class Link:
    url: str
    text: str = ""  # visible text, only known for HTML links


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes = b""


@dataclass
class ParsedEmail:
    sender_name: str = ""
    sender_address: str = ""
    reply_to: str = ""
    subject: str = ""
    body: str = ""
    # Mechanism -> result, for example {"spf": "fail"}
    auth_results: dict[str, str] = field(default_factory=dict)
    links: list[Link] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)


@dataclass(frozen=True)
class Finding:
    """One detected indicator. Its weight lives in scoring.WEIGHTS."""

    indicator: str
    detail: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "detail", clean(self.detail))
