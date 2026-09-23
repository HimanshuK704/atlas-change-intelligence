from __future__ import annotations

from dataclasses import dataclass

from app.analyzers.git_analyzer import ChangedFile, LineChange
from app.models.codebase import CodebaseModel, Entity


@dataclass(frozen=True)
class ChangedEntity:
    entity: Entity
    change_type: str
    evidence: str


class ChangeMapper:
    """Maps Git changes to entities in the ATLAS codebase model."""

    def map_changes(
        self,
        model: CodebaseModel,
        changed_files: list[ChangedFile],
        line_changes: list[LineChange],
    ) -> list[ChangedEntity]:
        results: list[ChangedEntity] = []

        for changed_file in changed_files:
            file_entities = [
                entity
                for entity in model.entities.values()
                if entity.file_path == changed_file.path
            ]

            file_line_changes = [
                change
                for change in line_changes
                if change.path == changed_file.path
            ]

            if not file_line_changes:
                file_line_changes = [
                    LineChange(
                        path=changed_file.path,
                        start_line=1,
                        line_count=1,
                        change_type=changed_file.status,
                    )
                ]

            for line_change in file_line_changes:
                affected = self._entities_at_location(
                    file_entities,
                    line_change.start_line,
                )

                if not affected:
                    affected = [
                        entity
                        for entity in file_entities
                        if entity.file_path == changed_file.path
                        and entity.line_start is not None
                    ]

                for entity in affected:
                    results.append(
                        ChangedEntity(
                            entity=entity,
                            change_type=changed_file.status,
                            evidence=(
                                f"Git change in {changed_file.path}:"
                                f"{line_change.start_line}"
                            ),
                        )
                    )

        return self._unique(results)

    @staticmethod
    def _entities_at_location(
        entities: list[Entity],
        line: int,
    ) -> list[Entity]:
        matches = []

        for entity in entities:
            if entity.line_start is None:
                continue

            line_end = entity.line_end or entity.line_start

            if entity.line_start <= line <= line_end:
                matches.append(entity)

        return sorted(
            matches,
            key=lambda entity: (
                (entity.line_end or entity.line_start or 0)
                - (entity.line_start or 0)
            ),
        )

    @staticmethod
    def _unique(
        changes: list[ChangedEntity],
    ) -> list[ChangedEntity]:
        seen: set[str] = set()
        results = []

        for change in changes:
            if change.entity.id in seen:
                continue

            seen.add(change.entity.id)
            results.append(change)

        return results