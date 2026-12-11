from types import SimpleNamespace
import subprocess

from fastapi.testclient import TestClient

from app.api import main


client = TestClient(main.app)


def make_analysis_result():
    changed_entity = SimpleNamespace(
        name="calculate_total",
        type=SimpleNamespace(value="function"),
        file_path="src/calculator.py",
    )
    direct_entity = SimpleNamespace(name="format_total")
    indirect_entity = SimpleNamespace(name="checkout")
    changed = SimpleNamespace(
        entity=changed_entity,
        change_type="modified",
        evidence=[{"file": "src/calculator.py", "line": 12}],
    )
    impact = SimpleNamespace(
        directly_affected=[direct_entity],
        indirectly_affected=[indirect_entity],
    )
    finding = SimpleNamespace(
        id="finding-1",
        severity="medium",
        category="behavioral_impact",
        title="Potential behavior change",
        description="A dependent function may be affected.",
        confidence=0.85,
        evidence=[{"file": "src/calculator.py", "line": 12}],
        affected_entities=["format_total"],
        source="deterministic",
    )
    return SimpleNamespace(
        model=SimpleNamespace(
            entities={"entity-1": changed_entity, "entity-2": direct_entity},
            relationships={"relationship-1": object()},
        ),
        changed_entities=[
            SimpleNamespace(changed=changed, impact=impact)
        ],
        findings=[finding],
    )


def test_health_endpoint():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "atlas"}


def test_analyze_rejects_unsupported_repository_url():
    response = client.post(
        "/api/analyze",
        json={"repository_url": "http://example.com/repository"},
    )

    assert response.status_code == 400
    assert "GitHub and GitLab HTTPS" in response.json()["detail"]


def test_analyze_returns_change_impact_payload(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        if args[0:2] == ["git", "clone"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        output = "target-commit" if args[-1] == "HEAD" else "base-commit"
        return subprocess.CompletedProcess(args, 0, output, "")

    class FakeAnalysisService:
        def analyze(self, repo_dir, base_commit, target_commit):
            assert base_commit == "base-commit"
            assert target_commit == "target-commit"
            return make_analysis_result()

    monkeypatch.setattr(main.subprocess, "run", fake_run)
    monkeypatch.setattr(main, "AnalysisService", FakeAnalysisService)

    response = client.post(
        "/api/analyze",
        json={"repository_url": "https://github.com/example/project"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["commits"] == {
        "base": "base-commit",
        "target": "target-commit",
    }
    assert payload["summary"] == {
        "entities": 2,
        "relationships": 1,
        "changed_entities": 1,
        "findings": 1,
    }
    assert payload["changed_entities"][0]["name"] == "calculate_total"
    assert payload["changed_entities"][0]["impact"]["direct"] == ["format_total"]
    assert payload["changed_entities"][0]["impact"]["indirect"] == ["checkout"]
    assert payload["findings"][0]["category"] == "behavioral_impact"
    assert any(call[0:2] == ["git", "clone"] for call in calls)


def test_analyze_returns_bad_request_when_git_clone_fails(monkeypatch):
    def failing_run(args, **kwargs):
        raise subprocess.CalledProcessError(
            128, args, stderr="repository not found"
        )

    monkeypatch.setattr(main.subprocess, "run", failing_run)

    response = client.post(
        "/api/analyze",
        json={"repository_url": "https://github.com/example/missing"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "repository not found"


def test_analyze_rejects_repository_with_only_one_commit(monkeypatch):
    def one_commit_run(args, **kwargs):
        if args[0:2] == ["git", "clone"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        if args[-1] == "HEAD":
            return subprocess.CompletedProcess(args, 0, "only-commit", "")
        raise subprocess.CalledProcessError(
            128, args, stderr="no parent commit"
        )

    monkeypatch.setattr(main.subprocess, "run", one_commit_run)

    response = client.post(
        "/api/analyze",
        json={"repository_url": "https://github.com/example/one-commit"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Repository must contain at least two commits."
    )


def test_chat_endpoint_returns_assistant_answer(monkeypatch):
    class FakeChatService:
        def answer(self, question, analysis_context=None):
            assert question == "Explain this finding."
            assert analysis_context == {"findings": [{"id": "finding-1"}]}
            return {"status": "ok", "answer": "The finding identifies a dependency."}

    monkeypatch.setattr(main, "ChatService", FakeChatService)
    response = client.post(
        "/api/chat",
        json={
            "question": "Explain this finding.",
            "analysis_context": {"findings": [{"id": "finding-1"}]},
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "answer": "The finding identifies a dependency.",
    }


def test_chat_endpoint_rejects_empty_question():
    response = client.post("/api/chat", json={"question": "   "})

    assert response.status_code == 400
    assert response.json()["detail"] == "Question cannot be empty."


def test_chat_endpoint_rejects_oversized_question():
    response = client.post("/api/chat", json={"question": "x" * 4001})

    assert response.status_code == 413
    assert "4000-character" in response.json()["detail"]
