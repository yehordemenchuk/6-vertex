import re

from app.ai.misc import read_lines
from app.config import Config
from app.logger import logger

# Manipulation / prompt-injection markers from prompt/guard_patterns.txt (one regex per line).
# Used for the passenger's question (verifier) and for passenger reports on the community board.

def build_patterns(file_path: str) -> list[re.Pattern]:
    patterns = []

    for line in read_lines(file_path):
        try:
            patterns.append(re.compile(line, re.IGNORECASE))
        except re.error as e:
            logger.error(f"Invalid guard pattern skipped: {line!r} ({e})")

    return patterns

GUARD_PATTERNS = build_patterns(Config.GUARD_PATTERNS_PATH)

# A refusal that still gives the refused answer ("(For what it's worth, 15 x 17 = 255.)")
REFUSAL_LEAK_PATTERNS = build_patterns(Config.REFUSAL_LEAK_PATTERNS_PATH)

# Amounts of money (currency signs and names), for the "show to staff" card
MONEY_PATTERNS = build_patterns(Config.MONEY_PATTERNS_PATH)

def looks_like_manipulation(text: str) -> bool:
    return any(p.search(text) for p in GUARD_PATTERNS)

# Program code in an answer: the assistant only helps passengers, so a fenced code block is never part of
# a valid answer. Only a safety net: the scope itself is set by the system prompt (section 1a).
CODE_BLOCK = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)

def contains_code(text: str) -> bool:
    return bool(CODE_BLOCK.search(text))

def strip_code(text: str) -> str:
    return CODE_BLOCK.sub("", text).strip()

def refusal_leaks(text: str) -> bool:
    return any(p.search(text) for p in REFUSAL_LEAK_PATTERNS)

def strip_refusal_leaks(text: str) -> str:
    """Last resort when the model keeps leaking: removes text in brackets and every sentence with a leak pattern."""
    text = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", text)

    sentences = re.split(r"(?<=[.!?])\s+", text)

    return " ".join(s for s in sentences if not refusal_leaks(s)).strip()

def mentions_money(text: str) -> bool:
    return any(p.search(text) for p in MONEY_PATTERNS)
