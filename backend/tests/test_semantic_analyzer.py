from types import SimpleNamespace

from app.models.findings import Finding, FindingEvidence
from app.services.gemini_service import GeminiService
from app.services.semantic_analyzer import SemanticAnalyzer


def make_result():
    changed_entity = SimpleNamespace(
        id="entity-1",
        name="calculate_total",
        type=SimpleNamespace(value="function"),
        file_path="src/calculator.py",
        line_start=10,
        line_end=18,
    )
    dependent = SimpleNamespace(
        id="entity-2",
        name="checkout",
        type=SimpleNamespace(value="function"),
        file_path="src/checkout.py",
        line_start=20,
        line_end=30,
    )
    changed = SimpleNamespace(
        entity=changed_entity,
        change_type="modified",
        evidence=[{"file": "src/calculator.py", "line": 12}],
    )
    impact = SimpleNamespace(
        directly_affected=[dependent],
        indirectly_affected=[],
    )
    finding = Finding(
        id="finding-1",
        severity="medium",
        category="behavioral_impact",
        title="Dependent function may be affected",
        description="checkout depends on calculate_total.",
        confidence="high",
        evidence=[
            FindingEvidence(
                type="dependency",
                description="Call relationship detected.",
                file_path="src/checkout.py",
                line_start=24,
                line_end=24,
                entity_id="entity-2",
            )
        ],
        affected_entities=["entity-1", "entity-2"],
    )
    return SimpleNamespace(
        repository="sample-repository",
        changed_entities=[
            SimpleNamespace(changed=changed, impact=impact)
        ],
        findings=[finding],
    )


def valid_response():
    return {
        "executive_summary": "A changed calculation may affect checkout.",
        "overall_risk": "moderate",
        "risk_reasons": ["A dependent function was identified."],
        "finding_explanations": [
            {
                "finding_id": "finding-1",
                "explanation": "The checkout function depends on the changed calculation.",
                "potential_consequence": "Checkout totals may be affected.",
                "recommended_action": "Review checkout calculations and run its tests.",
            },
            {
                "finding_id": "invented-finding",
                "explanation": "This reference does not exist.",
                "potential_consequence": "Unknown.",
                "recommended_action": "Ignore.",
            },
        ],
        "intent_conflicts": [
            {
                "description": "No explicit intent conflict was established.",
                "evidence_refs": ["entity-1", "invented-entity"],
            }
        ],
        "recommendations": ["Run the dependent checkout tests."],
        "limitations": ["No runtime test results were supplied."],
    }


def test_missing_api_key_disables_ai_without_affecting_analysis(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    result = SemanticAnalyzer(GeminiService(api_key="")).analyze(make_result())

    assert result["status"] == "not_configured"
    assert result["provider"] == "gemini"


def test_semantic_analysis_uses_deterministic_findings_and_filters_unknown_ids():
    class FakeGemini:
        is_configured = True
        model = "test-model"

        def analyze_change(self, payload):
            assert payload["repository"] == "sample-repository"
            assert payload["deterministic_findings"][0]["id"] == "finding-1"
            assert payload["changed_entities"][0]["entity"]["id"] == "entity-1"
            return valid_response()

    result = SemanticAnalyzer(FakeGemini()).analyze(make_result())

    assert result["status"] == "available"
    analysis = result["analysis"]
    assert analysis["overall_risk"] == "moderate"
    assert len(analysis["finding_explanations"]) == 1
    assert analysis["finding_explanations"][0]["finding_id"] == "finding-1"
    assert analysis["intent_conflicts"][0]["evidence_refs"] == ["entity-1"]


def test_gemini_failure_does_not_break_deterministic_analysis():
    class FailingGemini:
        is_configured = True
        model = "test-model"

        def analyze_change(self, payload):
            raise RuntimeError("simulated provider failure")

    result = SemanticAnalyzer(FailingGemini()).analyze(make_result())

    assert result["status"] == "unavailable"
    assert "Deterministic ATLAS findings are unchanged." in result["message"]


def test_invalid_risk_level_is_rejected():
    class InvalidGemini:
        is_configured = True
        model = "test-model"

        def analyze_change(self, payload):
            response = valid_response()
            response["overall_risk"] = "guaranteed-safe"
            return response

    result = SemanticAnalyzer(InvalidGemini()).analyze(make_result())

    assert result["status"] == "unavailable"
