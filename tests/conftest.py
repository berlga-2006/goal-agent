from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from goal_agent.models import Goal, MetricDirection, MetricType, SuccessMetric


@pytest.fixture
def sample_goal() -> Goal:
    return Goal(
        title="Read twelve books",
        outcome="Read twelve books by the end of the year.",
        motivation="Build a consistent reading habit.",
        metric=SuccessMetric(
            type=MetricType.NUMERIC,
            baseline=Decimal("0"),
            current=Decimal("3"),
            target=Decimal("12"),
            unit="books",
            direction=MetricDirection.INCREASE,
        ),
        target_date=date(2027, 1, 1),
        tags=[" Personal ", "personal", "Learning"],
    )

