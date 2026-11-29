import re
from datetime import datetime, timedelta
from typing import Optional

from app.ai.tools.retriever_tools import normalize_url
from app.ai.verifier import collect_tool_sources, verify_sources
from app.config import Config
from app.logger import logger
from app.schemas import (SourceItem, TimelineFacts, TimelineFlight, TimelineGate, TimelineOpenService,
                         TimelineQueueOut, TimelineResponse)
from app.utils.source_util import flight_in_text, identifier_in_text
from app.utils.time_util import (is_open, minutes_between, number_in_text, parse_hhmm, parse_local, parse_utc,
                                 time_in_text, zone)

# Personal timeline: the model collects facts with sources (TimelineFacts), code checks every value
# against the text of its source and does the arithmetic. A value that is not in its source is dropped
# and listed in "unverified".

class Receipts:
    def __init__(self, sources: list[SourceItem], known: dict[str, dict]):
        self.by_id = {s.id: s for s in sources}
        self.known = known
        self.used: set[str] = set()

    def text(self, source_id: str) -> Optional[str]:
        """Text the tool returned for this source, or None if the source was not verified."""
        source = self.by_id.get(source_id)

        if source is None:
            return None

        return self.known.get(normalize_url(source.url), {}).get("text", "")

    def use(self, source_id: str):
        self.used.add(source_id)

def build_timeline(facts: TimelineFacts, messages: list, lang: str, request_flight: Optional[dict] = None) -> TimelineResponse:
    known = collect_tool_sources(messages)
    logger.debug(f"Timeline facts from the model: {facts.model_dump_json()}")

    # The passenger's flight number is the identifier, exactly as entered; the model's version is not used
    number = (request_flight or {}).get("number") or facts.flight_number

    receipts = Receipts(verify_sources(facts.sources, known, number), known)
    unverified: list[str] = []

    flight = TimelineFlight(
        number=number,
        from_iata=facts.from_iata.upper(),
        to_iata=facts.to_iata.upper(),
        from_city=facts.from_city,
        to_city=facts.to_city,
    )

    tz = zone(facts.airport_timezone)

    response = TimelineResponse(status="unknown", lang=facts.lang or lang, flight=flight,
                                not_confirmed=facts.not_confirmed)

    if tz is None:
        logger.warning(f"Timeline: unknown time zone {facts.airport_timezone!r}, nothing can be computed")
        unverified.append("timezone")
        response.unverified = unverified
        response.sources = []
        return response

    now = datetime.now(tz)
    flight.timezone = facts.airport_timezone
    response.now_local = now.isoformat(timespec="minutes")

    # Departure: scheduled, and estimated if a status source gives a new time.
    # The source must name this very flight: a page about another flight with the same digits is no receipt.
    # The model sometimes finds the time but leaves departure_source_id empty or wrong: then look for the
    # receipt ourselves among the verified sources (official first). The check itself is not relaxed.
    if not departure_receipt_ok(facts, receipts, number, tz):
        found = find_departure_source(facts, receipts, number, tz)

        if found:
            logger.info(f"Timeline {number}: departure source {facts.departure_source_id!r} -> {found!r}")
            facts.departure_source_id = found

    departure_text = receipts.text(facts.departure_source_id)

    if departure_text is not None and not flight_in_text(number, departure_text):
        logger.warning(f"Timeline: departure source does not mention {number}")
        departure_text = None

    departure = verified_time(facts.departure_local, departure_text, tz)
    estimated = verified_time(facts.departure_estimated_local, departure_text, tz)

    if facts.departure_local and departure is None:
        unverified.append("departure")

    if facts.departure_estimated_local and estimated is None:
        unverified.append("departure_estimated")

    if departure or estimated:
        receipts.use(facts.departure_source_id)
        flight.source_id = facts.departure_source_id
        flight.kind = facts.departure_kind
        flight.departure_local = departure.isoformat(timespec="minutes") if departure else None
        flight.estimated_local = estimated.isoformat(timespec="minutes") if estimated else None
        response.status = "answered"

    effective = estimated or departure

    # Without a verified source about this flight the route is not confirmed either:
    # keep only what the passenger gave
    if not (departure or estimated):
        given = request_flight or {}
        flight.from_iata = str(given.get("from") or "").upper()
        flight.to_iata = str(given.get("to") or "").upper()
        flight.from_city = facts.from_city if given.get("from") else ""
        flight.to_city = facts.to_city if given.get("to") else ""

    if effective:
        response.minutes_to_departure = minutes_between(now, effective)
        response.phase = "before_departure" if response.minutes_to_departure > 0 else "departed"

    # Gate: the gate itself, and when the gate closes
    if facts.gate:
        text = receipts.text(facts.gate_source_id)

        if text is not None and identifier_in_text(facts.gate, text):
            receipts.use(facts.gate_source_id)
            flight.gate = facts.gate
            flight.gate_source_id = facts.gate_source_id
        else:
            unverified.append("gate")

    gate_by = None

    if facts.gate_close_minutes is not None:
        text = receipts.text(facts.gate_close_source_id)

        if text is not None and number_in_text(facts.gate_close_minutes, text) and effective:
            receipts.use(facts.gate_close_source_id)
            gate_by = effective - timedelta(minutes=facts.gate_close_minutes)
            response.gate = TimelineGate(be_at_gate_local=gate_by.strftime("%H:%M"),
                                         gate_close_minutes=facts.gate_close_minutes,
                                         source_id=facts.gate_close_source_id)
        elif text is None or not number_in_text(facts.gate_close_minutes, text):
            unverified.append("gate_close")

    # Security queue: only a fresh passenger report that really says this number
    queue = facts.security_queue

    if queue:
        age = verified_queue_age(queue.minutes, queue.posted_at, queue.source_id, receipts)

        if age is None:
            unverified.append("queue")
        elif age > Config.COMMUNITY_QUEUE_FRESH_MINUTES:
            logger.info(f"Timeline: queue report is {age} min old, not used")
        else:
            receipts.use(queue.source_id)
            response.security_queue = TimelineQueueOut(minutes=queue.minutes, age_minutes=age,
                                                       source_id=queue.source_id)

    if gate_by and response.phase == "before_departure":
        response.free_minutes = minutes_between(now, gate_by) - (response.security_queue.minutes
                                                                  if response.security_queue else 0)

    # Services open right now, by their opening hours
    for service in facts.services:
        text = receipts.text(service.source_id)
        opens, closes = parse_hhmm(service.opens), parse_hhmm(service.closes)

        if text is None or not opens or not closes or not time_in_text(opens, text) or not time_in_text(closes, text):
            unverified.append(f"service:{service.name}")
            continue

        if is_open(now.time(), opens, closes):
            receipts.use(service.source_id)
            response.open_now.append(TimelineOpenService(
                name=service.name, location=service.location, until_local=closes.strftime("%H:%M"),
                days_note=service.days_note, source_id=service.source_id,
            ))

    # Transport: the source must be verified; a travel time stays only if it is written in the source
    for option in facts.transport:
        text = receipts.text(option.source_id)

        if text is None:
            unverified.append(f"transport:{option.line or option.mode}")
            continue

        if option.duration_minutes is not None and not number_in_text(option.duration_minutes, text):
            option.duration_minutes = None

        if option.line and not identifier_in_text(option.line, text):
            unverified.append(f"transport:{option.line}")
            continue

        receipts.use(option.source_id)
        response.transport.append(option)

    # Only sources that back something that stayed in the timeline
    response.sources = [s for s in receipts.by_id.values() if s.id in receipts.used]
    response.unverified = unverified

    if unverified:
        logger.warning(f"Timeline {number}: removed unverified {unverified}")

    return response

