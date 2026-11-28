import json
import uuid

from fastapi import APIRouter, Depends

from app.ai.chain import Chain
from app.deps.ai import get_chain
from app.schemas import ChatQuestionRequest, MessageResponse, AskRequest, AskResponse

chat_router = APIRouter(prefix="/chat",tags=["Chat"])

ask_router = APIRouter(tags=["Ask"])

@chat_router.post("/", response_model=AskResponse, status_code=200)
def get_chat_response(chat_question_request: ChatQuestionRequest,
                      chain: Chain = Depends(get_chain)):
    return chain.get_agent_response(chat_question_request.question,
                                    chat_question_request.session_uuid)

@chat_router.get("/{session_uuid}", response_model=list[MessageResponse],
                  status_code=200)
def get_messages_history(session_uuid: str, chain: Chain = Depends(get_chain)):
    return chain.get_messages_for_session(session_uuid)

# Mandatory hackathon contract: POST /ask {question, lang, flight?}
@ask_router.post("/ask", response_model=AskResponse, status_code=200)
def ask(ask_request: AskRequest, chain: Chain = Depends(get_chain)):
    message = ask_request.question

    if ask_request.flight:
        message += f"\n\nFlight details provided by the passenger: {json.dumps(ask_request.flight, ensure_ascii=False)}"

    session_uuid = ask_request.session_uuid or uuid.uuid4().hex

    return chain.get_agent_response(message, session_uuid)
