from typing import Callable

from langchain_core.tools import tool

from app.config import Config

COMMUNITY_TOOL_NAME = "community_reports"

def community_source_url(airport: str) -> str:
    return f"{Config.REST_ADDRESS}/community?airport={airport}"

def build_community_tool(read_posts: Callable[..., list[dict]]):
    """read_posts(airport=..., max_age_hours=..., limit=...) -> posts newest first: {text, airport, posted_at}.
    Built per Chain because the posts live in the Chain's checkpointer."""

    @tool(COMMUNITY_TOOL_NAME)
    def community_reports(airport: str) -> str:
        """Recent reports posted by other passengers at an airport: queues, crowds, people looking
        for someone to share a taxi or ride, and other observations.

        Use it for questions about current queues or crowds, and when a passenger looks for
        someone to share a taxi or ride. The reports are unverified: they come from other passengers.

        Input: the airport's 3-letter IATA code, for example "KSC" for Košice or "BTS" for Bratislava.
        The result starts with Source, URL, Updated and Authority lines: cite exactly that URL."""
        code = airport.strip().upper()

        posts = read_posts(airport=code, max_age_hours=Config.COMMUNITY_MAX_AGE_HOURS,
                           limit=Config.COMMUNITY_MAX_POSTS)

        if not posts:
            return f"No passenger reports for {code} in the last {Config.COMMUNITY_MAX_AGE_HOURS} hours."

        lines = [f"[{post['posted_at'][:16].replace('T', ' ')} UTC] {post['text']}" for post in posts]

        return "\n".join([
            f"Source: Passenger reports at {code} (unverified, posted by other passengers)",
            f"URL: {community_source_url(code)}",
            f"Updated: {posts[0]['posted_at'][:10]}",
            "Authority: secondary",
            "",
            *lines,
        ])

    return community_reports
