import json
from datetime import date
from typing import Optional

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from app.ai.misc import read_txt
from app.ai.verifier import collect_tool_sources
from app.config import Config
from app.logger import logger
from app.schemas import StaffCardDraft, StaffCardLine, StaffCardResponse
from app.utils.guard_util import mentions_money
from app.utils.law_util import applicable_regulations, regulation_number
from app.utils.privacy_util import mask_pii

# "Show to staff" card: one model call without tools, built only from what the passenger wrote.
# The assistant's answers are not given to the model, so it cannot carry their claims into the card.
# Code checks the result: no money, no contact details, at most STAFF_CARD_MAX_LINES lines,
# and the regulations come from this session's receipts, not from the model.

STAFF_CARD_PROMPT = read_txt(Config.STAFF_CARD_PROMPT_PATH)

def passenger_messages(messages: list[BaseMessage]) -> list[str]:
    """What the passenger wrote in the session: their questions, without the lines added by the system
    (current time, language, flight details, law line) and without internal correction messages."""
    texts = []

    for message in messages:
        if not isinstance(message, HumanMessage):
            continue

        kwargs = message.additional_kwargs or {}

        if kwargs.get("internal"):
            continue

        # The question is stored separately since the system lines were added; older sessions: the last block
        question = kwargs.get("question") or str(message.content).split("\n\n")[-1]

        if question.strip():
            texts.append(question.strip())

    return texts

def build_card_input(questions: list[str], target_lang: str, lang: str, flight: Optional[dict]) -> str:
    return "\n".join([
        f"Staff language: {target_lang}",
        f"Passenger language: {lang}",
        f"Flight details: {json.dumps(flight, ensure_ascii=False) if flight else 'none'}",
        "",
        "Messages the passenger wrote (oldest first):",
        *[f"- {mask_pii(' '.join(q.split()))}" for q in questions],
    ])

def draft_messages(questions: list[str], target_lang: str, lang: str, flight: Optional[dict]) -> list[BaseMessage]:
    return [SystemMessage(content=STAFF_CARD_PROMPT),
            HumanMessage(content=build_card_input(questions, target_lang, lang, flight))]

def clean_lines(draft: StaffCardDraft) -> list[StaffCardLine]:
    lines = []

    for line in draft.lines:
        target, own = mask_pii(line.target.strip()), mask_pii(line.own.strip())

        if not target or not own:
            continue

        if mentions_money(target) or mentions_money(own):
            logger.warning(f"Staff card line with money removed: {target!r}")
            continue

        lines.append(StaffCardLine(target=target, own=own))

    return lines[:Config.STAFF_CARD_MAX_LINES]

def session_regulations(messages: list[BaseMessage], flight_date: Optional[date]) -> list[str]:
    """Regulation numbers from legal sources the tools really returned in this session."""
    numbers = []

    for meta in collect_tool_sources(messages).values():
        if meta.get("kind") != "legal":
            continue

        number = regulation_number(meta.get("title", ""), meta.get("url", ""))

        if number and number not in numbers:
            numbers.append(number)

    return applicable_regulations(numbers, flight_date)

def build_staff_card(draft: StaffCardDraft, messages: list[BaseMessage], target_lang: str,
                     flight_date: Optional[date]) -> StaffCardResponse:
    return StaffCardResponse(
        target_lang=target_lang,
        lines=clean_lines(draft),
        regulations=session_regulations(messages, flight_date),
    )
