import re

# Contact details are not shown on the shared community board: anyone can read it.

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_CANDIDATE = re.compile(r"\+?\d[\d\s().-]{7,}\d")

MIN_PHONE_DIGITS = 9  # dates (2026-11-28) and times have fewer digits and stay readable

def mask_phone(match: re.Match) -> str:
    digits = sum(ch.isdigit() for ch in match.group(0))

    return "[phone hidden]" if digits >= MIN_PHONE_DIGITS else match.group(0)

def mask_pii(text: str) -> str:
    return PHONE_CANDIDATE.sub(mask_phone, EMAIL.sub("[email hidden]", text))
