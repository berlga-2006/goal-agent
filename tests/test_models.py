from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from goal_agent.models import (
    Goal,
    GoalStatus,
    MetricDirection,
    MetricType,
    ProgressEvent,
    ProgressEventKind,
    Recurrence,
    RecurrenceKind,
    SuccessMetric,
)


def test_goal_normalizes_tags_and_calculates_progress(sample_goal: Goal) -> None:
    assert sample_goal.tags == ["learning", "personal"]
    assert sample_goal.metric.progress_ratio() == Decimal("0.25")


def test_completed_goal_requires_timestamp(sample_goal: Goal) -> None:
    with pytest.raises(ValidationError):
        sample_goal.model_copy(update={"status": GoalStatus.COMPLETED}).__class__.model_validate(
            {**sample_goal.model_dump(), "status": GoalStatus.COMPLETED}
        )


def test_custom_recurrence_requires_day_count() -> None:
    with pytest.raises(ValidationError):
        Recurrence(kind=RecurrenceKind.CUSTOM_DAYS, target_count=3)


def test_delta_event_requires_value() -> None:
    with pytest.raises(ValidationError):
        ProgressEvent(kind=ProgressEventKind.DELTA)


def test_non_numeric_metric_rejects_numeric_fields() -> None:
    with pytest.raises(ValidationError):
        SuccessMetric(type=MetricType.BINARY, target=Decimal("1"))

