import ast
import json
from datetime import datetime
from email.utils import parsedate_to_datetime

def parse_tool_json(content) -> dict:
    """Tool output stored by LangChain as a string (JSON or Python repr) back to a dict; {} if not parseable."""
    if isinstance(content, dict):
        return content

    text = str(content)

    for parser in (json.loads, ast.literal_eval):
        try:
            data = parser(text)
            return data if isinstance(data, dict) else {}
        except (ValueError, SyntaxError):
            continue

    return {}

def to_iso_date(value) -> str:
    """ISO-8601 or RFC-2822 date to YYYY-MM-DD; empty string if missing or unknown format."""
    if not value:
        return ""

    value = str(value).strip()

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass

    try:
        return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError):
        return ""
