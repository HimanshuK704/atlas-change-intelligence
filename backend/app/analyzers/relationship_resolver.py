from __future__ import annotations

from app.models.codebase import (
    CodebaseModel,
    EntityType,
    RelationshipType,
)


class RelationshipResolver:
    """Resolve symbolic relationships only when the target is unambiguous."""

    SYMBOL_TYPES = {
        EntityType.CLASS,
        EntityType.METHOD,
        EntityType.FUNCTION,
        EntityType.TEST,
    }

    def resolve(self, model: CodebaseModel) -> CodebaseModel:
        for relationship in model.relationships:
            if relationship.type in {
                RelationshipType.CALLS,
                RelationshipType.TESTS,
            }:
                self._resolve_symbol_relationship(model, relationship)

            elif relationship.type == RelationshipType.INHERITS:
                self._resolve_inheritance_relationship(model, relationship)

            elif relationship.type == RelationshipType.IMPORTS:
                self._resolve_import_relationship(model, relationship)

        return model

    def _resolve_symbol_relationship(self, model, relationship) -> None:
        target_id = relationship.target_entity_id
        if not target_id.startswith("symbol:"):
            return

        symbol = target_id.removeprefix("symbol:")

        candidates = [
            entity
            for entity in model.entities.values()
            if entity.type in self.SYMBOL_TYPES and entity.name == symbol
        ]

        # A dotted call such as payment.process_payment may be reduced
        # to its final name only when that name identifies one entity.
        if not candidates and "." in symbol:
            short_name = symbol.rsplit(".", 1)[-1]
            candidates = [
                entity
                for entity in model.entities.values()
                if entity.type in self.SYMBOL_TYPES
                and entity.name == short_name
            ]

        target = self._only_candidate(candidates)
        if target is not None:
            relationship.target_entity_id = target.id

    def _resolve_inheritance_relationship(self, model, relationship) -> None:
        target_id = relationship.target_entity_id
        if not target_id.startswith("symbol:"):
            return

        base_name = target_id.removeprefix("symbol:")
        candidates = [
            entity
            for entity in model.entities.values()
            if entity.type == EntityType.CLASS and entity.name == base_name
        ]

        if not candidates and "." in base_name:
            short_name = base_name.rsplit(".", 1)[-1]
            candidates = [
                entity
                for entity in model.entities.values()
                if entity.type == EntityType.CLASS and entity.name == short_name
            ]

        target = self._only_candidate(candidates)
        if target is not None:
            relationship.target_entity_id = target.id

    def _resolve_import_relationship(self, model, relationship) -> None:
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

        target = self._only_candidate(candidates)
        if target is not None:
            relationship.target_entity_id = target.id

    @staticmethod
    def _only_candidate(candidates):
        """Return a match only when exactly one candidate exists."""
        return candidates[0] if len(candidates) == 1 else None