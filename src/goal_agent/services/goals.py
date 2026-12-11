from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from goal_agent.models import Goal, GoalStatus, GoalStore
from goal_agent.storage import GoalRepository


class GetGoalsRequest(BaseModel):
    statuses: list[GoalStatus] | None = None
    tags: list[str] | None = None
    goal_ids: list[UUID] | None = None
    include_archived: bool = False


class GetGoalsResult(BaseModel):
    revision: int
    goals: list[Goal]


class SaveGoalsRequest(BaseModel):
    goals: list[Goal]
    expected_revision: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=500)
    confirmed_purge_titles: list[str] = Field(default_factory=list)


class SaveGoalsResult(BaseModel):
    revision: int
    saved_at: datetime
    goal_count: int


@dataclass(slots=True)
class GoalService:
    repository: GoalRepository

    def get_goals(self, request: GetGoalsRequest | None = None) -> GetGoalsResult:
        request = request or GetGoalsRequest()
        store = self.repository.load()
        statuses = set(request.statuses or [])
        tags = {tag.strip().lower() for tag in (request.tags or [])}
        goal_ids = set(request.goal_ids or [])
        matches: list[Goal] = []
        for goal in store.goals:
            if goal.archive is not None and not request.include_archived:
                continue
            if statuses and goal.status not in statuses:
                continue
            if tags and not tags.intersection(goal.tags):
                continue
            if goal_ids and goal.id not in goal_ids:
                continue
            matches.append(goal)
        matches.sort(key=lambda goal: (goal.target_date, goal.title.lower(), str(goal.id)))
        return GetGoalsResult(revision=store.revision, goals=matches)

    def save_goals(self, request: SaveGoalsRequest) -> SaveGoalsResult:
        current = self.repository.load()
        old_by_id = {goal.id: goal for goal in current.goals}
        new_by_id = {goal.id: goal for goal in request.goals}
        removed = [goal for goal_id, goal in old_by_id.items() if goal_id not in new_by_id]
        confirmed = set(request.confirmed_purge_titles)
        missing_confirmation = [goal.title for goal in removed if goal.title not in confirmed]
        if missing_confirmation:
            raise ValueError(
                "Purging goals requires exact title confirmation for: "
                + ", ".join(sorted(missing_confirmation))
            )
        for goal_id in old_by_id.keys() & new_by_id.keys():
            before = old_by_id[goal_id]
            after = new_by_id[goal_id]
            if after.progress[: len(before.progress)] != before.progress:
                raise ValueError(f"Progress history for '{before.title}' is append-only")
            if after.revisions[: len(before.revisions)] != before.revisions:
                raise ValueError(f"Revision history for '{before.title}' is append-only")
            definition_before = self._definition_snapshot(before)
            definition_after = self._definition_snapshot(after)
            if definition_before != definition_after and len(after.revisions) <= len(before.revisions):
                raise ValueError(
                    f"A meaningful edit to '{before.title}' requires a new goal revision"
                )
        store = self.repository.save(
            request.goals,
            expected_revision=request.expected_revision,
            reason=request.reason,
        )
        return SaveGoalsResult(
            revision=store.revision,
            saved_at=store.updated_at,
            goal_count=len(store.goals),
        )

    @staticmethod
    def _definition_snapshot(goal: Goal) -> dict[str, object]:
        snapshot = goal.model_dump(
            exclude={"metric", "milestones", "progress", "revisions", "updated_at", "completed_at"}
        )
        snapshot["metric"] = goal.metric.model_dump(exclude={"current"})
        snapshot["milestones"] = [
            item.model_dump(exclude={"completed", "completed_at"}) for item in goal.milestones
        ]
        return snapshot

