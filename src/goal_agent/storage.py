from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError

from goal_agent.models import Goal, GoalStore, utc_now


class StorageError(RuntimeError):
    """Base class for durable-state errors."""


class StaleRevisionError(StorageError):
    """Raised when a caller tries to save over a newer store revision."""


class CorruptStoreError(StorageError):
    """Raised when persisted JSON cannot be validated."""


ModelT = TypeVar("ModelT", bound=BaseModel)


def atomic_write_model(path: Path, model: BaseModel) -> None:
    """Write a Pydantic model through a validated same-directory temporary file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(model.model_dump_json(indent=2))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        model.__class__.model_validate_json(temporary.read_text(encoding="utf-8"))
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


class GoalRepository:
    """Versioned JSON goal store with optimistic concurrency and rotating backups."""

    def __init__(self, path: Path, backups_dir: Path, backup_count: int = 5) -> None:
        self.path = path
        self.backups_dir = backups_dir
        self.backup_count = backup_count
        self._lock = threading.RLock()

    def load(self) -> GoalStore:
        with self._lock:
            if not self.path.exists():
                return GoalStore()
            try:
                raw = self.path.read_text(encoding="utf-8")
                data = json.loads(raw)
                data = self._migrate(data)
                return GoalStore.model_validate(data)
            except (OSError, json.JSONDecodeError, ValidationError, ValueError) as exc:
                raise CorruptStoreError(f"Could not read {self.path}: {exc}") from exc

    def save(
        self,
        goals: list[Goal],
        *,
        expected_revision: int,
        reason: str,
    ) -> GoalStore:
        if not reason.strip():
            raise StorageError("A save reason is required")
        with self._lock:
            current = self.load()
            if current.revision != expected_revision:
                raise StaleRevisionError(
                    f"Expected revision {expected_revision}, found {current.revision}. "
                    "Reload goals before saving."
                )
            now = utc_now()
            candidate = GoalStore(
                schema_version=1,
                revision=current.revision + 1,
                created_at=current.created_at,
                updated_at=now,
                goals=goals,
            )
            self._backup_current(current)
            atomic_write_model(self.path, candidate)
            return candidate

    def _backup_current(self, current: GoalStore) -> None:
        if not self.path.exists():
            return
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        destination = self.backups_dir / f"goals-r{current.revision}-{stamp}.json"
        shutil.copy2(self.path, destination)
        backups = sorted(
            self.backups_dir.glob("goals-r*.json"),
            key=lambda item: item.stat().st_mtime_ns,
            reverse=True,
        )
        for expired in backups[self.backup_count :]:
            expired.unlink()

    @staticmethod
    def _migrate(data: object) -> dict[str, object]:
        if not isinstance(data, dict):
            raise ValueError("Goal store root must be an object")
        version = data.get("schema_version", 1)
        if version != 1:
            raise ValueError(f"Unsupported goal store schema version: {version}")
        return data


class ModelFileRepository(Generic[ModelT]):
    """Small validated JSON repository used for preferences and projection state."""

    def __init__(self, path: Path, model_type: type[ModelT], default_factory: type[ModelT]) -> None:
        self.path = path
        self.model_type = model_type
        self.default_factory = default_factory

    def load(self) -> ModelT:
        if not self.path.exists():
            return self.default_factory()
        try:
            return self.model_type.model_validate_json(self.path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            raise CorruptStoreError(f"Could not read {self.path}: {exc}") from exc

    def save(self, value: ModelT) -> None:
        atomic_write_model(self.path, value)


