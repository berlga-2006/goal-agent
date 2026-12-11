from __future__ import annotations

import os
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any

from goal_agent.agents.format_node import build_format_node
from goal_agent.agents.graph import build_graph
from goal_agent.config import Settings
from goal_agent.memory import MemoryRepository
from goal_agent.models import PresentationPreferences, ProjectionState
from goal_agent.services.goals import GoalService
from goal_agent.services.memories import MemoryService
from goal_agent.services.portability import PortabilityService
from goal_agent.services.sync import DocumentSyncService
from goal_agent.services.word_document import WordDashboardWriter
from goal_agent.storage import GoalRepository, ModelFileRepository
from goal_agent.tools import build_get_goals_tool, build_save_goals_tool


@dataclass(slots=True)
class Components:
    settings: Settings
    model: Any | None
    goals: GoalService
    memories: MemoryRepository
    memory_service: MemoryService
    projection: ModelFileRepository[ProjectionState]
    preferences: ModelFileRepository[PresentationPreferences]
    sync: DocumentSyncService
    portability: PortabilityService
    get_goals_tool: Any
    save_goals_tool: Any


def configure_environment(settings: Settings) -> None:
    if os.name == "nt":
        try:
            import truststore

            truststore.inject_into_ssl()
        except ImportError:
            pass
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    os.environ["LANGSMITH_TRACING"] = "true" if settings.langsmith_tracing else "false"
    if settings.langsmith_api_key:
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
    if settings.langsmith_workspace_id:
        os.environ["LANGSMITH_WORKSPACE_ID"] = settings.langsmith_workspace_id
    if settings.langsmith_agent_id:
        os.environ["LANGSMITH_AGENT_ID"] = settings.langsmith_agent_id
        os.environ["LANGSMITH_AGENT_ENVIRONMENT"] = settings.langsmith_agent_environment
        os.environ.pop("LANGSMITH_PROJECT", None)
    else:
        os.environ.pop("LANGSMITH_AGENT_ID", None)
        os.environ.pop("LANGSMITH_AGENT_ENVIRONMENT", None)
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    if settings.langsmith_endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    if settings.gemini_api_key:
        os.environ["GEMINI_API_KEY"] = settings.gemini_api_key.get_secret_value()


def build_model(settings: Settings) -> Any | None:
    if not settings.gemini_api_key:
        return None
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        max_retries=2,
    )


def validate_model(model: Any) -> None:
    """Make a minimal request so invalid model IDs or credentials fail at startup."""

    model.invoke(
        "Reply with exactly OK.",
        config={"tags": ["startup-validation"], "run_name": "validate-gemini-configuration"},
    )


def build_components(
    settings: Settings | None = None,
    model: Any | None = None,
    *,
    enable_model: bool = True,
) -> Components:
    settings = settings or Settings()
    settings.ensure_directories()
    configure_environment(settings)
    if model is None and enable_model:
        model = build_model(settings)
    repository = GoalRepository(settings.goals_path, settings.backups_dir, settings.backup_count)
    goals = GoalService(repository)
    memories = MemoryRepository(settings.sessions_dir)
    projection = ModelFileRepository(
        settings.app_state_path,
        ProjectionState,
        ProjectionState,
    )

    class DefaultPreferences(PresentationPreferences):
        timezone: str = settings.timezone
        document_title: str = settings.document_title
        accent_color: str = settings.accent_color
        recent_completed_days: int = settings.recent_completed_days

    preferences = ModelFileRepository(
        settings.preferences_path,
        PresentationPreferences,
        DefaultPreferences,
    )
    sync = DocumentSyncService(
        goals,
        projection,
        preferences,
        WordDashboardWriter(settings.dashboard_path),
    )
    get_tool = build_get_goals_tool(goals)
    save_tool = build_save_goals_tool(goals, sync.mark_stale)
    memory_service = MemoryService(memories, model)
    return Components(
        settings=settings,
        model=model,
        goals=goals,
        memories=memories,
        memory_service=memory_service,
        projection=projection,
        preferences=preferences,
        sync=sync,
        portability=PortabilityService(goals, memories),
        get_goals_tool=get_tool,
        save_goals_tool=save_tool,
    )


def build_agent_graph(components: Components, checkpointer: Any | None = None) -> Any:
    if components.model is None:
        raise RuntimeError("Set GEMINI_API_KEY to use conversational agent features.")
    format_node = build_format_node(
        model=components.model,
        get_goals_tool=components.get_goals_tool,
        sync=components.sync,
        projection=components.projection,
    )
    return build_graph(
        model=components.model,
        get_goals_tool=components.get_goals_tool,
        save_goals_tool=components.save_goals_tool,
        format_node=format_node,
        checkpointer=checkpointer,
    )