def departure_receipt_ok(facts: TimelineFacts, receipts: Receipts, number: str, tz) -> bool:
    """True if the cited departure source names this flight and backs at least one of the given times."""
    text = receipts.text(facts.departure_source_id)

    if text is None or not flight_in_text(number, text):
        return False

    return bool(verified_time(facts.departure_local, text, tz) or verified_time(facts.departure_estimated_local, text, tz))

def find_departure_source(facts: TimelineFacts, receipts: Receipts, number: str, tz) -> Optional[str]:
    """Id of a verified source that names this flight and contains the departure time, official sources first."""
    if not (facts.departure_local or facts.departure_estimated_local):
        return None

    candidates = sorted(receipts.by_id.values(), key=lambda s: s.authority != "official")

    for source in candidates:
        text = receipts.text(source.id)

        if text is None or not flight_in_text(number, text):
            continue

        if verified_time(facts.departure_local, text, tz) or verified_time(facts.departure_estimated_local, text, tz):
            return source.id

    return None

def verified_time(value: str, text: Optional[str], tz) -> Optional[datetime]:
    if not value:
        return None

    parsed = parse_local(value, tz)

    if parsed is None or text is None or not time_in_text(parsed.time(), text):
        return None

    return parsed

def verified_queue_age(minutes: int, posted_at: str, source_id: str, receipts: Receipts) -> Optional[int]:
    """Age of the report in minutes if the community result has a report with this time and this number."""
    source = receipts.by_id.get(source_id)
    text = receipts.text(source_id)

    # Only the passenger reports source can back a queue
    if source is None or text is None or "/community" not in source.url:
        return None

    stamp = posted_at.strip()[:16]

    for line in re.findall(rf"^\[{re.escape(stamp)} UTC[^\]]*\] (.*)$", text, re.MULTILINE):
        if number_in_text(minutes, line):
            posted = parse_utc(stamp)

            return minutes_between(posted, datetime.now(posted.tzinfo)) if posted else None

    return None
