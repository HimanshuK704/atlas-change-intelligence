from pathlib import Path

from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.relationship_resolver import RelationshipResolver
from app.models.codebase import RelationshipType


DEMO_REPOSITORY = Path("examples/demo-repository")


def build_model():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        [
            "services/payment.py",
            "services/checkout.py",
        ],
    )

    return RelationshipResolver().resolve(model)


def test_resolves_import_relationship():
    model = build_model()

    imports = [
        relationship
        for relationship in model.relationships
        if relationship.type == RelationshipType.IMPORTS
    ]

    assert imports
    assert imports[0].target_entity_id == "module:services/payment.py"


def test_resolves_class_call():
    model = build_model()

    calls = [
        relationship
        for relationship in model.relationships
        if relationship.type == RelationshipType.CALLS
    ]

    targets = {
        relationship.target_entity_id
        for relationship in calls
    }

    assert "class:services/checkout.py:CheckoutService" not in targets

    assert any(
        entity.name == "PaymentService"
        and relationship.target_entity_id == entity.id
        for relationship in calls
        for entity in model.entities.values()
    )
def test_ambiguous_call_is_not_resolved_to_arbitrary_entity():
    from app.models.codebase import (
        CodebaseModel, Entity, EntityType, Evidence,
        Relationship, RelationshipType,
    )

    model = CodebaseModel()
    model.add_entity(Entity(
        id="function:a.py:process",
        type=EntityType.FUNCTION,
        name="process",
        file_path="a.py",
    ))
    model.add_entity(Entity(
        id="function:b.py:process",
        type=EntityType.FUNCTION,
        name="process",
        file_path="b.py",
    ))
    model.add_relationship(Relationship(
        id="calls:caller:process",
        source_entity_id="caller",
        target_entity_id="symbol:process",
        type=RelationshipType.CALLS,
        evidence=[Evidence(type="test", description="Ambiguous call")],
    ))

    RelationshipResolver().resolve(model)

    assert model.relationships[0].target_entity_id == "symbol:process"


def test_resolves_unambiguous_inheritance_relationship():
    from app.models.codebase import (
        CodebaseModel, Entity, EntityType, Evidence,
        Relationship, RelationshipType,
    )

    model = CodebaseModel()
    model.add_entity(Entity(
        id="class:base.py:BaseService",
        type=EntityType.CLASS,
        name="BaseService",
        file_path="base.py",
    ))
    model.add_entity(Entity(
        id="class:child.py:PaymentService",
        type=EntityType.CLASS,
        name="PaymentService",
        file_path="child.py",
    ))
    model.add_relationship(Relationship(
        id="inherits:child:base",
        source_entity_id="class:child.py:PaymentService",
        target_entity_id="symbol:BaseService",
        type=RelationshipType.INHERITS,
        evidence=[Evidence(type="test", description="Inheritance")],
    ))

    RelationshipResolver().resolve(model)

    assert model.relationships[0].target_entity_id == "class:base.py:BaseService"


def test_ambiguous_inheritance_remains_unresolved():
    from app.models.codebase import (
        CodebaseModel, Entity, EntityType, Evidence,
        Relationship, RelationshipType,
    )

    model = CodebaseModel()
    model.add_entity(Entity(
        id="class:a.py:BaseService",
        type=EntityType.CLASS,
        name="BaseService",
        file_path="a.py",
    ))
    model.add_entity(Entity(
        id="class:b.py:BaseService",
        type=EntityType.CLASS,
        name="BaseService",
        file_path="b.py",
    ))
    model.add_relationship(Relationship(
        id="inherits:child:base",
        source_entity_id="child",
        target_entity_id="symbol:BaseService",
        type=RelationshipType.INHERITS,
        evidence=[Evidence(type="test", description="Ambiguous inheritance")],
    ))

    RelationshipResolver().resolve(model)

    assert model.relationships[0].target_entity_id == "symbol:BaseService"

def test_resolves_imported_react_component_and_angular_service():
    from app.models.codebase import (
        CodebaseModel, Entity, EntityType, Evidence,
        Relationship, RelationshipType,
    )

    model = CodebaseModel()

    model.add_entity(Entity(
        id="module:consumer.ts",
        type=EntityType.MODULE,
        name="consumer.ts",
        file_path="consumer.ts",
    ))
    model.add_entity(Entity(
        id="module:components.ts",
        type=EntityType.MODULE,
        name="components.ts",
        file_path="components.ts",
    ))
    model.add_entity(Entity(
        id="react_component:consumer.ts:Dashboard",
        type=EntityType.REACT_COMPONENT,
        name="Dashboard",
        file_path="consumer.ts",
    ))
    model.add_entity(Entity(
        id="angular_component:consumer.ts:CardComponent",
        type=EntityType.ANGULAR_COMPONENT,
        name="CardComponent",
        file_path="consumer.ts",
    ))
    model.add_entity(Entity(
        id="react_component:components.ts:UserCard",
        type=EntityType.REACT_COMPONENT,
        name="UserCard",
        file_path="components.ts",
    ))
    model.add_entity(Entity(
        id="angular_service:components.ts:CardService",
        type=EntityType.ANGULAR_SERVICE,
        name="CardService",
        file_path="components.ts",
    ))

    evidence = [Evidence(type="test", description="Imported symbol")]

    model.add_relationship(Relationship(
        id="imports:consumer:components",
        source_entity_id="module:consumer.ts",
        target_entity_id="module:components.ts",
        type=RelationshipType.IMPORTS,
        evidence=[
            Evidence(
                type="import",
                description="Imports framework symbols",
                metadata={"imported_names": ["UserCard", "CardService"]},
            )
        ],
    ))
    model.add_relationship(Relationship(
        id="renders:dashboard:usercard",
        source_entity_id="react_component:consumer.ts:Dashboard",
        target_entity_id="symbol:UserCard",
        type=RelationshipType.RENDERS,
        evidence=evidence,
    ))
    model.add_relationship(Relationship(
        id="injects:card:service",
        source_entity_id="angular_component:consumer.ts:CardComponent",
        target_entity_id="symbol:CardService",
        type=RelationshipType.INJECTS,
        evidence=evidence,
    ))

    RelationshipResolver().resolve(model)

    relationships = {r.id: r for r in model.relationships}
    assert relationships["renders:dashboard:usercard"].target_entity_id == (
        "react_component:components.ts:UserCard"
    )
    assert relationships["injects:card:service"].target_entity_id == (
        "angular_service:components.ts:CardService"
    )


def test_ambiguous_framework_symbol_remains_unresolved():
    from app.models.codebase import (
        CodebaseModel, Entity, EntityType, Evidence,
        Relationship, RelationshipType,
    )

    model = CodebaseModel()
    model.add_entity(Entity(
        id="react_component:a.ts:Card",
        type=EntityType.REACT_COMPONENT,
        name="Card",
        file_path="a.ts",
    ))
    model.add_entity(Entity(
        id="react_component:b.ts:Card",
        type=EntityType.REACT_COMPONENT,
        name="Card",
        file_path="b.ts",
    ))
    model.add_relationship(Relationship(
        id="renders:dashboard:card",
        source_entity_id="dashboard",
        target_entity_id="symbol:Card",
        type=RelationshipType.RENDERS,
        evidence=[Evidence(type="test", description="Ambiguous component")],
    ))

    RelationshipResolver().resolve(model)

    assert model.relationships[0].target_entity_id == "symbol:Card"
