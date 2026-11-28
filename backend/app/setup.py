from contextlib import asynccontextmanager
from langgraph.checkpoint.sqlite import SqliteSaver
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ai.chain import Chain
from app.exception.agent_exceptions import AgentBusyError, AgentError, AgentTimeoutError, NothingToShowError
from app.logger import logger
from app.ai.misc import setup_tracer
from app.config import Config
from app.persist.database import Base, engine, migrate_chat_sessions
from app.router.chat_router import chat_router, ask_router
from app.router.community_router import community_router
from app.router.session_router import session_router
from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    with SqliteSaver.from_conn_string(Config.DATABASE_PATH) as checkpointer:
        app.state.chain = Chain(checkpointer)

        yield


# Spec: every failure is a non-2xx response with {"error": "..."}
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)

async def validation_exception_handler(request: Request, exc: RequestValidationError):
    details = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
    return JSONResponse({"error": f"Invalid request: {details}"}, status_code=422)

async def agent_exception_handler(request: Request, exc: AgentError):
    logger.error(f"Agent error: {exc}")
    return JSONResponse({"error": str(exc)}, status_code=502)

async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error")
    return JSONResponse({"error": "Internal server error"}, status_code=500)

async def agent_busy_exception_handler(request: Request, exc: AgentBusyError):
    logger.warning(f"Assistant busy: {exc}")
    return JSONResponse({"error": str(exc)}, status_code=503)

async def agent_timeout_exception_handler(request: Request, exc: AgentTimeoutError):
    return JSONResponse({"error": str(exc)}, status_code=504)

async def nothing_to_show_exception_handler(request: Request, exc: NothingToShowError):
    return JSONResponse({"error": str(exc)}, status_code=422)

def build_app(title: str):
    migrate_chat_sessions()

    Base.metadata.create_all(bind=engine)

    setup_tracer()

    app = FastAPI(title=title, lifespan=lifespan)

    app.include_router(chat_router)
    app.include_router(ask_router)
    app.include_router(session_router)
    app.include_router(community_router)

    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(AgentError, agent_exception_handler)
    app.add_exception_handler(AgentBusyError, agent_busy_exception_handler)
    app.add_exception_handler(AgentTimeoutError, agent_timeout_exception_handler)
    app.add_exception_handler(NothingToShowError, nothing_to_show_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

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
