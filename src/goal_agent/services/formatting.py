from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from goal_agent.models import Goal, GoalStatus, MetricType, PresentationPreferences


class LayoutPlan(BaseModel):
    """Validated output of the Format specialist."""

    group_active_by_tag: bool = True
    show_overview: bool = True
    show_motivation: bool = True
    show_next_milestone: bool = True
    show_recurring_section: bool = True
    show_paused_section: bool = True
    show_recently_completed: bool = True
    tone: Literal["minimal", "encouraging", "professional"] = "minimal"


class TextStyle(BaseModel):
    start: int
    end: int
    kind: Literal["title", "heading1", "heading2", "muted", "accent"]


class RenderedDocument(BaseModel):
    text: str
    styles: list[TextStyle] = Field(default_factory=list)


def goal_signature(goals: list[Goal]) -> str:
    payload = "|".join(
        f"{goal.id}:{goal.status}:{','.join(goal.tags)}:{bool(goal.recurrence)}:{len(goal.milestones)}"
        for goal in goals
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class DashboardRenderer:
    preferences: PresentationPreferences
    layout: LayoutPlan

    def render(self, goals: list[Goal], revision: int, synced_at: datetime) -> RenderedDocument:
        lines: list[str] = []
        styles: list[TextStyle] = []
        offset = 1  # Keep stable character offsets for presentation adapters.

        def add(text: str = "", kind: str | None = None) -> None:
            nonlocal offset
            line = f"{text}\n"
            start = offset
            lines.append(line)
            offset += len(line)
            if kind and text:
                styles.append(TextStyle(start=start, end=start + len(text), kind=kind))

        zone = ZoneInfo(self.preferences.timezone)
        local_time = synced_at.astimezone(zone)
        today = local_time.date()
        non_archived = [goal for goal in goals if goal.archive is None]
        active = [goal for goal in non_archived if goal.status == GoalStatus.ACTIVE]
        paused = [goal for goal in non_archived if goal.status == GoalStatus.PAUSED]
        completed_cutoff = today - timedelta(days=self.preferences.recent_completed_days)
        completed = [
            goal
            for goal in non_archived
            if goal.status == GoalStatus.COMPLETED
            and goal.completed_at is not None
            and goal.completed_at.astimezone(zone).date() >= completed_cutoff
        ]
        overdue = [goal for goal in active if goal.is_overdue(today)]

        add(self.preferences.document_title, "title")
        add(f"Last synchronized {local_time:%B %d, %Y at %I:%M %p %Z}; revision {revision}", "muted")
        add()

        if self.layout.show_overview:
            add("Overview", "heading1")
            add(
                f"Active: {len(active)}; Overdue: {len(overdue)}; "
                f"Paused: {len(paused)}; Recently completed: {len(completed)}"
            )
            add()

        if active:
            add("Active Goals", "heading1")
            grouped: dict[str, list[Goal]] = {}
            for goal in active:
                key = goal.tags[0] if self.layout.group_active_by_tag and goal.tags else "other"
                grouped.setdefault(key, []).append(goal)
            for tag, tagged_goals in sorted(grouped.items()):
                add(tag.title(), "heading2")
                for goal in sorted(tagged_goals, key=lambda item: item.target_date):
                    self._add_goal(add, goal, today)

        recurring = [goal for goal in active if goal.recurrence is not None]
        if recurring and self.layout.show_recurring_section:
            add("Recurring Goals", "heading1")
            for goal in recurring:
                recurrence = goal.recurrence
                assert recurrence is not None
                period = (
                    f"every {recurrence.custom_days} days"
                    if recurrence.custom_days
                    else recurrence.kind.value
                )
                add(f"• {goal.title}: {recurrence.target_count} per {period}")
            add()

        if paused and self.layout.show_paused_section:
            add("Paused Goals", "heading1")
            for goal in paused:
                add(f"• {goal.title} — target {goal.target_date:%b %d, %Y}")
            add()

        if completed and self.layout.show_recently_completed:
            add("Recently Completed", "heading1")
            for goal in sorted(completed, key=lambda item: item.completed_at or synced_at, reverse=True):
                add(f"✓ {goal.title}")
            add()

        archived_count = sum(goal.archive is not None for goal in goals)
        add(f"Archived goals: {archived_count}. Use /goals or export to view them.", "muted")
        add("This document is generated by Goal Agent; manual edits may be replaced.", "muted")
        return RenderedDocument(text="".join(lines), styles=styles)

    def _add_goal(self, add: object, goal: Goal, today: date) -> None:
        writer = add
        due = (
            f"OVERDUE — {goal.target_date:%b %d, %Y}"
            if goal.is_overdue(today)
            else f"Due {goal.target_date:%b %d, %Y}"
        )
        writer(goal.title, "accent")
        writer(f"{due}; {self._progress_label(goal)}")
        writer(goal.outcome)
        if self.layout.show_motivation:
            writer(f"Why: {goal.motivation}")
        if self.layout.show_next_milestone:
            next_item = next((item for item in goal.milestones if not item.completed), None)
            if next_item:
                suffix = f" by {next_item.target_date:%b %d}" if next_item.target_date else ""
                writer(f"Next milestone: {next_item.title}{suffix}")
        writer()

    @staticmethod
    def _progress_label(goal: Goal) -> str:
        metric = goal.metric
        if metric.type == MetricType.NUMERIC:
            ratio = metric.progress_ratio() or Decimal(0)
            percent = max(Decimal(0), ratio * Decimal(100))
            filled = min(10, max(0, int(percent / Decimal(10))))
            bar = "█" * filled + "░" * (10 - filled)
            return f"{bar} {percent.quantize(Decimal('1'))}% ({metric.current}/{metric.target} {metric.unit or ''})".strip()
        if metric.type == MetricType.BINARY:
            return "Complete" if goal.status == GoalStatus.COMPLETED else "Not complete"
        total = len(goal.milestones)
        done = sum(item.completed for item in goal.milestones)
        return f"{done}/{total} milestones"

