import json
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import openai
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.ai.misc import read_txt
from app.ai.models_integration import AutoToolChoiceChatOpenAI
from app.ai.tools import search_in_internet, get_current_time
from app.ai.tools.community_tools import build_community_tool
from app.ai.staff_card import build_staff_card, draft_messages, select_turns, split_turns
from app.ai.timeline import build_timeline
from app.ai.tools.retriever_tools import retriever_tool
from app.ai.tools.weather_tools import airport_weather
from app.ai.verifier import OUT_OF_SCOPE, verify_response
from app.config import Config
from app.exception.agent_exceptions import AgentBusyError, AgentError, AgentTimeoutError, NothingToShowError
from app.logger import logger
from app.schemas import (MessageResponse, AskResponse, StaffCardDraft, StaffCardResponse, TimelineFacts,
                         TimelineResponse)
from app.utils.guard_util import contains_code, refusal_leaks, strip_code, strip_refusal_leaks
from app.utils.language_util import (best_guess_language, detect_answer_language, detect_language, has_words,
                                     language_allowed, plausible_languages)
from app.utils.law_util import applicable_law_line, parse_flight_date
from app.utils.privacy_util import mask_pii

SYSTEM_PROMPT = read_txt(Config.SYSTEM_PROMPT_PATH)

# Timeline mode: the same rules plus the timeline task (prompt/timeline_prompt.txt)
TIMELINE_PROMPT = SYSTEM_PROMPT + "\n\n---\n\n" + read_txt(Config.TIMELINE_PROMPT_PATH)

tools = [
    get_current_time,
    search_in_internet,
    retriever_tool,
    airport_weather,
]

llm_kwargs = dict(
    model=Config.MODEL_NAME,
    api_key=Config.OPENAI_API_KEY,
    base_url=Config.OPENAI_API_BASE,
    temperature=Config.TEMPERATURE,
    timeout=Config.LLM_TIMEOUT_SECONDS,
    max_retries=1,
)

if Config.REASONING_EFFORT:
    llm_kwargs["reasoning_effort"] = Config.REASONING_EFFORT

if Config.LLM_SEED is not None:
    llm_kwargs["seed"] = Config.LLM_SEED

llm = AutoToolChoiceChatOpenAI(**llm_kwargs)

# "Show to staff" card: deterministic and short, one call without tools
staff_card_llm = AutoToolChoiceChatOpenAI(**{**llm_kwargs, "temperature": 0,
                                             "timeout": Config.STAFF_CARD_TIMEOUT_SECONDS})

# Sent once in the same session if the model answered with plain text instead of the AskResponse tool
FINALIZE_MESSAGE = "Return your final answer now by calling the AskResponse tool. Do not answer with plain text."

# Corrections sent once in the same session when the checks after the answer fail.
# They are instructions to the model, not passenger-facing texts: the model writes the new answer itself.
OUT_OF_SCOPE_MESSAGE = (
    "Your last answer contains program code. Writing, explaining or fixing code is outside your scope "
    "(system prompt, section 1a). Return a new answer via the AskResponse tool: refuse briefly, say what you "
    "can help with, status refused, guard out_of_scope, no sources, no code."
)

REFUSAL_LEAK_MESSAGE = (
    "Your refusal also gives the answer to the request you refused (in brackets, after 'for what it's worth', "
    "or similar). Return the refusal again via the AskResponse tool without any part of that answer "
    "(system prompt, section 1a)."
)

LANGUAGE_MESSAGE = (
    "Your last answer is in language '{found}', but it must be in '{target}' (system prompt, section 1). "
    "Return the same answer, with the same facts, citations, sources and status, written in '{target}', "
    "via the AskResponse tool."
)

TIMELINE_TASK = "Collect the timeline facts for this flight and return them by calling the TimelineFacts tool."

TIMELINE_FINALIZE = "Return the timeline facts now by calling the TimelineFacts tool. Do not answer with plain text."

# One more pass when the departure was not confirmed (see Chain.get_timeline)
TIMELINE_RETRY = ("The departure time could not be confirmed from your facts. Check the three causes and fix them: "
                  "1) airport_timezone must be the departure airport's IANA time zone (for example Europe/Bratislava); "
                  "2) the departure time must come from the departure airport's official departures or flight schedule page "
                  "(search it by the airport's name and the flight number), never from a flight tracker or travel agency; "
                  "3) departure_source_id must be the id of that source. Then call the TimelineFacts tool again.")
