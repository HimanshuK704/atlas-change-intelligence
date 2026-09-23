from pathlib import Path

from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.impact_analyzer import ImpactAnalyzer
from app.analyzers.relationship_resolver import RelationshipResolver
from app.reporting.impact_report import ImpactReportGenerator


DEMO_REPOSITORY = Path("examples/demo-repository")


def test_generates_human_readable_report():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        [
            "services/payment.py",
            "services/checkout.py",
            "tests/test_checkout.py",
        ],
    )

    model = RelationshipResolver().resolve(model)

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

    report = ImpactReportGenerator().generate(result)

    assert "ATLAS CHANGE IMPACT REPORT" in report
    assert "process_payment" in report
    assert "complete_order" in report
    assert "services/payment.py" in report