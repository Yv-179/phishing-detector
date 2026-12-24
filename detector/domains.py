"""Domain helpers: registered domain and brand lookalike detection."""

# Brand label -> official domains. Extend this list to protect more brands.
BRANDS: dict[str, set[str]] = {
    "paypal": {"paypal.com"},
    "microsoft": {"microsoft.com", "microsoftonline.com", "office.com"},
    "google": {"google.com", "gmail.com"},
    "amazon": {"amazon.com", "amazon.co.uk", "amazon.de", "amazonaws.com"},
    "apple": {"apple.com", "icloud.com"},
    "netflix": {"netflix.com"},
    "facebook": {"facebook.com", "facebookmail.com"},
    "linkedin": {"linkedin.com"},
    "leumi": {"leumi.co.il", "bankleumi.co.il"},
    "poalim": {"bankhapoalim.co.il", "poalim.co.il"},
    "isracard": {"isracard.co.il"},
}
OFFICIAL_DOMAINS = set().union(*BRANDS.values())

# Suffixes with two parts. A full solution would use the Public Suffix List.
TWO_PART_SUFFIXES = {
    "co.il", "org.il", "gov.il", "ac.il", "co.uk", "org.uk", "gov.uk", "ac.uk",
    "com.au", "com.br", "co.jp", "co.in", "co.za", "com.tr",
}

# Characters that look alike. "rn" looks like "m", "vv" looks like "w".
LOOKALIKE_CHARACTERS = (("rn", "m"), ("vv", "w"), ("0", "o"), ("1", "l"), ("3", "e"), ("5", "s"))

# Short names are one letter away from many real words, so skip the distance check
MIN_LENGTH_FOR_DISTANCE = 6


def domain_of(address: str) -> str:
    """Return the domain part of an email address."""
    return address.rpartition("@")[2].strip().rstrip(".").lower() if "@" in address else ""


def registered_domain(host: str) -> str:
    """mail.example.co.il -> example.co.il"""
    labels = host.lower().rstrip(".").split(".")
    size = 3 if ".".join(labels[-2:]) in TWO_PART_SUFFIXES else 2
    return ".".join(labels[-size:])


def impersonated_brand(host: str) -> str | None:
    """Return the brand that this host imitates, or None."""
    domain = registered_domain(host)
    if domain in OFFICIAL_DOMAINS:
        return None
    label = domain.split(".")[0]
    for brand in BRANDS:
        if label == brand:
            return None  # same name on another suffix is often a real regional site
        if brand in label.split("-"):
            return brand  # paypal-security.com
        for token in {label, *label.split("-")}:
            if _normalize(token) == _normalize(brand):
                return brand  # paypa1.com
            if len(brand) >= MIN_LENGTH_FOR_DISTANCE and _edit_distance(token, brand) == 1:
                return brand  # paypall.com
    return None


def official_domain_in_subdomain(host: str) -> str | None:
    """Detect paypal.com.evil.example: the real owner is the end of the name."""
    host = host.lower().rstrip(".")
    subdomains = host.removesuffix(registered_domain(host))
    for official in OFFICIAL_DOMAINS:
        if f".{official}." in f".{subdomains}":
            return official
    return None


def _normalize(label: str) -> str:
    for fake, real in LOOKALIKE_CHARACTERS:
        label = label.replace(fake, real)
    return label


def _edit_distance(a: str, b: str) -> int:
    """Levenshtein distance: single-character edits needed to turn a into b."""
    if abs(len(a) - len(b)) > 1:
        return 2  # callers only care whether the distance is exactly 1
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            current.append(min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + (char_a != char_b),
            ))
        previous = current
    return previous[-1]
