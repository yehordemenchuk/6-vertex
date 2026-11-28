import re
from datetime import datetime, time, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Local time arithmetic for the personal timeline (app/ai/timeline.py): done in code, never by the model.

def zone(name: str) -> Optional[ZoneInfo]:
    """IANA time zone ("Europe/Bratislava"), or None if the name is unknown."""
    try:
        return ZoneInfo(name.strip()) if name and name.strip() else None
    except (ZoneInfoNotFoundError, ValueError):
        return None

def parse_local(value: str, tz: ZoneInfo) -> Optional[datetime]:
    """'YYYY-MM-DD HH:MM' (or ISO) in local time of tz -> aware datetime; None if not parseable."""
    try:
        parsed = datetime.fromisoformat(value.strip().replace(" ", "T", 1))
    except (AttributeError, ValueError):
        return None

    return parsed.replace(tzinfo=tz) if parsed.tzinfo is None else parsed.astimezone(tz)

def parse_utc(value: str) -> Optional[datetime]:
    """'YYYY-MM-DD HH:MM' in UTC -> aware datetime; None if not parseable."""
    try:
        parsed = datetime.fromisoformat(value.strip().replace(" ", "T", 1))
    except (AttributeError, ValueError):
        return None

    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed

def parse_hhmm(value: str) -> Optional[time]:
    match = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", value or "")

    if not match:
        return None

    hours, minutes = int(match.group(1)), int(match.group(2))

    if hours == 24 and minutes == 0:
        return time(23, 59)

    return time(hours, minutes) if hours < 24 and minutes < 60 else None

def is_open(now: time, opens: time, closes: time) -> bool:
    """Opening hours that may run past midnight (22:00-02:00)."""
    if opens <= closes:
        return opens <= now < closes

    return now >= opens or now < closes

def minutes_between(start: datetime, end: datetime) -> int:
    return int((end - start).total_seconds() // 60)

def time_in_text(value: time, text: str) -> bool:
    """True if the time is written in the text: 8:40, 08:40, 8.40, 20:40, or 8:40 PM."""
    hour, minute = value.hour, value.minute

    patterns = [rf"(?<!\d)0?{hour}[:.]{minute:02d}(?!\d)"]

    if value == time(23, 59):
        patterns.append(r"(?<!\d)24[:.]00(?!\d)")

    hour12 = hour % 12 or 12
    suffix = "a\\.?m" if hour < 12 else "p\\.?m"
    patterns.append(rf"(?<!\d)0?{hour12}(?:[:.]{minute:02d})?\s*{suffix}" if minute == 0
                    else rf"(?<!\d)0?{hour12}[:.]{minute:02d}\s*{suffix}")

    return any(re.search(p, text, re.IGNORECASE) for p in patterns)

def number_in_text(value: int, text: str) -> bool:
    return re.search(rf"(?<!\d){value}(?!\d)", text) is not None
