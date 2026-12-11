from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from goal_agent.memory import MemoryRepository
from goal_agent.models import ConversationSummary, utc_now


def test_memory_round_trip_and_relevance(tmp_path: Path) -> None:
    repository = MemoryRepository(tmp_path / "sessions")
    goal_id = uuid4()
    older = ConversationSummary(
        session_id=uuid4(),
        started_at=utc_now() - timedelta(days=10),
        ended_at=utc_now() - timedelta(days=10),
        goal_ids=[goal_id],
        goal_titles=["Thesis"],
        tags=["school"],
        narrative="Discussed the thesis research goal.",
    )
    recent = ConversationSummary(
        session_id=uuid4(),
        started_at=utc_now(),
        narrative="Reviewed exercise progress.",
    )
    repository.save(older)
    repository.save(recent)
    relevant = repository.relevant(goal_ids={goal_id}, recent_count=1)
    assert {item.session_id for item in relevant} == {older.session_id, recent.session_id}
    assert repository.delete(older.session_id)
    assert not repository.delete(older.session_id)

