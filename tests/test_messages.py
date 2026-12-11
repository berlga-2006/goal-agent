from __future__ import annotations

from langchain_core.messages import AIMessage

from goal_agent.messages import message_text


def test_message_text_hides_gemini_block_metadata() -> None:
    message = AIMessage(
        content=[
            {
                "type": "text",
                "text": "Visible response",
                "extras": {"signature": "hidden"},
            }
        ]
    )
    assert message_text(message) == "Visible response"

