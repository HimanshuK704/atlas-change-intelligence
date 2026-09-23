from pathlib import Path

from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType


DEMO_REPOSITORY = Path("examples/demo-repository")


def test_builder_creates_codebase_entities():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        [
            "services/payment.py",
            "services/checkout.py",
            "tests/test_checkout.py",
        ],
    )

    assert any(
        entity.type == EntityType.FILE
        and entity.file_path == "services/payment.py"
        for entity in model.entities.values()
    )

    assert any(
        entity.type == EntityType.CLASS
        and entity.name == "PaymentService"
        for entity in model.entities.values()
    )

    assert any(
        entity.type == EntityType.METHOD
        and entity.name == "process_payment"
        for entity in model.entities.values()
    )


def test_builder_creates_contains_relationships():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        ["services/payment.py"],
    )

    contains = [
        relationship
        for relationship in model.relationships
        if relationship.type == RelationshipType.CONTAINS
    ]

    assert contains


def test_builder_creates_import_relationship():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        ["services/checkout.py"],
    )

    imports = [
        relationship
        for relationship in model.relationships
        if relationship.type == RelationshipType.IMPORTS
    ]

    assert imports
    assert imports[0].target_entity_id == "module:services/payment"


def test_builder_creates_call_relationships():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        ["services/checkout.py"],
    )

    calls = [
        relationship
        for relationship in model.relationships
        if relationship.type == RelationshipType.CALLS
    ]

    assert calls