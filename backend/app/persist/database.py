from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import Config

class Base(DeclarativeBase):
    pass

engine = create_engine(Config.DATABASE_URL,
                       connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()

def migrate_chat_sessions():
    """Old schema linked sessions to the removed users table (user_id int).
    Those rows cannot be mapped to a user_uuid, so the old table is dropped and recreated by create_all."""
    inspector = inspect(engine)

    if not inspector.has_table("chat_sessions"):
        return

    columns = {column["name"] for column in inspector.get_columns("chat_sessions")}

    if "user_uuid" not in columns:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE chat_sessions"))
