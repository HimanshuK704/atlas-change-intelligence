from pathlib import Path
from types import SimpleNamespace

from app.analyzers.change_validation import ChangeValidationAnalyzer
from app.models.codebase import EntityType


def changed(name="process_payment", path="services/payment.py", kind="modified"):
    entity = SimpleNamespace(
        id="function:process_payment",
        name=name,
        file_path=path,
        line_start=4,
        type=EntityType.FUNCTION,
    )
    item = SimpleNamespace(
        changed=SimpleNamespace(entity=entity, change_type=kind),
        impact=SimpleNamespace(directly_affected=[], indirectly_affected=[]),
    )
    return item


def test_explicit_prohibition_is_reported(tmp_path):
    (tmp_path / "README.md").write_text(
        "The payment processor must not bypass process_payment validation.\n",
        encoding="utf-8",
    )
    findings = ChangeValidationAnalyzer()._intent_findings(
        tmp_path, [changed()]
    )
    assert len(findings) == 1
    assert findings[0].category == "intent_conflict"
    assert findings[0].evidence[0].file_path == "README.md"


def test_no_explicit_intent_means_no_conflict(tmp_path):
    (tmp_path / "README.md").write_text(
        "The process_payment function handles payment requests.\n",
        encoding="utf-8",
    )
    assert ChangeValidationAnalyzer()._intent_findings(
        tmp_path, [changed()]
    ) == []


def test_api_contract_removal_is_detected(tmp_path):
    base = tmp_path / "base"
    target = tmp_path / "target"
    base.mkdir()
    target.mkdir()
    (base / "api.py").write_text(
        'from fastapi import FastAPI\napp = FastAPI()\n@app.post("/pay")\ndef pay(amount: int):\n    return amount\n',
        encoding="utf-8",
    )
    (target / "api.py").write_text(
        'from fastapi import FastAPI\napp = FastAPI()\ndef health():\n    return "ok"\n',
        encoding="utf-8",
    )
    findings = ChangeValidationAnalyzer()._api_findings(
        base, target, [changed("pay", "api.py")]
    )
    assert any(f.category == "api_contract" for f in findings)
    assert any("removed" in f.id for f in findings)


def test_api_parameter_change_is_detected(tmp_path):
    base = tmp_path / "base"
    target = tmp_path / "target"
    base.mkdir()
    target.mkdir()
    (base / "api.py").write_text(
        'app = object()\n@app.post("/pay")\ndef pay(amount: int):\n    pass\n',
        encoding="utf-8",
    )
    (target / "api.py").write_text(
        'app = object()\n@app.post("/pay")\ndef pay(amount: int, currency: str):\n    pass\n',
        encoding="utf-8",
    )
    findings = ChangeValidationAnalyzer()._api_findings(
        base, target, [changed("pay", "api.py")]
    )
    assert any("parameters changed" in f.title for f in findings)


def test_unmapped_changed_behavior_gets_static_coverage_finding():
    item = changed()
    findings = ChangeValidationAnalyzer._test_coverage_findings([item])
    assert len(findings) == 1
    assert findings[0].category == "behavioral_test_coverage"
    assert "not proof" in findings[0].description


def test_linked_test_suppresses_unmapped_coverage_finding():
    item = changed()
    test_entity = SimpleNamespace(
        id="test:test_payment",
        name="test_payment",
        type=EntityType.TEST,
    )
    item.impact.directly_affected = [test_entity]
    assert ChangeValidationAnalyzer._test_coverage_findings([item]) == []


def test_architecture_impact_uses_cross_file_dependents():
    item = changed()
    dependent = SimpleNamespace(
        id="function:checkout",
        name="complete_order",
        file_path="services/checkout.py",
        line_start=12,
    )
    item.impact.directly_affected = [dependent]
    findings = ChangeValidationAnalyzer._architecture_findings([item])
    assert len(findings) == 1
    assert findings[0].category == "architecture_impact"
    assert "services" in findings[0].description
