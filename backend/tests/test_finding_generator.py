from app.analyzers.impact_analyzer import ImpactAnalyzer
from app.analyzers.relationship_resolver import RelationshipResolver
from app.analyzers.repository import RepositoryScanner
from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.findings import Finding
from app.reporting.finding_generator import FindingGenerator


DEMO_REPOSITORY = "examples/demo-repository"


def _build_model():
    snapshot = RepositoryScanner().scan(DEMO_REPOSITORY)

    source_files = [
        file.path
        for file in snapshot.source_files
        if file.extension == ".py"
    ]

    model = CodebaseBuilder().build(
        DEMO_REPOSITORY,
        source_files,
    )

    return RelationshipResolver().resolve(model)


def test_finding_generator_returns_findings_for_direct_impact():
    model = _build_model()

    payment_entities = [
        entity
        for entity in model.entities.values()
        if entity.name == "process_payment"
    ]

    assert payment_entities

    impact = ImpactAnalyzer().analyze(
        model,
        payment_entities[0].id,
    )

    findings = FindingGenerator().generate(
        impact,
        payment_entities[0].id,
    )

    assert isinstance(findings, list)

    for finding in findings:
        assert isinstance(finding, Finding)
        assert finding.id
        assert finding.severity
        assert finding.category
        assert finding.title
        assert finding.description
        assert finding.confidence
        assert finding.source == "deterministic"
        assert finding.evidence
        assert finding.affected_entities


def test_finding_serialization():
    model = _build_model()

    payment_entities = [
        entity
        for entity in model.entities.values()
        if entity.name == "process_payment"
    ]

    assert payment_entities

    impact = ImpactAnalyzer().analyze(
        model,
        payment_entities[0].id,
    )

    findings = FindingGenerator().generate(
        impact,
        payment_entities[0].id,
    )

    if findings:
        data = findings[0].to_dict()

        assert isinstance(data, dict)
        assert data["id"]
        assert data["category"]
        assert data["evidence"]
        assert data["source"] == "deterministic"
