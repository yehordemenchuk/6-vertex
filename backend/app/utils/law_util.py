from datetime import date
from typing import Optional

# Which passenger-rights law applies is decided in code from the flight date, not left to the model.
# The agent gets one line with the decision and the exact URL to cite (same URLs as docs/sources.json).

REFORM_APPLIES_FROM = date(2027, 10, 23)  # Regulation (EU) 2026/2202: "It shall apply from 23 October 2027"

REG_261_URL = "https://eur-lex.europa.eu/eli/reg/2004/261/oj"
REG_2202_URL = "https://eur-lex.europa.eu/eli/reg/2026/2202/oj"

def parse_flight_date(value: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None

def reform_applies(flight_date: Optional[date]) -> Optional[bool]:
    """True/False for a known flight date, None if the date is unknown."""
    return None if flight_date is None else flight_date >= REFORM_APPLIES_FROM

def applicable_law_line(flight_date: Optional[date]) -> str:
    applies = reform_applies(flight_date)

    if applies is False:
        return (f"Passenger-rights law for this flight date ({flight_date.isoformat()}), decided by the system: "
                f"Regulation (EC) 261/2004. Cite {REG_261_URL} for every right, amount and deadline. "
                f"Cite Regulation 2026/2202 ({REG_2202_URL}) only to say that its new rules apply from 23 October 2027.")

    if applies is True:
        return (f"Passenger-rights law for this flight date ({flight_date.isoformat()}), decided by the system: "
                f"Regulation (EC) 261/2004 as amended by Regulation (EU) 2026/2202. "
                f"Cite {REG_2202_URL} for the amended rules and {REG_261_URL} for rules it did not change.")

    return ("Flight date is not in the flight details. If the question states a flight date: before 23 October 2027 "
            f"cite Regulation (EC) 261/2004 ({REG_261_URL}); from 23 October 2027 cite Regulation (EU) 2026/2202 "
            f"({REG_2202_URL}). Without a date, cite {REG_261_URL} for general passenger rights and mention "
            "Regulation 2026/2202 only as the change that applies from 23 October 2027.")