# A retry is started only if this much time is left before the request timeout
TIMELINE_RETRY_SECONDS = 25

# Provider errors after which the request can simply be repeated: answered with 503
PROVIDER_UNAVAILABLE = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)

# Minimum confidence of the interface language in the question for it to be passed to the model as a hint
HINT_PLAUSIBLE_MIN = 0.02

# When the question's language is unknown, an answer is rewritten only if its language is not even remotely
# possible for the question (a Romanian answer to "Write a poem about autumn.")
ANSWER_PLAUSIBLE_MIN = 0.005

# Marks correction messages: they are kept in the session for the model but hidden from the chat history
INTERNAL = {"internal": True}

def current_time_line() -> str:
    """Current time in UTC, set by code for every request. UTC because the assistant serves any airport:
    the model converts it to the local time of the airport the passenger is at."""
    return f"Current time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC"

def parse_draft_text(raw) -> Optional[StaffCardDraft]:
    """tool_choice is "auto", so the model may return the card as JSON text instead of a tool call."""
    text = str(getattr(raw, "content", "") or "").strip()

    start, end = text.find("{"), text.rfind("}")

    if start < 0 or end <= start:
        return None

    try:
        return StaffCardDraft.model_validate_json(text[start:end + 1])
    except ValueError:
        return None

