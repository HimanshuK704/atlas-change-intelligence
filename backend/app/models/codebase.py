from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EntityType(str, Enum):
    REPOSITORY = "repository"
    DIRECTORY = "directory"
    FILE = "file"
    MODULE = "module"
    CLASS = "class"
    METHOD = "method"
    FUNCTION = "function"
    TEST = "test"
    API_ENDPOINT = "api_endpoint"
    HTML_ELEMENT = "html_element"
    STYLE_RULE = "style_rule"
    REACT_COMPONENT = "react_component"
    REACT_HOOK = "react_hook"
    ANGULAR_COMPONENT = "angular_component"
    ANGULAR_SERVICE = "angular_service"
    ANGULAR_BINDING = "angular_binding"


class RelationshipType(str, Enum):
    CONTAINS = "contains"
    IMPORTS = "imports"
    CALLS = "calls"
    INHERITS = "inherits"
    TESTS = "tests"
    DOCUMENTS = "documents"
    EXPOSES = "exposes"
    REFERENCES = "references"
    STYLES = "styles"
    RENDERS = "renders"
    PASSES_PROPS = "passes_props"
    USES_HOOK = "uses_hook"
    USES_TEMPLATE = "uses_template"
    BINDS = "binds"
    INJECTS = "injects"
    HANDLES_EVENT = "handles_event"


@dataclass(frozen=True)
class Evidence:
    type: str
    description: str
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    entity_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Entity:
    id: str
    type: EntityType
    name: str
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Relationship:
    id: str
    source_entity_id: str
    target_entity_id: str
    type: RelationshipType
    evidence: list[Evidence] = field(default_factory=list)


@dataclass
class CodebaseModel:
    entities: dict[str, Entity] = field(default_factory=dict)
    relationships: list[Relationship] = field(default_factory=list)

    def add_entity(self, entity: Entity) -> None:
        self.entities[entity.id] = entity

    def add_relationship(self, relationship: Relationship) -> None:
        self.relationships.append(relationship)

    def get_entity(self, entity_id: str) -> Entity | None:
        return self.entities.get(entity_id)

    def relationships_from(
        self,
        entity_id: str,
        relationship_type: RelationshipType | None = None,
    ) -> list[Relationship]:
        relationships = [
            relationship
            for relationship in self.relationships
            if relationship.source_entity_id == entity_id
        ]

        if relationship_type is not None:
            relationships = [
                relationship
                for relationship in relationships
                if relationship.type == relationship_type
            ]

        return relationships

    def relationships_to(
        self,
        entity_id: str,
        relationship_type: RelationshipType | None = None,
    ) -> list[Relationship]:
        relationships = [
            relationship
            for relationship in self.relationships
            if relationship.target_entity_id == entity_id
        ]

        if relationship_type is not None:
            relationships = [
                relationship
                for relationship in relationships
                if relationship.type == relationship_type
            ]

        return relationships

    def to_dict(self) -> dict[str, Any]:
        return {
            "entities": {
                entity_id: {
                    "id": entity.id,
                    "type": entity.type.value,
                    "name": entity.name,
                    "file_path": entity.file_path,
                    "line_start": entity.line_start,
                    "line_end": entity.line_end,
                    "metadata": entity.metadata,
                }
                for entity_id, entity in self.entities.items()
            },
            "relationships": [
                {
                    "id": relationship.id,
                    "source_entity_id": relationship.source_entity_id,
                    "target_entity_id": relationship.target_entity_id,
                    "type": relationship.type.value,
                    "evidence": [
                        {
                            "type": evidence.type,
                            "description": evidence.description,
                            "file_path": evidence.file_path,
                            "line_start": evidence.line_start,
                            "line_end": evidence.line_end,
                            "entity_id": evidence.entity_id,
                            "metadata": evidence.metadata,
                        }
                        for evidence in relationship.evidence
                    ],
                }
                for relationship in self.relationships
            ],
        }
