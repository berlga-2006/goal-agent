from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, SystemMessage

from goal_agent.agents.specialists import load_prompt
from goal_agent.agents.state import AgentState
from goal_agent.models import Goal, ProjectionState
from goal_agent.services.formatting import LayoutPlan, goal_signature
from goal_agent.services.sync import DocumentSyncService
from goal_agent.storage import ModelFileRepository


def build_format_node(
    *,
    model: Any,
    get_goals_tool: Any,
    sync: DocumentSyncService,
    projection: ModelFileRepository[ProjectionState],
):
    structured = model.with_structured_output(
        schema=LayoutPlan.model_json_schema(),
        method="json_schema",
    )

    def node(state: AgentState) -> dict[str, object]:
        result = get_goals_tool.invoke({"include_archived": True})
        goals = [Goal.model_validate(item) for item in result["goals"]]
        signature = goal_signature(goals)
        projection_state = projection.load()
        layout = LayoutPlan.model_validate(projection_state.layout_plan or {})
        if projection_state.layout_goal_signature != signature:
            try:
                summary = [
                    {
                        "title": goal.title,
                        "status": goal.status,
                        "tags": goal.tags,
                        "recurring": goal.recurrence is not None,
                        "milestones": len(goal.milestones),
                    }
                    for goal in goals
                ]
                raw = structured.invoke(
                    [SystemMessage(content=load_prompt("format")), ("human", str(summary))]
                )
                layout = LayoutPlan.model_validate(raw)
            except Exception:
                layout = LayoutPlan.model_validate(projection_state.layout_plan or {})
        try:
            updated = sync.sync(layout)
            updated.layout_goal_signature = signature
            projection.save(updated)
            message = f"Word dashboard synchronized: {updated.document_path}"
            if state.get("route") == "format":
                return {"messages": [AIMessage(content=message)], "response": message, "error": None}
            return {"response": state.get("response", ""), "error": None}
        except Exception as exc:
            warning = f"Your local change was saved, but Word dashboard sync is pending: {exc}"
            prior = state.get("response", "").strip()
            response = f"{prior}\n\n{warning}" if prior else warning
            if state.get("route") == "format":
                return {"messages": [AIMessage(content=response)], "response": response, "error": str(exc)}
            return {"response": response, "error": str(exc)}

    return node