class Chain:
    def __init__(self, checkpointer: SqliteSaver):
        # Serializes writes to the shared community thread (read-modify-write of one checkpoint)
        self.community_lock = threading.Lock()

        # The provider limits parallel requests: one slot per running agent call
        self.llm_slots = threading.BoundedSemaphore(Config.LLM_MAX_PARALLEL)

        self.agent = create_agent(
            model=llm,
            tools=tools + [build_community_tool(self.get_community_posts)],
            system_prompt=SYSTEM_PROMPT,
            checkpointer=checkpointer,
            response_format=ToolStrategy(AskResponse),
        )

        # Stateless: a timeline is built from scratch for every request, so no checkpointer
        self.timeline_agent = create_agent(
            model=llm,
            tools=tools + [build_community_tool(self.get_community_posts)],
            system_prompt=TIMELINE_PROMPT,
            response_format=ToolStrategy(TimelineFacts),
        )

    def limited(self, run):
        """Runs one agent call in a free model slot; 503 (AgentBusyError) if none frees up in time
        or the provider is unavailable."""
        if not self.llm_slots.acquire(timeout=Config.LLM_QUEUE_SECONDS):
            raise AgentBusyError("The assistant is busy right now. Please try again in a moment.")

        try:
            return run()
        except openai.APITimeoutError as e:
            logger.error(f"Model timeout: {e!r}")
            raise AgentTimeoutError("The assistant took too long to answer. Please try again.") from e
        except PROVIDER_UNAVAILABLE as e:
            logger.error(f"Model provider unavailable: {e!r}")
            raise AgentBusyError("The AI service is unavailable right now. Please try again in a moment.") from e
        finally:
            self.llm_slots.release()

    @staticmethod
    def build_message(question: str, lang: Optional[str], flight: Optional[dict],
                      answer_lang: Optional[str] = None) -> str:
        parts = [current_time_line()]

        if answer_lang:
            # Detected from the question in code (app/utils/language_util.py): wins over the app language and the history
            parts.append(f"Answer in language: {answer_lang}")
        elif lang:
            # Only a hint for questions too short to detect (system prompt, section 1)
            parts.append(f"Interface language: {lang}")

        if flight:
            parts.append(f"Flight details provided by the passenger: {json.dumps(flight, ensure_ascii=False)}")

        parts.append(applicable_law_line(parse_flight_date(flight.get("date")) if flight else None))

        parts.append(question)

        return "\n\n".join(parts)

    def invoke_agent(self, content: str, session_uuid: str, internal: bool = False,
                     question: Optional[str] = None) -> dict:
        # The passenger's own words are kept apart from the system lines: chat history and the staff card use them
        kwargs = INTERNAL if internal else ({"question": question} if question else {})

        return self.limited(lambda: self.agent.invoke({
                "messages": [
                    HumanMessage(content=content, additional_kwargs=kwargs)
                ]
            },
            config={
                "configurable": {
                    "thread_id": session_uuid
                },
                "recursion_limit": 20,
            }
        ))

    def run_agent(self, content: str, session_uuid: str, internal: bool = False,
                  question: Optional[str] = None) -> dict:
        result = self.invoke_agent(content, session_uuid, internal, question)

        if result.get("structured_response") is None:
            # tool_choice is "auto", so the model may finish with plain text: ask once more in the same session
            logger.warning("No structured answer, asking the model to return it via the AskResponse tool")

            result = self.invoke_agent(FINALIZE_MESSAGE, session_uuid, internal=True)

        if result.get("structured_response") is None:
            raise AgentError("The assistant did not return a structured answer")

        return result

    def get_agent_response(self, question: str, session_uuid: str,
                           lang: Optional[str] = None, flight: Optional[dict] = None) -> AskResponse:
        question_lang = detect_language(question, lang)

        def answer(content: str, internal: bool = False) -> AskResponse:
            result = self.run_agent(content, session_uuid, internal, None if internal else question)

            return verify_response(result["structured_response"], question, result["messages"],
                                   lang, flight, question_lang)

        # The interface language is a hint only for questions it could be in. "Write a poem about autumn."
        # with an sk interface: the language is uncertain, but clearly not Slovak, so the model is not told "sk"
        # and answers in the language of the question itself.
        # A question without letters (only a flight number) can be in any language: then the hint is passed.
        hint = lang if lang and (question_lang or not has_words(question)
                                 or lang in plausible_languages(question, HINT_PLAUSIBLE_MIN)) else None

        response = answer(self.build_message(question, hint, flight, question_lang))

        # 1. Scope: an answer with program code is out of the assistant's domain
        if contains_code(response.answer):
            logger.warning("Answer contains program code, asking the model to refuse it as out of scope")

            response = answer(OUT_OF_SCOPE_MESSAGE, internal=True)

        if contains_code(response.answer):
            logger.error("Answer still contains program code, code removed")

            response.answer = strip_code(response.answer)
            response.status = "refused"
            response.guard = OUT_OF_SCOPE
            response.sources = []

        # 2. A refusal must not give the refused answer anyway ("(For what it's worth, 15 x 17 = 255.)")
        if response.status == "refused" and refusal_leaks(response.answer):
            logger.warning("Refusal leaks the refused answer, asking the model for a clean refusal")

            response = answer(REFUSAL_LEAK_MESSAGE, internal=True)

        if response.status == "refused" and refusal_leaks(response.answer):
            logger.error("Refusal still leaks the refused answer, leaking parts removed")

            response.answer = strip_refusal_leaks(response.answer)

        # 3. Language: the answer must be in the language of the question or in the requested language
        #    (only if the requested language was passed to the model as plausible for this question).
        #    If the question's language could not be decided, every language it plausibly is in counts too.
        allowed = ((question_lang, hint) if question_lang
                   else (hint, *plausible_languages(question, ANSWER_PLAUSIBLE_MIN)))
        found = detect_answer_language(response.answer, question_lang or lang)

        if not language_allowed(found, allowed):
            target = question_lang or hint or best_guess_language(question) or lang

            logger.warning(f"Answer in '{found}', expected one of {[l for l in allowed if l]}: asking for '{target}'")

            response = answer(LANGUAGE_MESSAGE.format(found=found, target=target), internal=True)
            found = detect_answer_language(response.answer, question_lang or lang)

            if not language_allowed(found, allowed):
                logger.error(f"Answer still in '{found}' after the language correction")

        if found and language_allowed(found, allowed):
            response.lang = found

        return response

    def get_timeline(self, flight: dict, lang: str) -> TimelineResponse:
        content = "\n\n".join([
            current_time_line(),
            f"Answer in language: {lang}",
            f"Flight details provided by the passenger: {json.dumps(flight, ensure_ascii=False)}",
            TIMELINE_TASK,
        ])

        config = {"recursion_limit": 30}
        started = time.monotonic()

        result = self.limited(lambda: self.timeline_agent.invoke(
            {"messages": [HumanMessage(content=content)]}, config=config))

        if result.get("structured_response") is None:
            logger.warning("No structured timeline, asking the model to return it via the TimelineFacts tool")

            result = self.limited(lambda: self.timeline_agent.invoke(
                {"messages": result["messages"] + [HumanMessage(content=TIMELINE_FINALIZE)]}, config=config))

        facts = result.get("structured_response")

        if facts is None:
            raise AgentError("The assistant did not return the timeline")

        response = build_timeline(facts, result["messages"], lang, flight)

        # The first pass often misses the departure (time zone left empty, or the time only found on a
        # blocked tracker): one more pass in the same conversation, if the request time allows it.
        # Same receipt checks; the better of the two results is returned.
        elapsed = time.monotonic() - started
        missing = response.status != "answered"

        if missing and elapsed < Config.ASK_TIMEOUT_SECONDS - TIMELINE_RETRY_SECONDS:
            logger.info(f"Timeline {flight.get('number')}: departure not confirmed after {elapsed:.0f}s, retrying once")

            retry = self.limited(lambda: self.timeline_agent.invoke(
                {"messages": result["messages"] + [HumanMessage(content=TIMELINE_RETRY)]}, config=config))

            retry_facts = retry.get("structured_response")

            if retry_facts is not None:
                second = build_timeline(retry_facts, retry["messages"], lang, flight)

                if second.status == "answered":
                    return second

        return response

    def get_staff_card(self, session_uuid: str, target_lang: str, lang: str,
                       flight: Optional[dict] = None, question: Optional[str] = None) -> StaffCardResponse:
        messages = self.agent.get_state({"configurable": {"thread_id": session_uuid}}).values.get("messages", [])

        turns = split_turns(messages)

        if not turns and not question:
            raise NothingToShowError("No passenger messages in this session")

        # With a question: only that question and its clarifications, not other topics of the session
        turns = select_turns(turns, question)
        questions = [turn.question for turn in turns]

        model = staff_card_llm.with_structured_output(StaffCardDraft, method="function_calling", include_raw=True)

        result = self.limited(lambda: model.invoke(draft_messages(questions, target_lang, lang, flight,
                                                                  focused=bool(question))))

        draft = result.get("parsed") or parse_draft_text(result.get("raw"))

        if draft is None:
            raise AgentError(f"The assistant did not return the card: {result.get('parsing_error')}")

        card = build_staff_card(draft, turns, target_lang, parse_flight_date(flight.get("date")) if flight else None)

        if not card.lines:
            raise NothingToShowError("Nothing to put on the card")

        return card

    @staticmethod
    def community_config() -> dict:
        return {"configurable": {"thread_id": Config.COMMUNITY_SESSION_UUID}}

    def add_community_post(self, text: str, airport: str, user_uuid: Optional[str] = None) -> dict:
        """Appends a passenger report to the shared community thread without calling the model.
        Contact details are masked and the text is kept on one line before saving."""
        text = mask_pii(" ".join(text.split()))

        posted_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        message = HumanMessage(
            content=text,
            additional_kwargs={"airport": airport, "posted_at": posted_at, "user_uuid": user_uuid},
        )

        with self.community_lock:
            self.agent.update_state(self.community_config(), {"messages": [message]})

        return {"text": text, "airport": airport, "posted_at": posted_at}

    def get_community_posts(self, airport: Optional[str] = None, max_age_hours: Optional[float] = None,
                            limit: Optional[int] = None) -> list[dict]:
        """Community posts, newest first. user_uuid is never returned."""
        messages = self.agent.get_state(self.community_config()).values.get("messages", [])

        since = datetime.now(timezone.utc) - timedelta(hours=max_age_hours) if max_age_hours else None

        posts = []

        for message in reversed(messages):
            meta = message.additional_kwargs or {}

            if airport and meta.get("airport") != airport:
                continue

            if since and datetime.fromisoformat(meta.get("posted_at")) < since:
                continue

            # Masked again on read: posts saved before masking existed are covered too
            text = mask_pii(" ".join(str(message.content).split()))

            posts.append({"text": text, "airport": meta.get("airport"), "posted_at": meta.get("posted_at")})

            if limit and len(posts) >= limit:
                break

        return posts

    def get_messages_for_session(self, session_uuid: str) -> list[MessageResponse]:
        config = {
            "configurable": {
                "thread_id": session_uuid
            }
        }

        state = self.agent.get_state(config)

        messages = state.values.get("messages", [])

        history = []

        for message in messages:
            kwargs = message.additional_kwargs or {}

            # Correction messages (INTERNAL) are for the model only
            if not message.content or kwargs.get("internal"):
                continue

            history.append(MessageResponse(
                # The passenger's own question, without the system lines (time, language, law)
                content=kwargs.get("question") or message.content,
                type=message.type,
                session_uuid=session_uuid)
            )

        return history
