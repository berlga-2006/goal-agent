from __future__ import annotations

from pathlib import Path

import pytest

from goal_agent.models import ArchiveMetadata, Goal, ProgressEvent, ProgressEventKind, utc_now
from goal_agent.services.goals import GetGoalsRequest, GoalService, SaveGoalsRequest
from goal_agent.storage import GoalRepository, StaleRevisionError
from goal_agent.tools import build_get_goals_tool, build_save_goals_tool


def service(tmp_path: Path) -> GoalService:
    return GoalService(GoalRepository(tmp_path / "goals.json", tmp_path / "backups"))


def test_get_goals_excludes_archived_by_default(tmp_path: Path, sample_goal: Goal) -> None:
    goals = service(tmp_path)
    archived = sample_goal.model_copy(
        update={"id": __import__("uuid").uuid4(), "title": "Archived", "archive": ArchiveMetadata(archived_at=utc_now())}
    )
    goals.save_goals(SaveGoalsRequest(goals=[sample_goal, archived], expected_revision=0, reason="seed"))
    assert [item.title for item in goals.get_goals().goals] == [sample_goal.title]
    assert len(goals.get_goals(GetGoalsRequest(include_archived=True)).goals) == 2


def test_tools_expose_requested_names_and_save_callback(tmp_path: Path, sample_goal: Goal) -> None:
    goals = service(tmp_path)
    revisions: list[int] = []
    get_tool = build_get_goals_tool(goals)
    save_tool = build_save_goals_tool(goals, revisions.append)
    assert get_tool.name == "get_goals"
    assert save_tool.name == "save_goals"
    result = save_tool.invoke(
        {
            "goals": [sample_goal.model_dump(mode="json")],
            "expected_revision": 0,
            "reason": "create",
        }
    )
    assert result["revision"] == 1
    assert revisions == [1]
    assert get_tool.invoke({})["revision"] == 1


def test_purge_requires_exact_title_confirmation(tmp_path: Path, sample_goal: Goal) -> None:
    goals = service(tmp_path)
    goals.save_goals(SaveGoalsRequest(goals=[sample_goal], expected_revision=0, reason="seed"))
    with pytest.raises(ValueError, match="exact title confirmation"):
        goals.save_goals(SaveGoalsRequest(goals=[], expected_revision=1, reason="purge"))
    result = goals.save_goals(
        SaveGoalsRequest(
            goals=[],
            expected_revision=1,
            reason="purge",
            confirmed_purge_titles=[sample_goal.title],
        )
    )
    assert result.goal_count == 0


def test_progress_history_is_append_only(tmp_path: Path, sample_goal: Goal) -> None:
    goals = service(tmp_path)
    first = ProgressEvent(kind=ProgressEventKind.NOTE, note="Started")
    seeded = sample_goal.model_copy(update={"progress": [first]})
    goals.save_goals(SaveGoalsRequest(goals=[seeded], expected_revision=0, reason="seed"))
    rewritten = seeded.model_copy(
        update={"progress": [ProgressEvent(kind=ProgressEventKind.NOTE, note="Rewritten")]}
    )
    with pytest.raises(ValueError, match="append-only"):
        goals.save_goals(
            SaveGoalsRequest(goals=[rewritten], expected_revision=1, reason="rewrite history")
        )

