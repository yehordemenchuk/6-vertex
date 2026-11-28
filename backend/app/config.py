import os
from datetime import timedelta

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

    LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY")
    LANGCHAIN_PROJECT = os.getenv("LANGCHAIN_PROJECT")
    LANGCHAIN_ENDPOINT = os.getenv(
        "LANGCHAIN_ENDPOINT", "https://api.smith.langchain.com"
    )
    LANGCHAIN_TRACING_V2 = os.getenv("LANGCHAIN_TRACING_V2", "true")

    HUBSPOT_API_KEY = os.getenv("HUBSPOT_API_KEY")
    SLACK_API_TOKEN = os.getenv("SLACK_API_TOKEN")

    REST_ADDRESS = os.getenv("REST_ADDRESS", "http://localhost")
    EMBEDDINGS_MODEL_NAME = os.getenv(
        "EMBEDDINGS_MODEL_NAME", "all-MiniLM-L6-v2"
    )

    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

    TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")

    EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
    EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")

    UUID = os.getenv("UUID", "123")

    SYSTEM_PROMPT_PATH = os.path.join("prompt", "system_prompt.txt")

    UPDATE_PROMPT_PATH = os.path.join("prompt", "update_prompt.txt")

    GUARD_PATTERNS_PATH = os.path.join("prompt", "guard_patterns.txt")

    SOURCES_HEADERS_PATH = os.path.join("prompt", "sources_headers.txt")
