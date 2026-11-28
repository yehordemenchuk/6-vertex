import re
from typing import Optional
from urllib.parse import urlparse

from app.ai.misc import read_lines
from app.config import Config

# Domains that are never a source (prompt/blocked_source_domains.txt): commercial flight trackers and travel agencies.
# Used twice: excluded from the web search, and dropped by the receipt check if a result still contains them.

BLOCKED_DOMAINS = [line.lower() for line in read_lines(Config.BLOCKED_SOURCE_DOMAINS_PATH)]

# Full domains only: the search API expects real domains, not names without a top-level domain
SEARCH_EXCLUDE_DOMAINS = [domain for domain in BLOCKED_DOMAINS if "." in domain]

def domain_blocked(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()

    return any(re.search(rf"(^|\.){re.escape(domain)}(\.|$)", host) for domain in BLOCKED_DOMAINS)

# Identifiers (flight numbers, gates, lines, codes) are compared exactly as written: the same characters,
# as a whole token. "3" does not match "B3" or "13", "W6 6158" does not match "W4 6158" or "W6 61580".
# The only tolerance: a space or dash between the airline code and the flight digits ("W6 6158" = "W66158"),
# because airlines and airports write the same number both ways.

TOKEN_EDGE_BEFORE = r"(?<![A-Za-z0-9])"
TOKEN_EDGE_AFTER = r"(?![A-Za-z0-9])"

FLIGHT_NUMBER = re.compile(r"^([A-Z]{3}|[A-Z0-9]{2})[\s\-]?(\d{1,4}[A-Z]?)$")

def identifier_in_text(value: str, text: str) -> bool:
    """True if the identifier is written in the text exactly, as a whole token (letter case ignored)."""
    value = value.strip()

    return bool(value) and re.search(TOKEN_EDGE_BEFORE + re.escape(value) + TOKEN_EDGE_AFTER, text, re.IGNORECASE) is not None

def split_flight(number: str) -> Optional[tuple[str, str]]:
    """'W6 6158' -> ('W6', '6158'); None if it is not a flight number."""
    match = FLIGHT_NUMBER.match(number.strip().upper())

    return (match.group(1), match.group(2)) if match else None

def flight_pattern(code: str, digits: str) -> str:
    return TOKEN_EDGE_BEFORE + code + r"[\s\-]?" + re.escape(digits) + TOKEN_EDGE_AFTER

def flight_in_text(number: str, text: str) -> bool:
    """True if this exact flight number is written in the text."""
    parts = split_flight(number)

    if parts is None:
        return identifier_in_text(number, text)

    return re.search(flight_pattern(re.escape(parts[0]), parts[1]), text, re.IGNORECASE) is not None

def other_flight_in_text(number: str, text: str) -> bool:
    """True if the text names another flight with the same digits ('W4 6158' for 'W6 6158') and not this one:
    such a page is about a different flight."""
    parts = split_flight(number)

    if parts is None or flight_in_text(number, text):
        return False

    code, digits = parts

    others = re.findall(flight_pattern(r"([A-Za-z]{3}|[A-Za-z0-9]{2})", digits), text)

    return any(other.upper() != code for other in others)
