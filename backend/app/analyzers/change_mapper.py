from __future__ import annotations

from dataclasses import dataclass

from app.analyzers.git_analyzer import ChangedFile, LineChange
from app.models.codebase import CodebaseModel, Entity, EntityType


@dataclass(frozen=True)
class ChangedEntity:
    entity: Entity
    change_type: str
    evidence: str


class ChangeMapper:
    """Map changes against the snapshot in which the changed code exists."""

    def map_changes(
        self,
        model: CodebaseModel,
        changed_files: list[ChangedFile],
        line_changes: list[LineChange],
        base_model: CodebaseModel | None = None,
    ) -> list[ChangedEntity]:
        results: list[ChangedEntity] = []

        for changed_file in changed_files:
            file_line_changes = [
                change
                for change in line_changes
                if change.path == changed_file.path
            ]

            for line_change in file_line_changes:
                is_deletion = line_change.change_type == "deleted"
                source_model = base_model if is_deletion else model

                if source_model is None:
                    continue

                file_entities = [
                    entity
                    for entity in source_model.entities.values()
                    if entity.file_path == changed_file.path
                ]

                if line_change.line_count <= 0:
                    continue

                start_line = line_change.start_line
                end_line = start_line + line_change.line_count - 1

                affected = self._entities_in_range(
                    file_entities,
                    start_line,
                    end_line,
                )

                for entity in affected:
                    results.append(
                        ChangedEntity(
                            entity=entity,
                            change_type=line_change.change_type,
                            evidence=(
                                f"Git {line_change.change_type} in "
                                f"{changed_file.path}:{start_line}-{end_line}"
                            ),
                        )
                    )

            # For a file-level change without line-level detail, map only
            # the file entity in the appropriate snapshot.
            if not file_line_changes:
                source_model = (
                    base_model
                    if changed_file.status == "deleted"
                    else model
                )
                if source_model is None:
                    continue

                for entity in source_model.entities.values():
                    if (
                        entity.file_path == changed_file.path
                        and entity.type == EntityType.FILE
                    ):
                        results.append(
                            ChangedEntity(
                                entity=entity,
                                change_type=changed_file.status,
                                evidence=f"Git file change: {changed_file.path}",
                            )
                        )

        return self._unique(results)

    @staticmethod
    def _entities_in_range(
        entities: list[Entity],
        start_line: int,
        end_line: int,
    ) -> list[Entity]:
        matches = []

        for entity in entities:
            if entity.line_start is None:
                continue

            entity_end = entity.line_end or entity.line_start

            if entity.line_start <= end_line and entity_end >= start_line:
                matches.append(entity)

        return sorted(
            matches,
            key=lambda entity: (
                (entity.line_end or entity.line_start or 0)
                - (entity.line_start or 0)
            ),
        )

    @staticmethod
    def _unique(changes: list[ChangedEntity]) -> list[ChangedEntity]:
        by_entity: dict[str, ChangedEntity] = {}
        evidence_by_entity: dict[str, list[str]] = {}

        for change in changes:
            entity_id = change.entity.id

            if entity_id not in by_entity:
                by_entity[entity_id] = change
                evidence_by_entity[entity_id] = [change.evidence]
            elif change.evidence not in evidence_by_entity[entity_id]:
                evidence_by_entity[entity_id].append(change.evidence)

        return [
            ChangedEntity(
                entity=change.entity,
                change_type=change.change_type,
                evidence="; ".join(evidence_by_entity[entity_id]),
            )
            for entity_id, change in by_entity.items()
        ]