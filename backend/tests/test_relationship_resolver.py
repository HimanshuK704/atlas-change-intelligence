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