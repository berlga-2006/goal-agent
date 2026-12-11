from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from langsmith import traceable

from goal_agent.memory import MemoryRepository
from goal_agent.models import (
    ArchiveMetadata,
    ConversationSummary,
    Goal,
    GoalRevision,
    GoalStatus,
    MetricDirection,
    MetricType,
    Milestone,
    ProgressEvent,
    ProgressEventKind,
    Recurrence,
    RecurrenceKind,
    SuccessMetric,
    utc_now,
)
from goal_agent.services.goals import GetGoalsRequest, GoalService, SaveGoalsRequest
from goal_agent.services.sync import DocumentSyncService


class MilestoneDraft(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    target_date: date | None = None


class GoalSummary(BaseModel):
    id: UUID
    title: str
    outcome: str
    status: GoalStatus
    target_date: date
    tags: list[str]
    metric_type: MetricType
    current: Decimal | None = None
    target: Decimal | None = None
    unit: str | None = None
    progress_percent: Decimal | None = None
    overdue: bool
    archived: bool


class ListGoalsOutput(BaseModel):
    revision: int
    goals: list[GoalSummary]


class GoalMutationOutput(BaseModel):
    revision: int
    goal: GoalSummary
    document_sync_pending: bool = True
    message: str


class ProgressOutput(GoalMutationOutput):
    event_id: UUID
    completion_suggested: bool = False


class ReviewGoal(BaseModel):
    goal: GoalSummary
    review_reasons: list[str]
    recent_updates: list[str]


class ReviewContextOutput(BaseModel):
    revision: int
    candidates: list[ReviewGoal]
    recent_memory_summaries: list[str]


class ReflectionOutput(BaseModel):
    session_id: UUID
    saved_at: date
    message: str


class SyncOutput(BaseModel):
    revision: int | None
    document_path: str
    synchronized: bool


@dataclass(slots=True)
class McpGoalFacade:
    goals: GoalService
    memories: MemoryRepository
    sync_service: DocumentSyncService
    timezone: str

    @traceable(name="goal-agent.mcp.list-goals", run_type="tool")
    def list_goals(
        self,
        *,
        statuses: list[GoalStatus] | None = None,
        tags: list[str] | None = None,
        include_archived: bool = False,
    ) -> ListGoalsOutput:
        result = self.goals.get_goals(
            GetGoalsRequest(
                statuses=statuses,
                tags=tags,
                include_archived=include_archived,
            )
        )
        today = self._today()
        return ListGoalsOutput(
            revision=result.revision,
            goals=[self._summary(goal, today) for goal in result.goals],
        )

    @traceable(name="goal-agent.mcp.create-goal", run_type="tool")
    def create_goal(
        self,
        *,
        title: str,
        outcome: str,
        motivation: str,
        metric_type: MetricType,
        target_date: date,
        baseline: Decimal | None = None,
        current: Decimal | None = None,
        target: Decimal | None = None,
        unit: str | None = None,
        direction: MetricDirection | None = None,
        milestones: list[MilestoneDraft] | None = None,
        recurrence_kind: RecurrenceKind | None = None,
        recurrence_target_count: int | None = None,
        recurrence_custom_days: int | None = None,
        tags: list[str] | None = None,
        confirmed: bool,
        allow_similar: bool = False,
    ) -> GoalMutationOutput:
        self._require_confirmation(confirmed)
        current_store = self.goals.repository.load()
        normalized = title.strip().casefold()
        similar = [
            goal
            for goal in current_store.goals
            if goal.archive is None
            and (
                goal.title.strip().casefold() == normalized
                or SequenceMatcher(None, goal.title.casefold(), normalized).ratio() >= 0.86
            )
        ]
        if similar and not allow_similar:
            matches = ", ".join(f"{goal.title} ({goal.id})" for goal in similar)
            raise ValueError(
                f"A similar active goal already exists: {matches}. Ask whether to update it or "
                "retry with allow_similar=true after explicit confirmation."
            )

        metric = self._metric(
            metric_type=metric_type,
            baseline=baseline,
            current=current,
            target=target,
            unit=unit,
            direction=direction,
        )
        milestone_models = [
            Milestone(title=item.title, target_date=item.target_date) for item in (milestones or [])
        ]
        if metric_type == MetricType.MILESTONE and not milestone_models:
            raise ValueError("Milestone-based goals require at least one milestone")
        recurrence = None
        if recurrence_kind is not None:
            if recurrence_target_count is None:
                raise ValueError("Recurring goals require recurrence_target_count")
            recurrence = Recurrence(
                kind=recurrence_kind,
                target_count=recurrence_target_count,
                custom_days=recurrence_custom_days,
            )
        goal = Goal(
            title=title,
            outcome=outcome,
            motivation=motivation,
            metric=metric,
            target_date=target_date,
            tags=tags or [],
            milestones=milestone_models,
            recurrence=recurrence,
        )
        saved = self.goals.save_goals(
            SaveGoalsRequest(
                goals=[*current_store.goals, goal],
                expected_revision=current_store.revision,
                reason=f"Create goal: {goal.title}",
            )
        )
        self.sync_service.mark_stale(saved.revision)
        return GoalMutationOutput(
            revision=saved.revision,
            goal=self._summary(goal, self._today()),
            message=f"Created goal '{goal.title}'. Word dashboard synchronization is pending.",
        )

    @traceable(name="goal-agent.mcp.update-goal", run_type="tool")
    def update_goal(
        self,
        *,
        goal_id: UUID,
        reason: str,
        confirmed: bool,
        title: str | None = None,
        outcome: str | None = None,
        motivation: str | None = None,
        target_date: date | None = None,
        status: GoalStatus | None = None,
        tags: list[str] | None = None,
        metric_target: Decimal | None = None,
        recurrence_target_count: int | None = None,
        archived: bool | None = None,
    ) -> GoalMutationOutput:
        self._require_confirmation(confirmed)
        if not reason.strip():
            raise ValueError("A concise revision reason is required")
        store = self.goals.repository.load()
        original = self._find(store.goals, goal_id)
        changes: dict[str, object] = {}
        for field, value in (
            ("title", title),
            ("outcome", outcome),
            ("motivation", motivation),
            ("target_date", target_date),
            ("status", status),
            ("tags", tags),
        ):
            if value is not None:
                changes[field] = value
        if metric_target is not None:
            if original.metric.type != MetricType.NUMERIC:
                raise ValueError("Only numeric goals have a numeric metric target")
            changes["metric"] = original.metric.model_copy(update={"target": metric_target})
        if recurrence_target_count is not None:
            if original.recurrence is None:
                raise ValueError("This goal is not recurring")
            changes["recurrence"] = original.recurrence.model_copy(
                update={"target_count": recurrence_target_count}
            )
        if archived is not None:
            changes["archive"] = (
                ArchiveMetadata(archived_at=utc_now(), reason=reason) if archived else None
            )
        if not changes:
            raise ValueError("No goal changes were supplied")
        now = utc_now()
        if changes.get("status") == GoalStatus.COMPLETED:
            changes["completed_at"] = now
        elif "status" in changes:
            changes["completed_at"] = None
        changes["updated_at"] = now
        before = {key: getattr(original, key) for key in changes if key != "updated_at"}
        after = {key: value for key, value in changes.items() if key != "updated_at"}
        revision = GoalRevision(reason=reason, before=before, after=after)
        changes["revisions"] = [*original.revisions, revision]
        updated = Goal.model_validate({**original.model_dump(), **changes})
        collection = [updated if goal.id == goal_id else goal for goal in store.goals]
        saved = self.goals.save_goals(
            SaveGoalsRequest(
                goals=collection,
                expected_revision=store.revision,
                reason=reason,
            )
        )
        self.sync_service.mark_stale(saved.revision)
        return GoalMutationOutput(
            revision=saved.revision,
            goal=self._summary(updated, self._today()),
            message=f"Updated goal '{updated.title}'. Word dashboard synchronization is pending.",
        )

    @traceable(name="goal-agent.mcp.record-progress", run_type="tool")
    def record_progress(
        self,
        *,
        goal_id: UUID,
        kind: ProgressEventKind,
        confirmed: bool,
        value: Decimal | None = None,
        note: str | None = None,
        milestone_id: UUID | None = None,
    ) -> ProgressOutput:
        self._require_confirmation(confirmed)
        store = self.goals.repository.load()
        original = self._find(store.goals, goal_id)
        metric = original.metric
        milestones = list(original.milestones)
        resulting_value: Decimal | None = None
        if kind in {ProgressEventKind.ABSOLUTE, ProgressEventKind.DELTA}:
            if metric.type != MetricType.NUMERIC or metric.current is None or value is None:
                raise ValueError("Absolute and delta updates require a numeric goal and value")
            resulting_value = value if kind == ProgressEventKind.ABSOLUTE else metric.current + value
            metric = metric.model_copy(update={"current": resulting_value})
        elif kind == ProgressEventKind.MILESTONE_COMPLETED:
            if milestone_id is None:
                raise ValueError("milestone_id is required")
            found = False
            for index, milestone in enumerate(milestones):
                if milestone.id == milestone_id:
                    milestones[index] = milestone.model_copy(
                        update={"completed": True, "completed_at": utc_now()}
                    )
                    found = True
                    break
            if not found:
                raise ValueError(f"Milestone {milestone_id} does not belong to this goal")
        elif kind != ProgressEventKind.NOTE:
            raise ValueError("This tool supports absolute, delta, milestone_completed, or note")
        if kind == ProgressEventKind.NOTE and not note:
            raise ValueError("Note-only progress requires note text")
        event = ProgressEvent(
            kind=kind,
            value=value,
            resulting_value=resulting_value,
            milestone_id=milestone_id,
            note=note,
        )
        updated = Goal.model_validate(
            {
                **original.model_dump(),
                "metric": metric,
                "milestones": milestones,
                "progress": [*original.progress, event],
                "updated_at": utc_now(),
            }
        )
        collection = [updated if goal.id == goal_id else goal for goal in store.goals]
        saved = self.goals.save_goals(
            SaveGoalsRequest(
                goals=collection,
                expected_revision=store.revision,
                reason=f"Record progress for {original.title}",
            )
        )
        self.sync_service.mark_stale(saved.revision)
        return ProgressOutput(
            revision=saved.revision,
            goal=self._summary(updated, self._today()),
            event_id=event.id,
            completion_suggested=self._target_reached(updated),
            message=f"Recorded progress for '{updated.title}'. Word dashboard sync is pending.",
        )

    @traceable(name="goal-agent.mcp.review-context", run_type="tool")
    def review_context(
        self,
        *,
        due_within_days: int = 14,
        inactive_days: int = 14,
    ) -> ReviewContextOutput:
        result = self.goals.get_goals(
            GetGoalsRequest(statuses=[GoalStatus.ACTIVE, GoalStatus.PAUSED])
        )
        today = self._today()
        inactive_cutoff = utc_now() - timedelta(days=inactive_days)
        candidates: list[ReviewGoal] = []
        for goal in result.goals:
            reasons: list[str] = []
            if goal.is_overdue(today):
                reasons.append("overdue")
            elif goal.target_date <= today + timedelta(days=due_within_days):
                reasons.append("due soon")
            latest = max((event.occurred_at for event in goal.progress), default=None)
            if latest is None or latest < inactive_cutoff:
                reasons.append("no recent progress")
            if goal.status == GoalStatus.PAUSED:
                reasons.append("paused")
            if reasons:
                candidates.append(
                    ReviewGoal(
                        goal=self._summary(goal, today),
                        review_reasons=reasons,
                        recent_updates=[
                            event.note or f"{event.kind.value}: {event.value}"
                            for event in goal.progress[-5:]
                        ],
                    )
                )
        candidates.sort(
            key=lambda item: (
                0 if "overdue" in item.review_reasons else 1,
                item.goal.target_date,
                item.goal.title.lower(),
            )
        )
        return ReviewContextOutput(
            revision=result.revision,
            candidates=candidates,
            recent_memory_summaries=[item.narrative for item in self.memories.list_all()[:5]],
        )

    @traceable(name="goal-agent.mcp.save-reflection", run_type="tool")
    def save_reflection(
        self,
        *,
        narrative: str,
        confirmed: bool,
        goal_ids: list[UUID] | None = None,
        decisions: list[str] | None = None,
        commitments: list[str] | None = None,
        progress_reported: list[str] | None = None,
        obstacles: list[str] | None = None,
        lessons: list[str] | None = None,
        requested_follow_ups: list[str] | None = None,
        stable_preferences: list[str] | None = None,
    ) -> ReflectionOutput:
        self._require_confirmation(confirmed)
        now = utc_now()
        selected_ids = goal_ids or []
        store = self.goals.repository.load()
        titles = [goal.title for goal in store.goals if goal.id in set(selected_ids)]
        summary = ConversationSummary(
            session_id=uuid4(),
            started_at=now,
            ended_at=now,
            goal_ids=selected_ids,
            goal_titles=titles,
            decisions=decisions or [],
            commitments=commitments or [],
            progress_reported=progress_reported or [],
            obstacles=obstacles or [],
            lessons=lessons or [],
            requested_follow_ups=requested_follow_ups or [],
            stable_preferences=stable_preferences or [],
            narrative=narrative,
        )
        self.memories.save(summary)
        return ReflectionOutput(
            session_id=summary.session_id,
            saved_at=now.date(),
            message="Saved the confirmed reflection to long-term memory.",
        )

    @traceable(name="goal-agent.mcp.sync-document", run_type="tool")
    def sync_document(self, *, confirmed: bool) -> SyncOutput:
        self._require_confirmation(confirmed)
        state = self.sync_service.sync()
        if not state.document_path:
            raise RuntimeError("Word synchronization completed without a document path")
        return SyncOutput(
            revision=state.last_synced_revision,
            document_path=state.document_path,
            synchronized=not state.stale,
        )

    def _today(self) -> date:
        return utc_now().astimezone(ZoneInfo(self.timezone)).date()

    @staticmethod
    def _require_confirmation(confirmed: bool) -> None:
        if not confirmed:
            raise ValueError("Show the proposed write to the user and obtain explicit confirmation first")

    @staticmethod
    def _find(goals: list[Goal], goal_id: UUID) -> Goal:
        for goal in goals:
            if goal.id == goal_id:
                return goal
        raise ValueError(f"Goal {goal_id} was not found. Call list_goals and use an exact ID.")

    @staticmethod
    def _metric(
        *,
        metric_type: MetricType,
        baseline: Decimal | None,
        current: Decimal | None,
        target: Decimal | None,
        unit: str | None,
        direction: MetricDirection | None,
    ) -> SuccessMetric:
        if metric_type == MetricType.NUMERIC:
            return SuccessMetric(
                type=metric_type,
                baseline=baseline,
                current=current if current is not None else baseline,
                target=target,
                unit=unit,
                direction=direction,
            )
        return SuccessMetric(type=metric_type)

    @staticmethod
    def _target_reached(goal: Goal) -> bool:
        if goal.metric.type == MetricType.NUMERIC:
            current = goal.metric.current
            target = goal.metric.target
            direction = goal.metric.direction
            if current is None or target is None or direction is None:
                return False
            return current >= target if direction == MetricDirection.INCREASE else current <= target
        if goal.metric.type == MetricType.MILESTONE:
            return bool(goal.milestones) and all(item.completed for item in goal.milestones)
        return goal.status == GoalStatus.COMPLETED

    @staticmethod
    def _summary(goal: Goal, today: date) -> GoalSummary:
        ratio = goal.metric.progress_ratio()
        percentage = None
        if ratio is not None:
            percentage = (ratio * Decimal(100)).quantize(Decimal("0.1"))
        return GoalSummary(
            id=goal.id,
            title=goal.title,
            outcome=goal.outcome,
            status=goal.status,
            target_date=goal.target_date,
            tags=goal.tags,
            metric_type=goal.metric.type,
            current=goal.metric.current,
            target=goal.metric.target,
            unit=goal.metric.unit,
            progress_percent=percentage,
            overdue=goal.is_overdue(today),
            archived=goal.archive is not None,
        )

