from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from goal_agent.models import ConversationSummary
from goal_agent.storage import CorruptStoreError, atomic_write_model


class MemoryRepository:
    """One validated JSON file per summarized conversation session."""

    def __init__(self, sessions_dir: Path) -> None:
        self.sessions_dir = sessions_dir

    def save(self, summary: ConversationSummary) -> Path:
        destination = self.sessions_dir / f"{summary.session_id}.json"
        atomic_write_model(destination, summary)
        return destination

    def get(self, session_id: UUID) -> ConversationSummary:
        path = self.sessions_dir / f"{session_id}.json"
        try:
            return ConversationSummary.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            raise CorruptStoreError(f"Could not read memory {session_id}: {exc}") from exc

    def delete(self, session_id: UUID) -> bool:
        path = self.sessions_dir / f"{session_id}.json"
        if not path.exists():
            return False
        path.unlink()
        return True

    def list_all(self) -> list[ConversationSummary]:
        if not self.sessions_dir.exists():
            return []
        summaries: list[ConversationSummary] = []
        for path in self.sessions_dir.glob("*.json"):
            try:
                summaries.append(
                    ConversationSummary.model_validate_json(path.read_text(encoding="utf-8"))
                )
            except (OSError, ValidationError):
                continue
        return sorted(summaries, key=lambda item: item.ended_at, reverse=True)

    def relevant(
        self,
        *,
        goal_ids: set[UUID] | None = None,
        tags: set[str] | None = None,
        keywords: set[str] | None = None,
        recent_count: int = 5,
        limit: int = 10,
    ) -> list[ConversationSummary]:
        goal_ids = goal_ids or set()
        tags = {tag.lower() for tag in (tags or set())}
        keywords = {word.lower() for word in (keywords or set()) if word.strip()}
        all_summaries = self.list_all()
        selected: dict[UUID, ConversationSummary] = {
            item.session_id: item for item in all_summaries[:recent_count]
        }
        for item in all_summaries[recent_count:]:
            haystack = " ".join(
                [item.narrative, *item.goal_titles, *item.tags, *item.decisions]
            ).lower()
            matches = bool(goal_ids.intersection(item.goal_ids))
            matches = matches or bool(tags.intersection(tag.lower() for tag in item.tags))
            matches = matches or any(word in haystack for word in keywords)
            if matches:
                selected[item.session_id] = item
            if len(selected) >= limit:
                break
        return sorted(selected.values(), key=lambda item: item.ended_at, reverse=True)[:limit]

