from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from goal_agent.agents.router import build_router
from goal_agent.agents.specialists import build_specialist_node, clarify_node
from goal_agent.agents.state import AgentState


def build_graph(
    *,
    model: Any,
    get_goals_tool: Any,
    save_goals_tool: Any,
    format_node: Any,
    checkpointer: Any | None = None,
) -> Any:
    """Build the main supervisor graph with explicit specialist tool allowlists."""

    builder = StateGraph(AgentState)
    builder.add_node("supervisor", build_router(model))
    builder.add_node(
        "make_goals",
        build_specialist_node(
            model=model,
            prompt_name="make_goals",
            tools=[get_goals_tool, save_goals_tool],
        ),
    )
    builder.add_node(
        "tracking",
        build_specialist_node(
            model=model,
            prompt_name="tracking",
            tools=[get_goals_tool, save_goals_tool],
        ),
    )
    builder.add_node(
        "follow_up",
        build_specialist_node(
            model=model,
            prompt_name="follow_up",
            tools=[get_goals_tool],
        ),
    )
    builder.add_node("format", format_node)
    builder.add_node("clarify", clarify_node)
    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        lambda state: state["route"],
        {
            "make_goals": "make_goals",
            "tracking": "tracking",
            "follow_up": "follow_up",
            "format": "format",
            "clarify": "clarify",
        },
    )
    builder.add_conditional_edges(
        "make_goals",
        lambda state: "format" if state.get("sync_required") else "end",
        {"format": "format", "end": END},
    )
    builder.add_conditional_edges(
        "tracking",
        lambda state: "format" if state.get("sync_required") else "end",
        {"format": "format", "end": END},
    )
    builder.add_edge("follow_up", END)
    builder.add_edge("format", END)
    builder.add_edge("clarify", END)
    return builder.compile(checkpointer=checkpointer)

