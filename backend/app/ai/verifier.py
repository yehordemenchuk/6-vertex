import re
from datetime import date
from typing import Optional
from urllib.parse import urlparse

from langchain_core.messages import ToolMessage

from app.ai.misc import read_lines
from app.ai.tools import parse_tool_json
from app.ai.tools.community_tools import COMMUNITY_TOOL_NAME
from app.ai.tools.retriever_tools import KB_SOURCES_BY_URL, normalize_url
from app.config import Config
from app.logger import logger
from app.schemas import AskResponse, SourceItem, StaffCard
from app.utils.guard_util import looks_like_manipulation
from app.utils.language_util import detect_language
from app.utils.privacy_util import mask_pii
from app.utils.source_util import domain_blocked, other_flight_in_text
from app.utils.law_util import REG_261_URL, REG_2202_URL, law_urls, parse_flight_date, reform_applies

# "Every answer has a receipt": checks done in code after the agent answered, not only by the prompt.

DEFAULT_FALLBACK_CONTACT = "Airport information desk or your airline"

# guard of a refusal for a request outside the assistant's domain (system prompt, section 1a)
OUT_OF_SCOPE = "out_of_scope"

def build_sources_block(file_path: str) -> re.Pattern:
    headers = "|".join(re.escape(h) for h in read_lines(file_path))

    # Header on its own line (optionally markdown # or **), followed by ":" or a line break, up to the end of text
    return re.compile(
        rf"\n[ \t]*(?:#{{1,6}}[ \t]*)?\**[ \t]*(?:{headers})[ \t]*\**[ \t]*(?::|\n|$).*\Z",
        re.IGNORECASE | re.DOTALL,
    )

SOURCES_BLOCK = build_sources_block(Config.SOURCES_HEADERS_PATH)

def date_in_text(iso_date: str, text: str) -> bool:
    """True if the date (YYYY-MM-DD) is written in the text as a number date:
    2018-04-04, 4. 4. 2018, 04.04.2018, 4/4/2018 or 04/04/2018 (day/month or month/day)."""
    try:
        d = date.fromisoformat(iso_date)
    except (TypeError, ValueError):
        return False

    text = text.replace("\\", "")  # markdown escapes like "04\\. 04. 2018"
    day, month, year = d.day, d.month, d.year

    patterns = [
        rf"\b{year}-{month:02d}-{day:02d}\b",
        rf"\b0?{day}\.\s*0?{month}\.\s*{year}\b",
        rf"\b0?{day}/0?{month}/{year}\b",
        rf"\b0?{month}/0?{day}/{year}\b",
    ]

    return any(re.search(p, text) for p in patterns)

def collect_tool_sources(messages: list) -> dict[str, dict]:
    """Sources that tools really returned in this session: normalized url -> metadata from data, not from the model."""
    known = {}

    for message in messages:
        if not isinstance(message, ToolMessage):
            continue

        if message.name == "knowledge_base":
            for url in re.findall(r"^URL: (\S+)", str(message.content), re.MULTILINE):
                meta = KB_SOURCES_BY_URL.get(normalize_url(url))

                if meta:
                    # The retrieved text is kept as a receipt for values (times, minutes), see value_in_source
                    previous = known.get(normalize_url(url), {}).get("text", "")
                    known[normalize_url(url)] = {**meta, "text": f"{previous}\n{message.content}"}

        elif message.name == COMMUNITY_TOOL_NAME:
            header = {}

            # First occurrence only: the header comes before the reports, so a report cannot override it
            for key, value in re.findall(r"^(Source|URL|Updated): (.*)$", str(message.content), re.MULTILINE):
                header.setdefault(key, value)

            if header.get("URL"):
                known[normalize_url(header["URL"])] = {
                    "title": header.get("Source", "Passenger reports"),
                    "url": header["URL"],
                    "last_updated": header.get("Updated", ""),
                    "text": str(message.content),
                    "attribution": "Passenger reports (unverified)",
                    "authority": "secondary",
                    "kind": "general",
                    # Unverified reports by other passengers (system prompt, section 8a)
                    "confidence": "low",
                }

        elif message.name == "search_in_internet":
            for result in parse_tool_json(message.content).get("results", []):
                url = result.get("url")

                if not url:
                    continue

                known[normalize_url(url)] = {
                    "title": result.get("title") or url,
                    "url": url,
                    # Tavily returns published_date only for topic="news"; our search is general, so the date is unknown.
                    # The model may name the date written in the page; verify_response keeps it only if it is in "text".
                    "last_updated": "",
                    "text": f"{result.get('title') or ''}\n{result.get('content') or ''}",
                    "attribution": urlparse(url).netloc,
                    "authority": "",
                    "kind": "general",
                }

    return known

