class AgentError(Exception):
    """The agent did not produce a valid answer. Returned as a non-2xx error, never as 200 unknown."""

class AgentBusyError(Exception):
    """All model slots are taken (the provider limits parallel requests) or the provider is unavailable.
    Returned as 503: the request can be repeated later."""
