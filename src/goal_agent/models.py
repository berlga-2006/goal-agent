from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class StrictModel(BaseModel):
    model_config = {"extra": "forbid", "validate_assignment": True}


class GoalStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class MetricType(StrEnum):
    NUMERIC = "numeric"
    BINARY = "binary"
    MILESTONE = "milestone"


class MetricDirection(StrEnum):
    INCREASE = "increase"
    DECREASE = "decrease"


class RecurrenceKind(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    CUSTOM_DAYS = "custom_days"


class ProgressEventKind(StrEnum):
    ABSOLUTE = "absolute"
    DELTA = "delta"
    MILESTONE_COMPLETED = "milestone_completed"
    NOTE = "note"
    CORRECTION = "correction"
    REVERSAL = "reversal"


class SuccessMetric(StrictModel):
    type: MetricType
    baseline: Decimal | None = None
    current: Decimal | None = None
    target: Decimal | None = None
    unit: str | None = Field(default=None, max_length=40)
    direction: MetricDirection | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> SuccessMetric:
        numeric = self.type == MetricType.NUMERIC
        numeric_values = (self.baseline, self.current, self.target, self.direction)
        if numeric and any(value is None for value in numeric_values):
            raise ValueError("Numeric metrics require baseline, current, target, and direction")
        if not numeric and any(value is not None for value in numeric_values):
            raise ValueError("Only numeric metrics may define numeric values or direction")
        return self

    def progress_ratio(self) -> Decimal | None:
        if self.type != MetricType.NUMERIC:
            return None
        assert self.baseline is not None and self.current is not None and self.target is not None
        span = self.target - self.baseline
        if span == 0:
            return Decimal(1) if self.current == self.target else Decimal(0)
        return (self.current - self.baseline) / span


class Recurrence(StrictModel):
    kind: RecurrenceKind
    target_count: Annotated[int, Field(gt=0)]
    custom_days: Annotated[int | None, Field(default=None, gt=0)]

    @model_validator(mode="after")
    def custom_period_consistency(self) -> Recurrence:
        if self.kind == RecurrenceKind.CUSTOM_DAYS and self.custom_days is None:
            raise ValueError("custom_days is required for custom recurrence")
        if self.kind != RecurrenceKind.CUSTOM_DAYS and self.custom_days is not None:
            raise ValueError("custom_days is only valid for custom recurrence")
        return self


class Milestone(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    title: Annotated[str, Field(min_length=1, max_length=160)]
    target_date: date | None = None
    completed: bool = False
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def completion_consistency(self) -> Milestone:
        if self.completed != (self.completed_at is not None):
            raise ValueError("completed and completed_at must agree")
        return self


class ProgressEvent(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    kind: ProgressEventKind
    occurred_at: datetime = Field(default_factory=utc_now)
    value: Decimal | None = None
    resulting_value: Decimal | None = None
    milestone_id: UUID | None = None
    note: Annotated[str | None, Field(default=None, max_length=2000)]
    reverses_event_id: UUID | None = None
    session_id: UUID | None = None

    @model_validator(mode="after")
    def event_shape(self) -> ProgressEvent:
        if self.kind in {ProgressEventKind.ABSOLUTE, ProgressEventKind.DELTA} and self.value is None:
            raise ValueError(f"{self.kind} events require value")
        if self.kind == ProgressEventKind.MILESTONE_COMPLETED and self.milestone_id is None:
            raise ValueError("Milestone completion requires milestone_id")
        if self.kind in {ProgressEventKind.REVERSAL, ProgressEventKind.CORRECTION}:
            if self.reverses_event_id is None:
                raise ValueError("Corrections and reversals require reverses_event_id")
        return self


class GoalRevision(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    occurred_at: datetime = Field(default_factory=utc_now)
    reason: Annotated[str, Field(min_length=1, max_length=500)]
    before: dict[str, object]
    after: dict[str, object]
    session_id: UUID | None = None


class ArchiveMetadata(StrictModel):
    archived_at: datetime
    reason: Annotated[str | None, Field(default=None, max_length=500)]


class Goal(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    title: Annotated[str, Field(min_length=1, max_length=120)]
    outcome: Annotated[str, Field(min_length=1, max_length=2000)]
    motivation: Annotated[str, Field(min_length=1, max_length=2000)]
    metric: SuccessMetric
    target_date: date
    status: GoalStatus = GoalStatus.ACTIVE
    tags: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(default_factory=list)
    milestones: list[Milestone] = Field(default_factory=list)
    recurrence: Recurrence | None = None
    progress: list[ProgressEvent] = Field(default_factory=list)
    revisions: list[GoalRevision] = Field(default_factory=list)
    archive: ArchiveMetadata | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def normalize_and_validate(self) -> Goal:
        object.__setattr__(
            self,
            "tags",
            sorted({tag.strip().lower() for tag in self.tags if tag.strip()}),
        )
        if self.status == GoalStatus.COMPLETED and self.completed_at is None:
            raise ValueError("Completed goals require completed_at")
        if self.status != GoalStatus.COMPLETED and self.completed_at is not None:
            raise ValueError("Only completed goals may define completed_at")
        ids = [item.id for item in self.milestones]
        if len(ids) != len(set(ids)):
            raise ValueError("Milestone IDs must be unique within a goal")
        event_ids = [item.id for item in self.progress]
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("Progress event IDs must be unique within a goal")
        return self

    def is_overdue(self, today: date) -> bool:
        return self.status == GoalStatus.ACTIVE and self.target_date < today


class GoalStore(StrictModel):
    schema_version: Literal[1] = 1
    revision: Annotated[int, Field(ge=0)] = 0
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    goals: list[Goal] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_ids(self) -> GoalStore:
        ids = [goal.id for goal in self.goals]
        if len(ids) != len(set(ids)):
            raise ValueError("Goal IDs must be unique")
        return self


class ConversationSummary(StrictModel):
    schema_version: Literal[1] = 1
    session_id: UUID
    started_at: datetime
    ended_at: datetime = Field(default_factory=utc_now)
    goal_ids: list[UUID] = Field(default_factory=list)
    goal_titles: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    commitments: list[str] = Field(default_factory=list)
    progress_reported: list[str] = Field(default_factory=list)
    obstacles: list[str] = Field(default_factory=list)
    lessons: list[str] = Field(default_factory=list)
    requested_follow_ups: list[str] = Field(default_factory=list)
    stable_preferences: list[str] = Field(default_factory=list)
    narrative: Annotated[str, Field(min_length=1, max_length=4000)]


class PresentationPreferences(StrictModel):
    schema_version: Literal[1] = 1
    timezone: str = "America/Denver"
    document_title: str = "My Goals Dashboard"
    accent_color: str = "#3B6EA8"
    recent_completed_days: Annotated[int, Field(gt=0)] = 30


class ProjectionState(StrictModel):
    schema_version: Literal[1] = 1
    document_path: str | None = None
    # Retained so existing Google-backed app-state files remain loadable. A successful
    # Word sync clears these legacy values.
    folder_id: str | None = None
    document_id: str | None = None
    document_url: str | None = None
    last_synced_revision: int | None = None
    last_synced_at: datetime | None = None
    stale: bool = False
    last_error: str | None = None
    layout_plan: dict[str, object] | None = None
    layout_goal_signature: str | None = None
    active_session_id: UUID | None = None
    active_session_started_at: datetime | None = None
    last_session_clean_exit: bool = True
    last_committed_revision: int | None = None

