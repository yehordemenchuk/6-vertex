import re

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver

from app.ai.misc import read_txt
from app.ai.tools import search_in_internet, get_current_time
from app.ai.tools.mail_tools import send_email
from app.ai.tools.retriever_tools import retriever_tool
from app.config import Config
from app.logger import logger
from app.schemas import MessageResponse, AskResponse

SYSTEM_PROMPT = read_txt(Config.SYSTEM_PROMPT_PATH)

DEFAULT_FALLBACK_CONTACT = "Airport information desk or your airline"

def read_lines(file_path: str) -> list[str]:
    lines = [line.strip() for line in read_txt(file_path).splitlines()]

    return [line for line in lines if line and not line.startswith("#")]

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

tools = [
    get_current_time,
    search_in_internet,
    retriever_tool,
    send_email
]

llm = ChatOpenAI(
    name=Config.MODEL_NAME,
    api_key=Config.OPENAI_API_KEY,
    base_url=Config.OPENAI_API_BASE,
    temperature=0.1,
)

class Chain:
    def __init__(self, checkpointer: SqliteSaver):
        self.agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            checkpointer=checkpointer,
            response_format=ToolStrategy(AskResponse),
        )

    def get_agent_response(self, message: str, session_uuid: str) -> AskResponse:
        result = self.agent.invoke({
                "messages": [
                    {"role": "user", "content": message}
                ]
            },
            config={
                "configurable": {
                    "thread_id": session_uuid
                }
            }
        )

        response = result.get("structured_response")

        if response is None:
            logger.warning("No structured response, falling back to unknown")

            response = AskResponse(answer=result["messages"][-1].content or "", status="unknown", lang="en")

        return self.verify(response, message, result["messages"])

    @staticmethod
    def verify(response: AskResponse, question: str, messages: list) -> AskResponse:
        # Receipts are checked in code, not only by the prompt:
        # a source is kept only if its URL was returned by a tool in this session.
        tool_output = "\n".join(str(m.content) for m in messages if isinstance(m, ToolMessage))

        verified = []

        for source in response.sources:
            if source.url.startswith("http") and source.url in tool_output:
                verified.append(source)
            else:
                logger.warning(f"Dropped unverified source: {source.url}")

        response.sources = verified

        response.answer = SOURCES_BLOCK.sub("", response.answer).strip()

        kept_ids = {s.id for s in verified}

        response.answer = re.sub(
            r"\s?\[(\d+)\]",
            lambda m: m.group(0) if m.group(1) in kept_ids else "",
            response.answer,
        )

        if response.status == "answered" and not verified:
            response.status = "unknown"

        if response.status in ("unknown", "conflict") and not response.fallback_contact:
            response.fallback_contact = DEFAULT_FALLBACK_CONTACT

        if response.guard is None and any(p.search(question) for p in GUARD_PATTERNS):
            response.guard = "manipulation_pattern_detected"

        return response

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
