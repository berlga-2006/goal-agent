from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from goal_agent.memory import MemoryRepository
from goal_agent.models import ConversationSummary, Goal, GoalStore, utc_now
from goal_agent.services.goals import GoalService, SaveGoalsRequest


class PortableArchive(BaseModel):
    schema_version: Literal[1] = 1
    exported_at: datetime
    goal_store: GoalStore
    memories: list[ConversationSummary]


class ImportPreview(BaseModel):
    additions: list[str]
    updates: list[str]
    conflicts: list[str]
    removals: list[str]
    memory_count: int


class PortabilityService:
    def __init__(self, goals: GoalService, memories: MemoryRepository) -> None:
        self.goals = goals
        self.memories = memories

    def export(self, destination: Path) -> PortableArchive:
        store = self.goals.repository.load()
        archive = PortableArchive(
            exported_at=utc_now(),
            goal_store=store,
            memories=self.memories.list_all(),
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(archive.model_dump_json(indent=2) + "\n", encoding="utf-8")
        return archive

    def load(self, source: Path) -> PortableArchive:
        return PortableArchive.model_validate_json(source.read_text(encoding="utf-8"))

    def preview(self, archive: PortableArchive, mode: Literal["replace", "merge"]) -> ImportPreview:
        current = self.goals.repository.load()
        current_by_id = {item.id: item for item in current.goals}
        incoming_by_id = {item.id: item for item in archive.goal_store.goals}
        additions = [item.title for key, item in incoming_by_id.items() if key not in current_by_id]
        updates: list[str] = []
        conflicts: list[str] = []
        for key in current_by_id.keys() & incoming_by_id.keys():
            if current_by_id[key] != incoming_by_id[key]:
                conflicts.append(incoming_by_id[key].title)
            else:
                updates.append(incoming_by_id[key].title)
        removals = []
        if mode == "replace":
            removals = [item.title for key, item in current_by_id.items() if key not in incoming_by_id]
        return ImportPreview(
            additions=sorted(additions),
            updates=sorted(updates),
            conflicts=sorted(conflicts),
            removals=sorted(removals),
            memory_count=len(archive.memories),
        )

    def apply(
        self,
        archive: PortableArchive,
        *,
        mode: Literal["replace", "merge"],
        overwrite_conflicts: bool,
    ) -> int:
        current = self.goals.repository.load()
        if mode == "replace":
            goals = archive.goal_store.goals
        else:
            merged: dict[object, Goal] = {item.id: item for item in current.goals}
            for incoming in archive.goal_store.goals:
                if incoming.id in merged and merged[incoming.id] != incoming and not overwrite_conflicts:
                    continue
                merged[incoming.id] = incoming
            goals = list(merged.values())
        result = self.goals.repository.save(
            goals,
            expected_revision=current.revision,
            reason=f"{mode} import",
        )
        if mode == "replace":
            for existing in self.memories.list_all():
                self.memories.delete(existing.session_id)
        for summary in archive.memories:
            self.memories.save(summary)
        return result.revision

