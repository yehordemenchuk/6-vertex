import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Optional

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.ai.misc import read_txt
from app.ai.models_integration import AutoToolChoiceChatOpenAI
from app.ai.tools import search_in_internet, get_current_time
from app.ai.tools.community_tools import build_community_tool
from app.ai.tools.retriever_tools import retriever_tool
from app.ai.verifier import verify_response
from app.config import Config
from app.exception.agent_exceptions import AgentError
from app.logger import logger
from app.schemas import MessageResponse, AskResponse
from app.utils.language_util import detect_language
from app.utils.law_util import applicable_law_line, parse_flight_date
from app.utils.privacy_util import mask_pii

SYSTEM_PROMPT = read_txt(Config.SYSTEM_PROMPT_PATH)

tools = [
    get_current_time,
    search_in_internet,
    retriever_tool,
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

llm = AutoToolChoiceChatOpenAI(**llm_kwargs)

# Sent once in the same session if the model answered with plain text instead of the AskResponse tool
FINALIZE_MESSAGE = "Return your final answer now by calling the AskResponse tool. Do not answer with plain text."

def current_time_line() -> str:
    """Current time in UTC, set by code for every request. UTC because the assistant serves any airport:
    the model converts it to the local time of the airport the passenger is at."""
    return f"Current time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC"

class Chain:
    def __init__(self, checkpointer: SqliteSaver):
        # Serializes writes to the shared community thread (read-modify-write of one checkpoint)
        self.community_lock = threading.Lock()

        self.agent = create_agent(
            model=llm,
            tools=tools + [build_community_tool(self.get_community_posts)],
            system_prompt=SYSTEM_PROMPT,
            checkpointer=checkpointer,
            response_format=ToolStrategy(AskResponse),
        )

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

    def invoke_agent(self, content: str, session_uuid: str) -> dict:
        return self.agent.invoke({
                "messages": [
                    {"role": "user", "content": content}
                ]
            },
            config={
                "configurable": {
                    "thread_id": session_uuid
                },
                "recursion_limit": 20,
            }
        )

    def get_agent_response(self, question: str, session_uuid: str,
                           lang: Optional[str] = None, flight: Optional[dict] = None) -> AskResponse:
        answer_lang = detect_language(question)

        result = self.invoke_agent(self.build_message(question, lang, flight, answer_lang), session_uuid)

        response = result.get("structured_response")

        if response is None:
            # tool_choice is "auto", so the model may finish with plain text: ask once more in the same session
            logger.warning("No structured answer, asking the model to return it via the AskResponse tool")

            result = self.invoke_agent(FINALIZE_MESSAGE, session_uuid)

            response = result.get("structured_response")

        if response is None:
            raise AgentError("The assistant did not return a structured answer")

        return verify_response(response, question, result["messages"], lang, flight, answer_lang)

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

    def get_community_posts(self, airport: Optional[str] = None, max_age_hours: Optional[int] = None,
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
            if not message.content:
                continue

            history.append(MessageResponse(
                content=message.content,
                type=message.type,
                session_uuid=session_uuid)
            )

        return history
