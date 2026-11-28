import json
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langgraph.checkpoint.sqlite import SqliteSaver

from app.ai.misc import read_txt
from app.ai.models_integration import AutoToolChoiceChatOpenAI
from app.ai.tools import search_in_internet, get_current_time
from app.ai.tools.retriever_tools import retriever_tool
from app.ai.verifier import verify_response
from app.config import Config
from app.exception.agent_exceptions import AgentError
from app.logger import logger
from app.schemas import MessageResponse, AskResponse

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
    """Current time set by code for every request, so the model never depends on remembering get_current_time."""
    try:
        now = datetime.now(ZoneInfo(Config.AIRPORT_TIMEZONE))
        zone = Config.AIRPORT_TIMEZONE
    except ZoneInfoNotFoundError:
        logger.warning(f"Time zone {Config.AIRPORT_TIMEZONE} not found (install tzdata), using server local time")
        now = datetime.now().astimezone()
        zone = f"UTC{now.strftime('%z')}"

    return f"Current time: {now.strftime('%Y-%m-%d %H:%M')} ({zone})"

class Chain:
    def __init__(self, checkpointer: SqliteSaver):
        self.agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            checkpointer=checkpointer,
            response_format=ToolStrategy(AskResponse),
        )

    @staticmethod
    def build_message(question: str, lang: Optional[str], flight: Optional[dict]) -> str:
        parts = [current_time_line()]

        if lang:
            parts.append(f"Answer in language: {lang}")

        if flight:
            parts.append(f"Flight details provided by the passenger: {json.dumps(flight, ensure_ascii=False)}")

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
        result = self.invoke_agent(self.build_message(question, lang, flight), session_uuid)

        response = result.get("structured_response")

        if response is None:
            # tool_choice is "auto", so the model may finish with plain text: ask once more in the same session
            logger.warning("No structured answer, asking the model to return it via the AskResponse tool")

            result = self.invoke_agent(FINALIZE_MESSAGE, session_uuid)

            response = result.get("structured_response")

        if response is None:
            raise AgentError("The assistant did not return a structured answer")

        return verify_response(response, question, result["messages"], lang, flight)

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
