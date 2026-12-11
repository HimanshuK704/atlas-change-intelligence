import hashlib
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.reporting.report_generator import generate_pdf
from app.services.report_store import get_report, list_reports, persist_report


def sample_report():
    return {
        "repository": "atlas-test-repository",
        "commits": {"base": "abc", "target": "def"},
        "summary": {
            "entities": 4,
            "relationships": 3,
            "changed_entities": 1,
            "findings": 1,
        },
        "changed_entities": [{
            "name": "calculate",
            "type": "function",
            "file": "calculator.py",
            "change_type": "modified",
            "evidence": "Changed line 2",
            "impact": {"direct": ["checkout"], "indirect": []},
        }],
        "findings": [{
            "id": "finding-1",
            "severity": "medium",
            "category": "behavioral_impact",
            "title": "Review calculation impact",
            "description": "A dependent component may be affected.",
            "confidence": "high",
            "evidence": [{
                "type": "dependency",
                "description": "checkout calls calculate",
                "file_path": "checkout.py",
                "line_start": 8,
            }],
            "affected_entities": ["function:calculate"],
            "source": "deterministic",
        }],
        "ai_analysis": {
            "status": "not_configured",
            "executive_summary": "Static analysis completed.",
        },
    }


def test_report_persists_and_retrieves_with_integrity(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_REPORT_DB_PATH", str(tmp_path / "reports.sqlite3"))
    saved = persist_report(sample_report())

    retrieved = get_report(saved["report_id"])
    assert retrieved["report_id"] == saved["report_id"]
    assert retrieved["integrity"]["verified"] is True
    assert retrieved["summary"]["findings"] == 1


def test_report_history_is_newest_first(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_REPORT_DB_PATH", str(tmp_path / "reports.sqlite3"))
    first = persist_report(sample_report())
    second = persist_report(sample_report())

    history = list_reports(10)
    assert len(history) == 2
    assert history[0]["report_id"] == second["report_id"]
    assert history[1]["report_id"] == first["report_id"]


def test_tampered_report_fails_integrity_check(tmp_path, monkeypatch):
    db = tmp_path / "reports.sqlite3"
    monkeypatch.setenv("ATLAS_REPORT_DB_PATH", str(db))
    saved = persist_report(sample_report())

    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT payload_json FROM reports WHERE report_id = ?",
            (saved["report_id"],),
        ).fetchone()
        payload = json.loads(row[0])
        payload["repository"] = "tampered"
        connection.execute(
            "UPDATE reports SET payload_json = ? WHERE report_id = ?",
            (json.dumps(payload), saved["report_id"]),
        )

    with pytest.raises(ValueError, match="integrity"):
        get_report(saved["report_id"])


def test_pdf_generation_returns_valid_pdf():
    pdf = generate_pdf(sample_report())
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 500


def test_report_api_history_retrieval_json_and_pdf(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_REPORT_DB_PATH", str(tmp_path / "reports.sqlite3"))
    saved = persist_report(sample_report())
    client = TestClient(app)

    history = client.get("/api/reports")
    assert history.status_code == 200
    assert any(x["report_id"] == saved["report_id"] for x in history.json()["reports"])

    retrieved = client.get(f"/api/reports/{saved['report_id']}")
    assert retrieved.status_code == 200
    assert retrieved.json()["integrity"]["verified"] is True

    exported = client.get(f"/api/reports/{saved['report_id']}/json")
    assert exported.status_code == 200
    assert exported.json()["report_id"] == saved["report_id"]

    pdf = client.get(f"/api/reports/{saved['report_id']}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF-")


def test_missing_report_returns_404():
    client = TestClient(app)
    response = client.get("/api/reports/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
