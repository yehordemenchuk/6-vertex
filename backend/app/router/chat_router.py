from fastapi import APIRouter, Depends

from app.ai.chain import Chain
from app.deps.ai import get_chain
from app.schemas import ChatQuestionRequest, MessageResponse

chat_router = APIRouter(prefix="/chat",tags=["Chat"])

@chat_router.post("/", status_code=200)
def get_chat_response(chat_question_request: ChatQuestionRequest,
                      chain: Chain = Depends(get_chain)):
    return {"answer": chain.get_agent_response(chat_question_request.question,
                                               chat_question_request.session_uuid)}

@chat_router.get("/{session_uuid}", response_model=list[MessageResponse],
                  status_code=200)
def get_messages_history(session_uuid: str, chain: Chain = Depends(get_chain)):
    return chain.get_messages_for_session(session_uuid)