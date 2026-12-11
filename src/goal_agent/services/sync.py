from __future__ import annotations

from dataclasses import dataclass

from goal_agent.models import PresentationPreferences, ProjectionState, utc_now
from goal_agent.services.formatting import DashboardRenderer, LayoutPlan
from goal_agent.services.goals import GetGoalsRequest, GoalService
from goal_agent.services.word_document import WordDashboardWriter
from goal_agent.storage import ModelFileRepository


@dataclass(slots=True)
class DocumentSyncService:
    goals: GoalService
    projection: ModelFileRepository[ProjectionState]
    preferences: ModelFileRepository[PresentationPreferences]
    writer: WordDashboardWriter

    def mark_stale(self, revision: int) -> None:
        state = self.projection.load()
        state.stale = True
        state.last_error = None
        self.projection.save(state)

    def sync(self, layout: LayoutPlan | None = None) -> ProjectionState:
        result = self.goals.get_goals(GetGoalsRequest(include_archived=True))
        state = self.projection.load()
        prefs = self.preferences.load()
        if layout is None:
            layout = LayoutPlan.model_validate(state.layout_plan or {})
        now = utc_now()
        rendered = DashboardRenderer(prefs, layout).render(result.goals, result.revision, now)
        try:
            path = self.writer.replace_document(rendered, prefs.accent_color)
        except Exception as exc:
            state.stale = True
            state.last_error = f"{type(exc).__name__}: {exc}"
            self.projection.save(state)
            raise
        state.document_path = str(path.resolve())
        state.folder_id = None
        state.document_id = None
        state.document_url = None
        state.last_synced_revision = result.revision
        state.last_synced_at = now
        state.stale = False
        state.last_error = None
        state.layout_plan = layout.model_dump(mode="json")
        self.projection.save(state)
        return state

