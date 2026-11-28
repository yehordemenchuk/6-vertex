import ast
import json

import requests
from langchain_core.tools import tool

from app.config import Config
from app.logger import logger
from datetime import datetime

def call_api(url: str, method: str = "GET", headers : dict = None, body: dict = None):
    response = (requests.get(url, headers=headers, params=body, timeout=10) if method == "GET"
        else requests.post(url, headers=headers, json=body, timeout=10))

    logger.debug(f'{url} response status code: {response.status_code}')

    logger.debug(f'{url} response body: {response.json()}')

    return response

def parse_tool_json(content) -> dict:
    """search_in_internet returns a dict; LangChain stores it in the tool message as a string
    (JSON or Python repr). Turn it back into a dict; {} if not parseable."""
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

@tool
def search_in_internet(query: str):
    """This tool MUST be used whenever the user asks about:

                                    - market data
                                    - industry analysis
                                    - company information
                                    - financial information
                                    - news or current events
                                    - any real-world or external factual information

                                    STRICT RULE:
                                    You are NOT allowed to answer these questions from internal knowledge.
                                    You MUST call this tool before producing any answer.

                                    The tool returns web search results for factual grounding.

                                    Input must be a plain string search query."""
    payload = {
        "api_key": Config.TAVILY_API_KEY,
        "query": query,
        "search_depth": "basic",
        "max_results": 5
    }

    response = call_api("https://api.tavily.com/search", "POST", body=payload)

    logger.debug(f'Response from in internet: {response.json()}')

    return response.json()

@tool
def get_current_time():
    """Get the current system date and time.

    Use this tool when you need to know the current date or time,
    for example, to answer questions about what time or date it is.
    Returns the result as a string in YYYY-MM-DD HH:MM:SS format.
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")