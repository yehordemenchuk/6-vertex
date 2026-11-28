class AgentError(Exception):
    """The agent did not produce a valid answer. Returned as a non-2xx error, never as 200 unknown."""
