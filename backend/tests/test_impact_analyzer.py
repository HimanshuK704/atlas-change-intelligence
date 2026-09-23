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