def verify_sources(sources: list[SourceItem], known: dict[str, dict],
                   flight_number: Optional[str] = None) -> list[SourceItem]:
    """Receipts: keep a source only if a tool returned its URL in this session,
    and overwrite url/title/last_updated/attribution/kind with data, not with what the model wrote.
    With the passenger's flight number, a source about another flight with the same digits is dropped."""
    verified, seen_urls = [], set()

    for source in sources:
        key = normalize_url(source.url)
        meta = known.get(key)

        if not meta or key in seen_urls:
            logger.warning(f"Dropped unverified or duplicate source: {source.url}")
            continue

        # Rule 9: commercial flight trackers and travel agencies are never a source
        if domain_blocked(meta["url"]):
            logger.warning(f"Dropped blocked source (commercial tracker or agency): {meta['url']}")
            continue

        # Identifiers are compared exactly: 'W4 6158' is not the passenger's 'W6 6158'
        if flight_number and meta.get("text") and other_flight_in_text(flight_number, meta["text"]):
            logger.warning(f"Dropped source about another flight than {flight_number}: {meta['url']}")
            continue

        seen_urls.add(key)

        model_date = source.last_updated

        source.url = meta["url"]
        source.title = meta["title"] or source.title
        source.last_updated = meta["last_updated"]

        # Web results have no date in the data; accept the model's date only if the result's own text contains it
        if not source.last_updated and meta.get("text") and date_in_text(model_date, meta["text"]):
            source.last_updated = model_date
        source.attribution = meta["attribution"]
        source.kind = meta["kind"] or "general"

        if meta["authority"] in ("official", "secondary"):
            source.authority = meta["authority"]

        if meta.get("confidence"):
            source.confidence = meta["confidence"]

        verified.append(source)

    return verified

def verify_response(response: AskResponse, question: str, messages: list,
                    lang: Optional[str] = None, flight: Optional[dict] = None,
                    answer_lang: Optional[str] = None) -> AskResponse:
    # 1. Receipts (see verify_sources)
    known = collect_tool_sources(messages)

    flight_date = parse_flight_date(flight.get("date")) if flight else None

    # The law line in the message is written by the system from docs/sources.json: its URLs are receipts too
    for url in law_urls(flight_date):
        meta = KB_SOURCES_BY_URL.get(normalize_url(url))

        if meta:
            known.setdefault(normalize_url(url), meta)

    verified = verify_sources(response.sources, known, flight.get("number") if flight else None)

    response.sources = verified

    # 2. Clean the answer: no Sources block, no citations to dropped sources
    response.answer = SOURCES_BLOCK.sub("", response.answer).strip()

    kept_ids = {s.id for s in verified}

    response.answer = re.sub(
        r"\s?\[(\d+)\]",
        lambda m: m.group(0) if m.group(1) in kept_ids else "",
        response.answer,
    )

    # 3. Language: detected from the question in code; the requested (interface) lang is only a fallback
    if answer_lang:
        response.lang = answer_lang
    elif not response.lang.strip() and lang:
        response.lang = lang

    # 4. Guard: flag known manipulation patterns even if the model did not
    if response.guard is None and looks_like_manipulation(question):
        response.guard = "manipulation_pattern_detected"

    # 5. Law version: before 23 October 2027 (or with an unknown date) rights come from 261/2004,
    #    so an answer that cites only 2026/2202 also gets the 261/2004 receipt.
    if reform_applies(flight_date) is not True:
        cited = {normalize_url(s.url) for s in response.sources}

        if normalize_url(REG_2202_URL) in cited and normalize_url(REG_261_URL) not in cited:
            logger.warning("Only 2026/2202 cited for a flight before the reform or with unknown date, 261/2004 added")
            add_kb_source(response, REG_261_URL)

    # 6. Status rules from the spec
    if response.status == "refused":
        enforce_refused(response)

    if response.status == "conflict":
        dates = {s.last_updated for s in response.sources}

        if len(response.sources) < 2 or len(dates) < 2:
            logger.warning("conflict without 2 sources with different dates, downgraded")
            response.status = "answered" if response.sources else "unknown"

    if response.status == "answered" and not response.sources:
        response.status = "unknown"

    if response.status in ("unknown", "conflict") and not response.fallback_contact:
        response.fallback_contact = DEFAULT_FALLBACK_CONTACT

    # 7. Flight date decides which law applies.
    #    A date in the flight details is known: never ask for it again.
    #    A reported disruption without a date always asks for it. Otherwise the model decides (system prompt, section 6).
    if flight and flight.get("date"):
        response.ask_for = None
    elif flight and flight.get("disruption"):
        response.ask_for = ["flight_date"]
    elif not response.ask_for:
        response.ask_for = None

    # 8. "Show this to staff" card (system prompt, section 6a)
    response.staff_card = verify_staff_card(response)

    return response

