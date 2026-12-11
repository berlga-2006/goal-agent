from __future__ import annotations

from datetime import datetime, timezone

from goal_agent.models import PresentationPreferences
from goal_agent.services.formatting import DashboardRenderer, LayoutPlan


def test_dashboard_contains_goal_and_configurable_title(sample_goal) -> None:
    preferences = PresentationPreferences(
        document_title="Semester Goals",
        accent_color="#123456",
    )
    rendered = DashboardRenderer(preferences, LayoutPlan()).render(
        [sample_goal],
        revision=4,
        synced_at=datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc),
    )
    assert "Semester Goals" in rendered.text
    assert "Read twelve books" in rendered.text
    assert "25%" in rendered.text
    assert "revision 4" in rendered.text
    assert any(style.kind == "title" for style in rendered.styles)

