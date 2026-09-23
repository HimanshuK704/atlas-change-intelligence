from pathlib import Path

from app.models.findings import Finding
from app.services.analysis_service import AnalysisService


DEMO_REPOSITORY = Path("examples/demo-repository")


def test_analysis_service_builds_codebase_model():
    result = AnalysisService().analyze(DEMO_REPOSITORY)

    assert result.repository
    assert result.model.entities


def test_analysis_service_returns_changed_entities():
    result = AnalysisService().analyze(DEMO_REPOSITORY)

    assert isinstance(result.changed_entities, list)


def test_analysis_service_returns_structured_findings():
    result = AnalysisService().analyze(DEMO_REPOSITORY)

    assert isinstance(result.findings, list)

    for finding in result.findings:
        assert isinstance(finding, Finding)
        assert finding.id
        assert finding.category
        assert finding.title
        assert finding.description
        assert finding.evidence
        assert finding.source == "deterministic"
