from __future__ import annotations

from pathlib import PurePosixPath

from app.models.codebase import (
    CodebaseModel,
    EntityType,
    RelationshipType,
)


class RelationshipResolver:
    """Resolve symbolic relationships only when evidence is unambiguous."""

    SYMBOL_TYPES = {
        EntityType.CLASS,
        EntityType.METHOD,
        EntityType.FUNCTION,
        EntityType.TEST,
        EntityType.REACT_COMPONENT,
        EntityType.ANGULAR_COMPONENT,
        EntityType.ANGULAR_SERVICE,
    }

    def resolve(self, model: CodebaseModel) -> CodebaseModel:
        # Resolve imports first so calls can use imported-module context.
        for relationship in model.relationships:
            if relationship.type == RelationshipType.IMPORTS:
                self._resolve_import_relationship(model, relationship)

        for relationship in model.relationships:
            if relationship.type in {
                RelationshipType.CALLS,
                RelationshipType.TESTS,
                RelationshipType.RENDERS,
                RelationshipType.PASSES_PROPS,
                RelationshipType.INJECTS,
            }:
                self._resolve_symbol_relationship(model, relationship)

            elif relationship.type == RelationshipType.INHERITS:
                self._resolve_inheritance_relationship(model, relationship)

        return model

    def _resolve_symbol_relationship(self, model, relationship) -> None:
        target_id = relationship.target_entity_id
        if not target_id.startswith("symbol:"):
            return

        symbol = target_id.removeprefix("symbol:")
        source = model.get_entity(relationship.source_entity_id)

        if source is None:
            return

        source_file = source.file_path

        # 1. Prefer definitions explicitly imported by this source module.
        imported_candidates = self._imported_symbol_candidates(
            model,
            source_file,
            symbol,
        )

        target = self._only_candidate(imported_candidates)
        if target is not None:
            relationship.target_entity_id = target.id
            return

        if imported_candidates:
            # More than one imported definition is ambiguous.
            return

        # 2. Prefer a unique definition in the same source file.
        local_candidates = [
            entity
            for entity in model.entities.values()
            if entity.type in self.SYMBOL_TYPES
            and entity.name == symbol
            and entity.file_path == source_file
        ]

        target = self._only_candidate(local_candidates)
        if target is not None:
            relationship.target_entity_id = target.id
            return

        if len(local_candidates) > 1:
            return

        # 3. Preserve the existing unique global fallback.
        candidates = [
            entity
            for entity in model.entities.values()
            if entity.type in self.SYMBOL_TYPES and entity.name == symbol
        ]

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

    def _imported_symbol_candidates(self, model, source_file, symbol):
        if not source_file:
            return []

        source_module_id = f"module:{source_file}"
        candidates = []

        for import_relationship in model.relationships_from(
            source_module_id,
            RelationshipType.IMPORTS,
        ):
            imported_names = set()

            for evidence in import_relationship.evidence:
                imported_names.update(
                    evidence.metadata.get("imported_names", [])
                )

            if symbol not in imported_names:
                continue

            target_module = model.get_entity(
                import_relationship.target_entity_id
            )

            if target_module is None or not target_module.file_path:
                continue

            target_file = target_module.file_path

            candidates.extend(
                entity
                for entity in model.entities.values()
                if entity.type in self.SYMBOL_TYPES
                and entity.name == symbol
                and entity.file_path == target_file
            )

        return candidates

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
                if entity.type == EntityType.CLASS
                and entity.name == short_name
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