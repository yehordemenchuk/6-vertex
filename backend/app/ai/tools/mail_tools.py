from langchain_core.tools import tool

import app.utils.email_util as email_util

from app.logger import logger

@tool
def send_email(to: str, subject: str, body: str):
    """
    Send an email to a specified recipient with a subject and message body.
    Use this tool when you need to deliver email updates, notifications,
    summaries, or other relevant information to a user.
    Provide the recipient's email address, a concise subject line, and the full message body.

    IMPORTANT:
    - Complete all searches before calling this tool.
    - Combine every relevant result into one complete body.
    - Never send partial results.
    - Never call this tool more than once for the same report.
    """

    logger.info(
        "send_email called: to=%s, subject=%r, body_length=%d",
        to,
        subject,
        len(body),
    )

    logger.debug("Email body:\n%s", body)

    email_util.send_email(to, subject, body)
