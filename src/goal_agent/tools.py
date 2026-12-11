from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain.tools import tool

from goal_agent.services.goals import (
    GetGoalsRequest,
    GoalService,
    SaveGoalsRequest,
)


def build_get_goals_tool(service: GoalService) -> Any:
    """Create the read-only goal tool bound to one application service."""

    @tool("get_goals", args_schema=GetGoalsRequest)
    def get_goals(**kwargs: Any) -> dict[str, Any]:
        """Read validated goals with optional status, tag, ID, and archive filters."""

        request = GetGoalsRequest.model_validate(kwargs)
        return service.get_goals(request).model_dump(mode="json")

    return get_goals


def build_save_goals_tool(
    service: GoalService,
    on_saved: Callable[[int], None] | None = None,
) -> Any:
    """Create the mutation tool; optional callback marks the projection stale."""

    @tool("save_goals", args_schema=SaveGoalsRequest)
    def save_goals(**kwargs: Any) -> dict[str, Any]:
        """Validate and atomically save the complete goal collection.

        Always pass the revision returned by get_goals and a concise mutation reason.
        A stale revision is rejected instead of overwriting newer goal data.
        """

        request = SaveGoalsRequest.model_validate(kwargs)
        result = service.save_goals(request)
        if on_saved is not None:
            on_saved(result.revision)
        return result.model_dump(mode="json")

    return save_goals

