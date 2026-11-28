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
from app.schemas import AskResponse, SourceItem

# "Every answer has a receipt": checks done in code after the agent answered, not only by the prompt.

DEFAULT_FALLBACK_CONTACT = "Airport information desk or your airline"

def build_guard_patterns(file_path: str) -> list[re.Pattern]:
    patterns = []

    for line in read_lines(file_path):
        try:
            patterns.append(re.compile(line, re.IGNORECASE))
        except re.error as e:
            logger.error(f"Invalid guard pattern skipped: {line!r} ({e})")

    return patterns

def build_sources_block(file_path: str) -> re.Pattern:
    headers = "|".join(re.escape(h) for h in read_lines(file_path))

    # Header on its own line (optionally markdown # or **), followed by ":" or a line break, up to the end of text
    return re.compile(
        rf"\n[ \t]*(?:#{{1,6}}[ \t]*)?\**[ \t]*(?:{headers})[ \t]*\**[ \t]*(?::|\n|$).*\Z",
        re.IGNORECASE | re.DOTALL,
    )

GUARD_PATTERNS = build_guard_patterns(Config.GUARD_PATTERNS_PATH)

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
                    known[normalize_url(url)] = meta

        elif message.name == COMMUNITY_TOOL_NAME:
            header = dict(re.findall(r"^(Source|URL|Updated): (.*)$", str(message.content), re.MULTILINE))

            if header.get("URL"):
                known[normalize_url(header["URL"])] = {
                    "title": header.get("Source", "Passenger reports"),
                    "url": header["URL"],
                    "last_updated": header.get("Updated", ""),
                    "attribution": "Passenger reports (unverified)",
                    "authority": "secondary",
                    "kind": "general",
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

def verify_response(response: AskResponse, question: str, messages: list,
                    lang: Optional[str] = None, flight: Optional[dict] = None) -> AskResponse:
    # 1. Receipts: keep a source only if a tool returned its URL in this session,
    #    and overwrite url/title/last_updated/attribution/kind with data, not with what the model wrote.
    known = collect_tool_sources(messages)

    verified, seen_urls = [], set()

    for source in response.sources:
        key = normalize_url(source.url)
        meta = known.get(key)

        if not meta or key in seen_urls:
            logger.warning(f"Dropped unverified or duplicate source: {source.url}")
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

        verified.append(source)

    response.sources = verified

    # 2. Clean the answer: no Sources block, no citations to dropped sources
    response.answer = SOURCES_BLOCK.sub("", response.answer).strip()

    kept_ids = {s.id for s in verified}

    response.answer = re.sub(
        r"\s?\[(\d+)\]",
        lambda m: m.group(0) if m.group(1) in kept_ids else "",
        response.answer,
    )

    # 3. Language: the answer follows the question's language; the requested lang is only a fallback
    if not response.lang.strip() and lang:
        response.lang = lang

    # 4. Guard: flag known manipulation patterns even if the model did not
    if response.guard is None and any(p.search(question) for p in GUARD_PATTERNS):
        response.guard = "manipulation_pattern_detected"

    # 5. Status rules from the spec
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

    # 6. Flight date decides which law applies.
    #    A date in the flight details is known: never ask for it again.
    #    A reported disruption without a date always asks for it. Otherwise the model decides (system prompt, section 6).
    if flight and flight.get("date"):
        response.ask_for = None
    elif flight and flight.get("disruption"):
        response.ask_for = ["flight_date"]
    elif not response.ask_for:
        response.ask_for = None

    return response

def enforce_refused(response: AskResponse):
    # Wording of the refusal is the model's job (system prompt). Code only guarantees the structure:
    # a guard reason and a legal source.
    if not response.guard:
        response.guard = "refused_by_policy"

    if not any(s.kind == "legal" for s in response.sources):
        legal = next((m for m in KB_SOURCES_BY_URL.values() if m["kind"] == "legal"), None)

        if legal:
            next_id = str(max([int(s.id) for s in response.sources if s.id.isdigit()] or [0]) + 1)

            response.sources.append(SourceItem(
                id=next_id,
                title=legal["title"],
                url=legal["url"],
                last_updated=legal["last_updated"],
                attribution=legal["attribution"],
                confidence="high",
                authority=legal["authority"] or "official",
                kind="legal",
            ))
