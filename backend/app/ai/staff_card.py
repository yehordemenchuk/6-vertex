import json
from datetime import date
from typing import Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.ai.misc import read_txt
from app.ai.tools.retriever_tools import KB_SOURCES_BY_URL, normalize_url
from app.ai.verifier import collect_tool_sources
from app.config import Config
from app.logger import logger
from app.schemas import StaffCardDraft, StaffCardLine, StaffCardResponse
from app.utils.guard_util import mentions_money
from app.utils.law_util import applicable_regulations, law_urls, regulation_number
from app.utils.privacy_util import mask_pii

# "Show to staff" card: one model call without tools, built only from what the passenger wrote.
# The assistant's answers are not given to the model, so it cannot carry their claims into the card.
# Code checks the result: no money, no contact details, at most STAFF_CARD_MAX_LINES lines,
# and the regulations come from the receipts of the answer, not from the model.

STAFF_CARD_PROMPT = read_txt(Config.STAFF_CARD_PROMPT_PATH)

class Turn:
    """One passenger question and everything that followed it until the next question:
    the agent's tool calls, tool results (receipts), internal corrections and the answer."""

    def __init__(self, question: str):
        self.question = question
        self.messages: list[BaseMessage] = []

    def answer_args(self) -> dict:
        """Arguments of the last AskResponse call in this turn (the structured answer)."""
        for message in reversed(self.messages):
            if isinstance(message, AIMessage):
                for call in message.tool_calls or []:
                    if call.get("name") == "AskResponse":
                        return call.get("args") or {}

        return {}

    def asked_back(self) -> bool:
        """True if the answer asked the passenger for something (a flight date, a missing fact)."""
        args = self.answer_args()

        return bool(args.get("ask_for")) or str(args.get("answer", "")).rstrip().endswith("?")

def own_question(message: BaseMessage) -> Optional[str]:
    """The passenger's own words in a message, without the lines added by the system
    (current time, language, flight details, law line); None for system and correction messages."""
    if not isinstance(message, HumanMessage):
        return None

    kwargs = message.additional_kwargs or {}

    if kwargs.get("internal"):
        return None

    # The question is stored separately since the system lines were added; older sessions: the last block
    question = kwargs.get("question") or str(message.content).split("\n\n")[-1]

    return question.strip() or None

def split_turns(messages: list[BaseMessage]) -> list[Turn]:
    turns: list[Turn] = []

    for message in messages:
        question = own_question(message)

        if question is not None:
            turns.append(Turn(question))
        elif turns:
            turns[-1].messages.append(message)

    return turns

def same_question(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()

def select_turns(turns: list[Turn], question: Optional[str]) -> list[Turn]:
    """Without a question: the whole session. With a question: its turn (the latest one with this text),
    plus the passenger's next message if the answer asked them for something (a clarification such as
    the flight date). Other topics of the session are left out."""
    if not question:
        return turns

    for index in range(len(turns) - 1, -1, -1):
        if same_question(turns[index].question, question):
            selected = [turns[index]]

            if turns[index].asked_back() and index + 1 < len(turns):
                selected.append(turns[index + 1])

            return selected

    # The question is not in this session (yet): the card is built from its text alone, without receipts
    logger.warning("Staff card: question not found in the session, using its text only")

    return [Turn(question)]

def one_line(text: str) -> str:
    return mask_pii(" ".join(text.split()))

def build_card_input(questions: list[str], target_lang: str, lang: str, flight: Optional[dict],
                     focused: bool = False) -> str:
    """focused: the card is about questions[0]; the rest are the passenger's clarifications to it."""
    header = [
        f"Staff language: {target_lang}",
        f"Passenger language: {lang}",
        f"Flight details: {json.dumps(flight, ensure_ascii=False) if flight else 'none'}",
        "",
    ]

    if focused:
        return "\n".join([
            *header,
            "The passenger's question (the card is about this):",
            f"- {one_line(questions[0])}",
            *(["Clarifications the passenger added to it:", *[f"- {one_line(q)}" for q in questions[1:]]]
              if len(questions) > 1 else []),
        ])

    return "\n".join([
        *header,
        "Messages the passenger wrote (oldest first):",
        *[f"- {one_line(q)}" for q in questions],
    ])

def draft_messages(questions: list[str], target_lang: str, lang: str, flight: Optional[dict],
                   focused: bool = False) -> list[BaseMessage]:
    return [SystemMessage(content=STAFF_CARD_PROMPT),
            HumanMessage(content=build_card_input(questions, target_lang, lang, flight, focused))]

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

def turn_regulations(turns: list[Turn], flight_date: Optional[date]) -> list[str]:
    """Regulation numbers the answers to these turns cited, and only if they are receipts: a tool returned them
    in that turn, or the system's law line named them. A regulation the knowledge base merely returned along
    the way (not cited in the answer) is not on the card."""
    numbers = []

    for turn in turns:
        receipts = collect_tool_sources(turn.messages)

        for url in law_urls(flight_date):
            meta = KB_SOURCES_BY_URL.get(normalize_url(url))

            if meta:
                receipts.setdefault(normalize_url(url), meta)

        for source in turn.answer_args().get("sources") or []:
            meta = receipts.get(normalize_url(str(source.get("url", "")))) if isinstance(source, dict) else None

            if not meta or meta.get("kind") != "legal":
                continue

            number = regulation_number(meta.get("title", ""), meta.get("url", ""))

            if number and number not in numbers:
                numbers.append(number)

    return applicable_regulations(numbers, flight_date)

def build_staff_card(draft: StaffCardDraft, turns: list[Turn], target_lang: str,
                     flight_date: Optional[date]) -> StaffCardResponse:
    return StaffCardResponse(
        target_lang=target_lang,
        lines=clean_lines(draft),
        regulations=turn_regulations(turns, flight_date),
    )
