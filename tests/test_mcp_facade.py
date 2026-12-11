from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from goal_agent.config import Settings
from goal_agent.models import (
    GoalStatus,
    MetricDirection,
    MetricType,
    ProgressEventKind,
    RecurrenceKind,
)
from goal_agent.runtime import build_components
from goal_agent.services.mcp_goals import McpGoalFacade


def facade(tmp_path: Path) -> McpGoalFacade:
    settings = Settings(
        _env_file=None,
        GOAL_AGENT_DATA_DIR=tmp_path,
        LANGSMITH_TRACING=False,
    )
    components = build_components(settings, enable_model=False)
    return McpGoalFacade(
        goals=components.goals,
        memories=components.memories,
        sync_service=components.sync,
        timezone=settings.timezone,
    )


def create_pushup_goal(service: McpGoalFacade):
    return service.create_goal(
        title="Daily push-ups",
        outcome="Complete 15 push-ups every day.",
        motivation="Improve strength and health.",
        metric_type=MetricType.NUMERIC,
        target_date=date(2027, 1, 31),
        baseline=Decimal("0"),
        current=Decimal("0"),
        target=Decimal("15"),
        unit="push-ups per day",
        direction=MetricDirection.INCREASE,
        recurrence_kind=RecurrenceKind.DAILY,
        recurrence_target_count=15,
        tags=["health"],
        confirmed=True,
    )


def test_create_requires_explicit_confirmation(tmp_path: Path) -> None:
    service = facade(tmp_path)
    with pytest.raises(ValueError, match="explicit confirmation"):
        service.create_goal(
            title="Daily push-ups",
            outcome="Complete 15 push-ups every day.",
            motivation="Improve strength.",
            metric_type=MetricType.NUMERIC,
            target_date=date(2027, 1, 31),
            baseline=Decimal("0"),
            target=Decimal("15"),
            direction=MetricDirection.INCREASE,
            confirmed=False,
        )


def test_create_list_and_record_progress(tmp_path: Path) -> None:
    service = facade(tmp_path)
    created = create_pushup_goal(service)
    listed = service.list_goals()
    assert listed.revision == 1
    assert listed.goals[0].id == created.goal.id
    assert listed.goals[0].progress_percent == Decimal("0.0")

    progress = service.record_progress(
        goal_id=created.goal.id,
        kind=ProgressEventKind.DELTA,
        value=Decimal("15"),
        note="Completed today's set.",
        confirmed=True,
    )
    assert progress.revision == 2
    assert progress.goal.current == Decimal("15")
    assert progress.completion_suggested is True


def test_update_appends_revision_and_review_context_reads_memory(tmp_path: Path) -> None:
    service = facade(tmp_path)
    created = create_pushup_goal(service)
    updated = service.update_goal(
        goal_id=created.goal.id,
        reason="Extend the practice window",
        target_date=date(2027, 2, 28),
        confirmed=True,
    )
    assert updated.goal.target_date == date(2027, 2, 28)
    stored = service.goals.repository.load().goals[0]
    assert stored.revisions[-1].reason == "Extend the practice window"

    reflection = service.save_reflection(
        narrative="Push-ups felt easier after improving form.",
        goal_ids=[created.goal.id],
        lessons=["Keep elbows controlled."],
        confirmed=True,
    )
    assert reflection.message.startswith("Saved")
    context = service.review_context(due_within_days=365, inactive_days=1)
    assert context.candidates[0].goal.id == created.goal.id
    assert "Push-ups felt easier" in context.recent_memory_summaries[0]


def test_similar_goal_requires_override(tmp_path: Path) -> None:
    service = facade(tmp_path)
    create_pushup_goal(service)
    with pytest.raises(ValueError, match="similar active goal"):
        create_pushup_goal(service)

