from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.persist.database import get_db
from app.persist.models import ChatSession
from app.schemas import ChatSessionResponse, ChatSessionRequest

session_router = APIRouter(prefix="/session",tags=["Chat"])

@session_router.post("/", response_model=ChatSessionResponse, status_code=201)
def create_session(chat_request: ChatSessionRequest, db: Session = Depends(get_db)):
    session = ChatSession(**chat_request.model_dump())

    db.add(session)

    db.commit()

    db.refresh(session)

    return session

@session_router.get("/{user_id}", response_model=List[ChatSessionResponse], status_code=200)
def get_sessions_by_user_id(user_id: int, db: Session = Depends(get_db)):
    return db.query(ChatSession).filter(ChatSession.user_id == user_id).all()

@session_router.delete("/{session_uuid}", status_code=204)
def delete_session(session_uuid: str, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.session_uuid == session_uuid).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    db.delete(session)
