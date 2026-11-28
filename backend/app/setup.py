from apscheduler.schedulers.asyncio import AsyncIOScheduler
from contextlib import asynccontextmanager
from langgraph.checkpoint.sqlite import SqliteSaver
from fastapi import FastAPI

from app.ai.chain import Chain
from app.ai.misc import setup_tracer
from app.config import Config
from app.exception.handlers import user_login_failed_exception_handler, user_not_found_exception_handler
from app.exception.user_exceptions import LoginFailedException, UserNotFoundException
from app.jobs import send_fashion_updates_job
from app.persist.database import Base, engine
from app.router.chat_router import chat_router, ask_router
from app.router.session_router import session_router
from app.router.user_router import user_router
from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = AsyncIOScheduler()

    with SqliteSaver.from_conn_string(Config.DATABASE_PATH) as checkpointer:
        app.state.chain = Chain(checkpointer)

        scheduler.add_job(
            send_fashion_updates_job,
            trigger="interval",
            minutes=2,
            kwargs={'state': app.state},
        )

        scheduler.start()

        try:
            yield
        finally:
            scheduler.shutdown(wait=False)


def build_app(title: str):
    Base.metadata.create_all(bind=engine)

    setup_tracer()

    app = FastAPI(title=title, lifespan=lifespan)

    app.include_router(chat_router)
    app.include_router(ask_router)
    app.include_router(session_router)
    app.include_router(user_router)

    app.add_exception_handler(LoginFailedException, user_login_failed_exception_handler)
    app.add_exception_handler(UserNotFoundException, user_not_found_exception_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    return app
