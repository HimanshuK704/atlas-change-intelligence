from pathlib import Path

from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.impact_analyzer import ImpactAnalyzer
from app.analyzers.relationship_resolver import RelationshipResolver


DEMO_REPOSITORY = Path("examples/demo-repository")


def build_model():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        [
            "services/payment.py",
            "services/checkout.py",
            "tests/test_checkout.py",
        ],
    )

    return RelationshipResolver().resolve(model)


def test_finds_direct_dependents():
    model = build_model()

    payment_method = next(
        entity
        for entity in model.entities.values()
        if entity.name == "process_payment"
        and entity.file_path == "services/payment.py"
    )

    result = ImpactAnalyzer().analyze(
        model,
        payment_method.id,
    )

    names = {
        entity.name
        for entity in result.directly_affected
    }

    assert "complete_order" in names


def test_does_not_include_changed_entity_as_impact():
    model = build_model()

    payment_method = next(
        entity
        for entity in model.entities.values()
        if entity.name == "process_payment"
        and entity.file_path == "services/payment.py"
    )

    result = ImpactAnalyzer().analyze(
        model,
        payment_method.id,
    )

    affected_ids = {
        entity.id
        for entity in (
            result.directly_affected
            + result.indirectly_affected
        )
    }

    assert payment_method.id not in affected_ids


def test_unknown_entity_fails():
    model = build_model()

    try:
        ImpactAnalyzer().analyze(
            model,
            "does-not-exist",
        )
    except ValueError as error:
        assert "Unknown entity" in str(error)
    else:
        raise AssertionError(
            "Expected ValueError for unknown entity"
        )

def test_framework_relationships_produce_direct_impact():
    from app.analyzers.impact_analyzer import ImpactAnalyzer
    from app.models.codebase import (
        CodebaseModel, Entity, EntityType, Evidence,
        Relationship, RelationshipType,
    )

    cases = [
        (RelationshipType.RENDERS, EntityType.REACT_COMPONENT, EntityType.REACT_COMPONENT),
        (RelationshipType.PASSES_PROPS, EntityType.REACT_COMPONENT, EntityType.REACT_COMPONENT),
        (RelationshipType.USES_HOOK, EntityType.REACT_COMPONENT, EntityType.REACT_HOOK),
        (RelationshipType.USES_TEMPLATE, EntityType.ANGULAR_COMPONENT, EntityType.FILE),
        (RelationshipType.INJECTS, EntityType.ANGULAR_COMPONENT, EntityType.ANGULAR_SERVICE),
        (RelationshipType.BINDS, EntityType.FILE, EntityType.ANGULAR_BINDING),
        (RelationshipType.STYLES, EntityType.HTML_ELEMENT, EntityType.STYLE_RULE),
    ]

    for index, (relationship_type, source_type, target_type) in enumerate(cases):
        model = CodebaseModel()
        source_id = f"source:{index}"
        target_id = f"target:{index}"

        model.add_entity(Entity(
            id=source_id,
            type=source_type,
            name=f"dependent-{index}",
            file_path=f"source-{index}.tsx",
        ))
        model.add_entity(Entity(
            id=target_id,
            type=target_type,
            name=f"changed-{index}",
            file_path=f"target-{index}.tsx",
        ))
        model.add_relationship(Relationship(
            id=f"relationship:{index}",
            source_entity_id=source_id,
            target_entity_id=target_id,
            type=relationship_type,
            evidence=[
                Evidence(
                    type="framework_dependency",
                    description=f"Dependency through {relationship_type.value}",
                )
            ],
        ))

        result = ImpactAnalyzer().analyze(model, target_id)

        assert [entity.id for entity in result.directly_affected] == [source_id], (
            f"Expected {source_id} to be affected through {relationship_type.value}"
        )
