from sqlalchemy import Column, Integer, String
from app.persist.database import Base

class ChatSession(Base):
    __tablename__ = 'chat_sessions'

    id: int = Column(Integer, primary_key=True, index=True)

    session_uuid: str = Column(String, index=True, nullable=False)

    user_id: int = Column(Integer, index=True, nullable=False)

class User(Base):
    __tablename__ = 'users'

    id: int = Column(Integer, primary_key=True, index=True)

    name: str = Column(String, index=True, nullable=False)

    surname: str = Column(String, index=True, nullable=False)

    email: str = Column(String, index=True, nullable=False)

    age: int = Column(Integer, index=True, nullable=False)

    hash_password: str = Column(String, index=True, nullable=False)