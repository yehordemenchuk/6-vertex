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

    TEMPERATURE = float(os.getenv("TEMPERATURE", "0.05"))
    # Empty value = do not send reasoning_effort (some OpenAI-compatible providers reject it)
    REASONING_EFFORT = os.getenv("REASONING_EFFORT", "low").strip() or None
    # Fixed sampling seed: the same question gets the same answer and sources more often.
    # Empty value = not sent (for providers that reject it)
    LLM_SEED = int(os.getenv("LLM_SEED", "0")) if os.getenv("LLM_SEED", "0").strip() else None
    LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "40"))
    # Hard limit for one /ask request (spec: answer within 60 s)
    ASK_TIMEOUT_SECONDS = float(os.getenv("ASK_TIMEOUT_SECONDS", "55"))
    # The model provider limits parallel requests (Perun: 4). Agent runs above it wait for a free slot
    # up to LLM_QUEUE_SECONDS, then the request gets 503.
    LLM_MAX_PARALLEL = int(os.getenv("LLM_MAX_PARALLEL", "4"))
    LLM_QUEUE_SECONDS = float(os.getenv("LLM_QUEUE_SECONDS", "15"))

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

    # Official aviation weather (METAR/TAF), open data of NOAA/NWS
    AVIATION_WEATHER_API_URL = os.getenv("AVIATION_WEATHER_API_URL", "https://aviationweather.gov/api/data/metar")

    UUID = os.getenv("UUID", "123")

    # Shared checkpointer thread for passenger reports (queues, taxi sharing, ...)
    COMMUNITY_SESSION_UUID = os.getenv("COMMUNITY_SESSION_UUID", "123")
    # Only recent reports reach the agent and the board: queues change within an hour,
    # ride sharing within a few hours. Older reports are not shown at all.
    COMMUNITY_MAX_AGE_HOURS = float(os.getenv("COMMUNITY_MAX_AGE_HOURS", "3"))
    # A queue or crowd report older than this is treated as outdated (system prompt 8a, /timeline)
    COMMUNITY_QUEUE_FRESH_MINUTES = int(os.getenv("COMMUNITY_QUEUE_FRESH_MINUTES", "60"))
    COMMUNITY_MAX_POSTS = int(os.getenv("COMMUNITY_MAX_POSTS", "50"))

    SYSTEM_PROMPT_PATH = os.path.join("prompt", "system_prompt.txt")

    TIMELINE_PROMPT_PATH = os.path.join("prompt", "timeline_prompt.txt")

    GUARD_PATTERNS_PATH = os.path.join("prompt", "guard_patterns.txt")

    SOURCES_HEADERS_PATH = os.path.join("prompt", "sources_headers.txt")

    BLOCKED_SOURCE_DOMAINS_PATH = os.path.join("prompt", "blocked_source_domains.txt")

    REFUSAL_LEAK_PATTERNS_PATH = os.path.join("prompt", "refusal_leak_patterns.txt")

    # "Show to staff" card (POST /staff-card): one model call without tools
    STAFF_CARD_PROMPT_PATH = os.path.join("prompt", "staff_card_prompt.txt")
    MONEY_PATTERNS_PATH = os.path.join("prompt", "money_patterns.txt")
    STAFF_CARD_TIMEOUT_SECONDS = float(os.getenv("STAFF_CARD_TIMEOUT_SECONDS", "20"))
    STAFF_CARD_MAX_LINES = 6
