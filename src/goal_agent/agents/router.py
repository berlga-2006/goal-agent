from __future__ import annotations

from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from goal_agent.agents.state import AgentState, Route
from goal_agent.messages import message_text


class RouteDecision(BaseModel):
    route: Literal["make_goals", "tracking", "follow_up", "format", "clarify"]
    confidence: float = Field(ge=0, le=1)
    clarification: str | None = None


COMMAND_ROUTES: dict[str, Route] = {
    "/add": "make_goals",
    "/update": "tracking",
    "/review": "follow_up",
    "/sync": "format",
}


ROUTER_PROMPT = """You route a personal goal assistant turn to exactly one specialist.
make_goals defines, revises, archives, completes, or purges goals.
tracking records progress, corrections, or undo requests.
follow_up conducts read-only accountability reflection.
format synchronizes or redesigns the local Word goals dashboard.
clarify is only for genuinely ambiguous requests. Return a confidence score.
Never answer the user and never perform a side effect."""


def build_router(model: object):
    structured = model.with_structured_output(
        schema=RouteDecision.model_json_schema(),
        method="json_schema",
    ).with_config(tags=["supervisor"], metadata={"specialist": "supervisor"})

    def route(state: AgentState) -> dict[str, object]:
        last = next(
            (message for message in reversed(state.get("messages", [])) if isinstance(message, HumanMessage)),
            None,
        )
        text = message_text(last).strip() if last else ""
        command = text.split(maxsplit=1)[0].lower() if text.startswith("/") else ""
        if command in COMMAND_ROUTES:
            return {"route": COMMAND_ROUTES[command], "confidence": 1.0}
        decision = None
        error: Exception | None = None
        for _ in range(2):
            try:
                # Routing depends only on the current request. Replaying specialist
                # tool history here can split a function-call/function-response pair,
                # which Gemini rejects as an invalid message sequence.
                raw = structured.invoke([SystemMessage(content=ROUTER_PROMPT), last])
                decision = RouteDecision.model_validate(raw)
                break
            except Exception as exc:
                error = exc
        if decision is None:
            return {
                "route": "clarify",
                "confidence": 0.0,
                "response": f"I couldn't route that request safely. Please use /add, /update, /review, or /sync. ({type(error).__name__})",
            }
        if decision.confidence < 0.55:
            return {
                "route": "clarify",
                "confidence": decision.confidence,
                "response": decision.clarification or "Do you want to create, update, review, or sync a goal?",
            }
        return {"route": decision.route, "confidence": decision.confidence}

    return route

