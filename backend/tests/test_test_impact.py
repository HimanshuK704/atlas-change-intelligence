from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.relationship_resolver import RelationshipResolver
from app.models.codebase import RelationshipType


def test_test_function_resolves_to_tested_method():
    source_files = [
        "services/checkout.py",
        "services/payment.py",
        "tests/test_checkout.py",
    ]

    model = CodebaseBuilder().build(
        "examples/demo-repository",
        source_files,
    )

    model = RelationshipResolver().resolve(model)

    test_entities = [
        entity
        for entity in model.entities.values()
        if entity.name == "test_checkout"
    ]

    complete_order_entities = [
        entity
        for entity in model.entities.values()
        if entity.name == "complete_order"
    ]

    assert test_entities
    assert complete_order_entities

    test_entity = test_entities[0]
    target_entity = complete_order_entities[0]

    relationships = model.relationships_from(
        test_entity.id,
        RelationshipType.TESTS,
    )

    assert relationships
    assert any(
        relationship.target_entity_id == target_entity.id
        for relationship in relationships
    )
