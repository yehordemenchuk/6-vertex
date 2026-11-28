import os

from dotenv import load_dotenv

load_dotenv()

class Config:
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./chat_memory.db")
    DATABASE_PATH = os.getenv("DATABASE_PATH", "./chat_memory.db")

    MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OPENAI_API_BASE = os.getenv(
        "OPENAI_API_BASE", "https://api.openai.com/v1"
    )

    TEMPERATURE = float(os.getenv("TEMPERATURE", "0.1"))
    # Empty value = do not send reasoning_effort (some OpenAI-compatible providers reject it)
    REASONING_EFFORT = os.getenv("REASONING_EFFORT", "low").strip() or None
    LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "40"))
    # Hard limit for one /ask request (spec: answer within 60 s)
    ASK_TIMEOUT_SECONDS = float(os.getenv("ASK_TIMEOUT_SECONDS", "55"))

    LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY")
    LANGCHAIN_PROJECT = os.getenv("LANGCHAIN_PROJECT")
    LANGCHAIN_ENDPOINT = os.getenv(
        "LANGCHAIN_ENDPOINT", "https://api.smith.langchain.com"
    )
    LANGCHAIN_TRACING_V2 = os.getenv("LANGCHAIN_TRACING_V2", "false")

    REST_ADDRESS = os.getenv("REST_ADDRESS", "http://localhost")
    EMBEDDINGS_MODEL_NAME = os.getenv("EMBEDDINGS_MODEL_NAME", "bge-m3")

    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
    # advanced = deeper search (2 Tavily credits per call instead of 1, a few seconds slower)
    TAVILY_SEARCH_DEPTH ="advanced"
    TAVILY_MAX_RESULTS = int("10")

    UUID = os.getenv("UUID", "123")

    # Shared checkpointer thread for passenger reports (queues, taxi sharing, ...)
    COMMUNITY_SESSION_UUID = os.getenv("COMMUNITY_SESSION_UUID", "123")
    # The agent only sees recent reports: queues and rides get outdated fast
    COMMUNITY_MAX_AGE_HOURS = int(os.getenv("COMMUNITY_MAX_AGE_HOURS", "24"))
    COMMUNITY_MAX_POSTS = int(os.getenv("COMMUNITY_MAX_POSTS", "50"))

    SYSTEM_PROMPT_PATH = os.path.join("prompt", "system_prompt.txt")

    GUARD_PATTERNS_PATH = os.path.join("prompt", "guard_patterns.txt")

    SOURCES_HEADERS_PATH = os.path.join("prompt", "sources_headers.txt")
