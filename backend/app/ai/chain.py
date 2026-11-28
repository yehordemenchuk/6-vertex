from typing import List

from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain.agents import create_agent

from app.ai.misc import read_txt
from app.ai.tools import search_in_internet
from app.ai.tools.mail_tools import send_email
from app.ai.tools.retriever_tools import retriever_tool
from app.config import Config
from app.schemas import MessageResponse

SYSTEM_PROMPT = read_txt(Config.SYSTEM_PROMPT_PATH)

tools = [
    search_in_internet,
    retriever_tool,
    send_email
]

llm = ChatOpenAI(
    name=Config.MODEL_NAME,
    api_key=Config.OPENAI_API_KEY,
    base_url=Config.OPENAI_API_BASE,
    temperature=0.7,
)

class Chain:
    def __init__(self, checkpointer: SqliteSaver):
        self.agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            checkpointer=checkpointer
        )

    def get_agent_response(self, message: str, session_uuid: str) -> str:
        result = self.agent.invoke( {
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

        return result['messages'][-1].content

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