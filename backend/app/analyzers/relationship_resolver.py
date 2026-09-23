from __future__ import annotations

from app.models.codebase import (
    CodebaseModel,
    EntityType,
    RelationshipType,
)


class RelationshipResolver:
    """Resolves symbolic relationships to concrete codebase entities."""

    def resolve(self, model: CodebaseModel) -> CodebaseModel:
        for relationship in model.relationships:
            if relationship.type in {
                RelationshipType.CALLS,
                RelationshipType.TESTS,
            }:
                self._resolve_symbol_relationship(model, relationship)

            elif relationship.type == RelationshipType.IMPORTS:
                self._resolve_import_relationship(model, relationship)

        return model

    def _resolve_symbol_relationship(
        self,
        model: CodebaseModel,
        relationship,
    ) -> None:
        target_id = relationship.target_entity_id

        if not target_id.startswith("symbol:"):
            return

        symbol = target_id.removeprefix("symbol:")

        candidates = [
            entity
            for entity in model.entities.values()
            if entity.type
            in {
                EntityType.CLASS,
                EntityType.METHOD,
                EntityType.FUNCTION,
                EntityType.TEST,
            }
            and entity.name == symbol
        ]

        if not candidates and "." in symbol:
            short_name = symbol.split(".")[-1]

            candidates = [
                entity
                for entity in model.entities.values()
                if entity.type
                in {
                    EntityType.CLASS,
                    EntityType.METHOD,
                    EntityType.FUNCTION,
                    EntityType.TEST,
                }
                and entity.name == short_name
            ]

        if not candidates:
            return

        target = candidates[0]

        relationship.target_entity_id = target.id

    def _resolve_import_relationship(
        self,
        model: CodebaseModel,
        relationship,
    ) -> None:
        target_id = relationship.target_entity_id

        if not target_id.startswith("module:"):
            return

        module_name = target_id.removeprefix("module:")

        candidates = [
            entity
            for entity in model.entities.values()
            if entity.type == EntityType.MODULE
            and (
                entity.name == module_name
                or entity.name.replace(".", "/") == module_name
            )
        ]

        if not candidates:
            return

        relationship.target_entity_id = candidates[0].id
