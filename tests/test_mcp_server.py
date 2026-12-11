from __future__ import annotations

import asyncio
from pathlib import Path

from goal_agent.config import Settings
from goal_agent.mcp_server import create_server
from goal_agent.runtime import build_components


def server_for(tmp_path: Path):
    settings = Settings(
        _env_file=None,
        GOAL_AGENT_DATA_DIR=tmp_path,
        LANGSMITH_TRACING=False,
    )
    components = build_components(settings, enable_model=False)
    return create_server(settings, components)


def test_server_advertises_focused_tools_with_safety_annotations(tmp_path: Path) -> None:
    server = server_for(tmp_path)
    tools = asyncio.run(server.list_tools())
    by_name = {tool.name: tool for tool in tools}
    assert set(by_name) == {
        "list_goals",
        "create_goal",
        "update_goal",
        "record_progress",
        "get_review_context",
        "save_reflection",
        "sync_goal_document",
    }
    assert by_name["list_goals"].annotations.read_only_hint is True
    assert by_name["create_goal"].annotations.read_only_hint is False
    assert by_name["sync_goal_document"].annotations.open_world_hint is False
    assert all(tool.output_schema for tool in tools)


def test_server_list_goals_returns_structured_output(tmp_path: Path) -> None:
    server = server_for(tmp_path)
    result = asyncio.run(server.call_tool("list_goals", {}))
    assert result.is_error is False
    assert result.structured_content["revision"] == 0
    assert result.structured_content["goals"] == []

