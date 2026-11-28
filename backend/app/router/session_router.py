from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import Config
from app.persist.database import get_db
from app.persist.models import ChatSession
from app.schemas import ChatSessionResponse, ChatSessionRequest

session_router = APIRouter(prefix="/session",tags=["Chat"])

@session_router.post("/", response_model=ChatSessionResponse, status_code=201)
def create_session(chat_request: ChatSessionRequest, db: Session = Depends(get_db)):
    if chat_request.session_uuid == Config.COMMUNITY_SESSION_UUID:
        raise HTTPException(status_code=400, detail="This session id is reserved for passenger reports")

    session = db.query(ChatSession).filter(ChatSession.session_uuid == chat_request.session_uuid).first()

    if session:
        # Idempotent for the owner: the frontend may register the same tab twice
        if session.user_uuid != chat_request.user_uuid:
            raise HTTPException(status_code=409, detail="Session belongs to another user")

        return session

    session = ChatSession(**chat_request.model_dump())

    db.add(session)

    db.commit()

    db.refresh(session)

    return session

@session_router.get("/{user_uuid}", response_model=List[ChatSessionResponse], status_code=200)
def get_sessions_by_user_uuid(user_uuid: str, db: Session = Depends(get_db)):
    return (db.query(ChatSession)
            .filter(ChatSession.user_uuid == user_uuid)
            .order_by(ChatSession.id.desc())
            .all())

@session_router.delete("/{user_uuid}/{session_uuid}", status_code=204)
def delete_session(user_uuid: str, session_uuid: str, db: Session = Depends(get_db)):
    session = (db.query(ChatSession)
               .filter(ChatSession.session_uuid == session_uuid, ChatSession.user_uuid == user_uuid)
               .first())

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    db.delete(session)

    db.commit()