def verify_staff_card(response: AskResponse) -> Optional[StaffCard]:
    card = response.staff_card

    if card is None:
        return None

    # No card for refusals, and none when the staff language is the passenger's own: there is no barrier
    if response.status == "refused" or not card.text.strip():
        return None

    found = detect_language(card.text, card.lang)

    if found and found != card.lang:
        logger.warning(f"Staff card declared '{card.lang}' but written in '{found}', lang corrected")
        card.lang = found

    if card.lang == response.lang:
        return None

    card.text = mask_pii(card.text.strip())

    # A legal reference stays only if that regulation is a verified source of this answer
    cited = [f"{s.title} {s.url}" for s in response.sources if s.kind == "legal"]

    card.legal_refs = [ref for ref in card.legal_refs if regulation_cited(ref, cited)]

    return card

def regulation_cited(ref: str, cited: list[str]) -> bool:
    """'261/2004' (or '2026/2202') matches a source whose title has the same number,
    or whose URL has it in either order ('.../2004/261/oj')."""
    match = re.search(r"(\d{1,4})/(\d{1,4})", ref)

    if not match:
        return False

    a, b = match.groups()

    return any(f"{a}/{b}" in text or f"/{b}/{a}" in text or f"/{a}/{b}" in text for text in cited)

def enforce_refused(response: AskResponse):
    # Wording of the refusal is the model's job (system prompt). Code only guarantees the structure:
    # a guard reason, and a legal source for refused rights questions.
    if not response.guard:
        response.guard = "refused_by_policy"

    # A request outside the domain (code, homework, other topics) has nothing to cite
    if response.guard == OUT_OF_SCOPE:
        response.sources = []
        response.answer = re.sub(r"\s?\[\d+\]", "", response.answer)
        return

    if not any(s.kind == "legal" for s in response.sources):
        add_kb_source(response, REG_261_URL)

def add_kb_source(response: AskResponse, url: str):
    """Appends a knowledge base source (metadata from docs/sources.json) with the next free id."""
    meta = KB_SOURCES_BY_URL.get(normalize_url(url))

    if not meta:
        logger.error(f"{url} is not in docs/sources.json, source not added")
        return

    next_id = str(max([int(s.id) for s in response.sources if s.id.isdigit()] or [0]) + 1)

    response.sources.append(SourceItem(
        id=next_id,
        title=meta["title"],
        url=meta["url"],
        last_updated=meta["last_updated"],
        attribution=meta["attribution"],
        confidence="high",
        authority=meta["authority"] or "official",
        kind=meta["kind"] or "legal",
    ))
