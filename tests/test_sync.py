from __future__ import annotations

from pathlib import Path

from docx import Document

from goal_agent.models import PresentationPreferences, ProjectionState
from goal_agent.services.goals import GoalService, SaveGoalsRequest
from goal_agent.services.sync import DocumentSyncService
from goal_agent.services.word_document import WordDashboardWriter
from goal_agent.storage import GoalRepository, ModelFileRepository


class FailingWordWriter:
    def replace_document(self, rendered, accent):
        raise PermissionError("Close the Word document before synchronizing")


def test_sync_updates_projection_state(tmp_path: Path, sample_goal) -> None:
    goals = GoalService(GoalRepository(tmp_path / "goals.json", tmp_path / "backups"))
    goals.save_goals(SaveGoalsRequest(goals=[sample_goal], expected_revision=0, reason="seed"))
    projection = ModelFileRepository(tmp_path / "state.json", ProjectionState, ProjectionState)
    preferences = ModelFileRepository(
        tmp_path / "preferences.json",
        PresentationPreferences,
        PresentationPreferences,
    )
    projection.save(
        ProjectionState(
            folder_id="legacy-folder",
            document_id="legacy-document",
            document_url="https://docs.example.test/legacy",
        )
    )
    document_path = tmp_path / "My Goals Dashboard.docx"
    service = DocumentSyncService(
        goals,
        projection,
        preferences,
        WordDashboardWriter(document_path),
    )
    state = service.sync()
    assert state.stale is False
    assert state.last_synced_revision == 1
    assert state.document_path == str(document_path.resolve())
    assert state.folder_id is None
    assert state.document_id is None
    assert state.document_url is None
    assert document_path.exists()
    document = Document(document_path)
    visible_text = "\n".join(
        [paragraph.text for paragraph in document.paragraphs]
        + [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    )
    assert sample_goal.title in visible_text
    assert document.core_properties.title == "My Goals Dashboard"
    assert not list(tmp_path.glob(".*.docx"))


def test_sync_failure_marks_projection_stale_without_losing_goal(tmp_path: Path, sample_goal) -> None:
    goals = GoalService(GoalRepository(tmp_path / "goals.json", tmp_path / "backups"))
    goals.save_goals(SaveGoalsRequest(goals=[sample_goal], expected_revision=0, reason="seed"))
    projection = ModelFileRepository(tmp_path / "state.json", ProjectionState, ProjectionState)
    preferences = ModelFileRepository(
        tmp_path / "preferences.json", PresentationPreferences, PresentationPreferences
    )
    service = DocumentSyncService(goals, projection, preferences, FailingWordWriter())
    import pytest

    with pytest.raises(PermissionError):
        service.sync()
    assert projection.load().stale is True
    assert goals.repository.load().goals == [sample_goal]


