from __future__ import annotations

from langchain_core.messages import BaseMessage


def message_text(message: BaseMessage) -> str:
    """Return only user-facing text from a LangChain message.

    Gemini may represent message content as structured blocks containing internal thought
    signatures. LangChain's text accessor safely joins the visible text without exposing
    block metadata.
    """

    text = getattr(message, "text", None)
    if text is not None:
        return str(text)
    content = message.content
    if isinstance(content, str):
        return content
    return ""

