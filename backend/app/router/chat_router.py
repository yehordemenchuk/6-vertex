import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

from fastapi import APIRouter, Depends, HTTPException

from app.ai.chain import Chain
from app.config import Config
from app.logger import logger
from app.deps.ai import get_chain
from app.exception.agent_exceptions import AgentBusyError, AgentError, AgentTimeoutError, NothingToShowError
from app.schemas import (ChatQuestionRequest, MessageResponse, AskRequest, AskResponse, StaffCardRequest,
                         StaffCardResponse, TimelineRequest, TimelineResponse)

chat_router = APIRouter(prefix="/chat",tags=["Chat"])

ask_router = APIRouter(tags=["Ask"])

executor = ThreadPoolExecutor(max_workers=8)

def reject_community_session(session_uuid: str):
    # The community thread only holds passenger reports; the agent must never run in it
    if session_uuid == Config.COMMUNITY_SESSION_UUID:
        raise HTTPException(status_code=400, detail="This session id is reserved for passenger reports")

def run_with_timeout(func, *args):
    future = executor.submit(func, *args)

    # Errors are turned into HTTPException here (not in a global handler), so the response
    # still passes the CORS middleware and the frontend can read {"error": "..."}.
    try:
        return future.result(timeout=Config.ASK_TIMEOUT_SECONDS)
    except (FutureTimeoutError, AgentTimeoutError):
        raise HTTPException(status_code=504, detail="The assistant took too long to answer. Please try again.")
    except NothingToShowError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except AgentBusyError as e:
        logger.warning(f"Assistant busy: {e}")
        raise HTTPException(status_code=503, detail=str(e))
    except AgentError as e:
        logger.error(f"Agent error: {e}")
        raise HTTPException(status_code=502, detail=str(e))
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error while answering")
        raise HTTPException(status_code=500, detail="Internal server error")

@chat_router.post("/", response_model=AskResponse, response_model_exclude_none=True, status_code=200)
def get_chat_response(chat_question_request: ChatQuestionRequest,
                      chain: Chain = Depends(get_chain)):
    reject_community_session(chat_question_request.session_uuid)

    return run_with_timeout(chain.get_agent_response,
                            chat_question_request.question,
                            chat_question_request.session_uuid)

@chat_router.get("/{session_uuid}", response_model=list[MessageResponse],
                  status_code=200)
def get_messages_history(session_uuid: str, chain: Chain = Depends(get_chain)):
    reject_community_session(session_uuid)

    return chain.get_messages_for_session(session_uuid)

# Mandatory hackathon contract: POST /ask {question, lang, flight?}
@ask_router.post("/ask", response_model=AskResponse, response_model_exclude_none=True, status_code=200)
def ask(ask_request: AskRequest, chain: Chain = Depends(get_chain)):
    flight = ask_request.flight.model_dump(by_alias=True, exclude_none=True) if ask_request.flight else None

    session_uuid = ask_request.session_uuid or uuid.uuid4().hex[:20]

    reject_community_session(session_uuid)

    return run_with_timeout(chain.get_agent_response,
                            ask_request.question,
                            session_uuid,
                            ask_request.lang,
                            flight or None)

# Personal timeline for one flight: countdown, time at the gate, free time, what is open now, transport
@ask_router.post("/timeline", response_model=TimelineResponse, response_model_exclude_none=True, status_code=200)
def timeline(timeline_request: TimelineRequest, chain: Chain = Depends(get_chain)):
    flight = timeline_request.flight.model_dump(by_alias=True, exclude_none=True)

    if not flight.get("number", "").strip():
        raise HTTPException(status_code=422, detail="Invalid request: flight.number is required")

    return run_with_timeout(chain.get_timeline, flight, timeline_request.lang)

# "Show to staff" card from the passenger's messages in a session
@ask_router.post("/staff-card", response_model=StaffCardResponse, status_code=200)
def staff_card(card_request: StaffCardRequest, chain: Chain = Depends(get_chain)):
    reject_community_session(card_request.session_uuid)

    flight = card_request.flight.model_dump(by_alias=True, exclude_none=True) if card_request.flight else None

    return run_with_timeout(chain.get_staff_card, card_request.session_uuid, card_request.target_lang,
                            card_request.lang, flight or None, card_request.question)
