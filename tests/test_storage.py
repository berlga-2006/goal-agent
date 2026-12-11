from __future__ import annotations

from pathlib import Path

import pytest

from goal_agent.models import Goal
from goal_agent.storage import GoalRepository, StaleRevisionError


def repository(tmp_path: Path, backup_count: int = 5) -> GoalRepository:
    return GoalRepository(tmp_path / "goals.json", tmp_path / "backups", backup_count)


def test_empty_repository_starts_at_revision_zero(tmp_path: Path) -> None:
    assert repository(tmp_path).load().revision == 0


def test_save_advances_revision_and_round_trips(tmp_path: Path, sample_goal: Goal) -> None:
    repo = repository(tmp_path)
    saved = repo.save([sample_goal], expected_revision=0, reason="create goal")
    assert saved.revision == 1
    assert repo.load().goals == [sample_goal]
    assert not list(tmp_path.glob(".goals.json.*.tmp"))


def test_stale_revision_is_rejected(tmp_path: Path, sample_goal: Goal) -> None:
    repo = repository(tmp_path)
    repo.save([sample_goal], expected_revision=0, reason="create goal")
    with pytest.raises(StaleRevisionError):
        repo.save([], expected_revision=0, reason="stale update")


def test_backups_rotate(tmp_path: Path, sample_goal: Goal) -> None:
    repo = repository(tmp_path, backup_count=2)
    revision = 0
    for index in range(4):
        saved = repo.save([sample_goal], expected_revision=revision, reason=f"save {index}")
        revision = saved.revision
    assert len(list((tmp_path / "backups").glob("goals-r*.json"))) == 2

