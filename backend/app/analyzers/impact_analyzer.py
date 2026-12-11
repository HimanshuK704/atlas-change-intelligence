from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from app.models.codebase import (
    CodebaseModel,
    Entity,
    RelationshipType,
)


@dataclass(frozen=True)
class ImpactResult:
    changed_entity: Entity
    directly_affected: list[Entity]
    indirectly_affected: list[Entity]


class ImpactAnalyzer:
    """Finds entities that may be affected by a changed entity."""

    _DEPENDENCY_RELATIONSHIPS = {
        RelationshipType.CALLS,
        RelationshipType.IMPORTS,
        RelationshipType.INHERITS,
        RelationshipType.TESTS,
        RelationshipType.DOCUMENTS,
        RelationshipType.RENDERS,
        RelationshipType.PASSES_PROPS,
        RelationshipType.USES_HOOK,
        RelationshipType.USES_TEMPLATE,
        RelationshipType.BINDS,
        RelationshipType.INJECTS,
        RelationshipType.STYLES,
    }

    def analyze(
        self,
        model: CodebaseModel,
        changed_entity_id: str,
    ) -> ImpactResult:
        changed_entity = model.get_entity(changed_entity_id)

        if changed_entity is None:
            raise ValueError(
                f"Unknown entity: {changed_entity_id}"
            )

        direct_ids = self._find_direct_dependents(
            model,
            changed_entity_id,
        )

        indirect_ids = self._traverse_dependents(
            model,
            direct_ids,
            excluded={changed_entity_id},
        )

        return ImpactResult(
            changed_entity=changed_entity,
            directly_affected=[
                model.entities[entity_id]
                for entity_id in direct_ids
                if entity_id in model.entities
            ],
            indirectly_affected=[
                model.entities[entity_id]
                for entity_id in indirect_ids
                if entity_id in model.entities
                and entity_id not in direct_ids
            ],
        )

    def _find_direct_dependents(
        self,
        model: CodebaseModel,
        entity_id: str,
    ) -> list[str]:
        dependents = []

        for relationship in model.relationships:
            if relationship.target_entity_id != entity_id:
                continue

            if relationship.type in self._DEPENDENCY_RELATIONSHIPS:
                dependents.append(relationship.source_entity_id)

        return self._unique(dependents)

    def _traverse_dependents(
        self,
        model: CodebaseModel,
        starting_ids: list[str],
        excluded: set[str],
    ) -> list[str]:
        queue = deque(starting_ids)
        visited = set(excluded)
        result = []

        while queue:
            current_id = queue.popleft()

            if current_id in visited:
                continue

            visited.add(current_id)

            for relationship in model.relationships:
                if relationship.target_entity_id != current_id:
                    continue

                if relationship.type not in self._DEPENDENCY_RELATIONSHIPS:
                    continue

                source_id = relationship.source_entity_id

                if source_id in visited:
                    continue

                queue.append(source_id)
                result.append(source_id)

        return self._unique(result)

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))
