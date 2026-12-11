from __future__ import annotations

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


Route = Literal["make_goals", "tracking", "follow_up", "format", "clarify"]


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    route: Route
    confidence: float
    response: str
    sync_required: bool
    saved_revision: int | None
    error: str | None

