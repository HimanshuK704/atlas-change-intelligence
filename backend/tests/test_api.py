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

def test_analyze_rejects_only_one_manual_commit(monkeypatch):
    response = client.post(
        "/api/analyze",
        json={
            "repository_url": "https://github.com/example/project",
            "base_commit": "a" * 40,
        },
    )

    assert response.status_code == 422


def test_analyze_rejects_invalid_manual_commit_hash(monkeypatch):
    def fake_run(args, **kwargs):
        if args[0:2] == ["git", "clone"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        raise AssertionError("Invalid commit hash should be rejected before Git lookup.")

    monkeypatch.setattr(main.subprocess, "run", fake_run)

    response = client.post(
        "/api/analyze",
        json={
            "repository_url": "https://github.com/example/project",
            "base_commit": "not-a-commit",
            "target_commit": "b" * 40,
        },
    )

    assert response.status_code == 400
    assert "hexadecimal hashes" in response.json()["detail"]


def test_analyze_rejects_identical_manual_commits(monkeypatch):
    commit = "a" * 40

    def fake_run(args, **kwargs):
        if args[0:2] == ["git", "clone"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        if "rev-parse" in args:
            return subprocess.CompletedProcess(args, 0, commit, "")
        raise AssertionError(f"Unexpected Git command: {args}")

    monkeypatch.setattr(main.subprocess, "run", fake_run)

    response = client.post(
        "/api/analyze",
        json={
            "repository_url": "https://github.com/example/project",
            "base_commit": commit,
            "target_commit": commit,
        },
    )

    assert response.status_code == 400
    assert "must be different" in response.json()["detail"]


def test_commits_endpoint_returns_recent_commit_history(monkeypatch):
    commit_a = "a" * 40
    commit_b = "b" * 40

    def fake_run(args, **kwargs):
        if args[0:2] == ["git", "clone"]:
            assert "--depth" not in args
            return subprocess.CompletedProcess(args, 0, "", "")
        if "log" in args:
            output = (
                f"{commit_a}\x1fLatest change\x1e"
                f"{commit_b}\x1fPrevious change\x1e"
            )
            return subprocess.CompletedProcess(args, 0, output, "")
        raise AssertionError(f"Unexpected Git command: {args}")

    monkeypatch.setattr(main.subprocess, "run", fake_run)

    response = client.get(
        "/api/commits",
        params={"repository_url": "https://github.com/example/project"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert payload["commits"] == [
        {"hash": commit_a, "message": "Latest change"},
        {"hash": commit_b, "message": "Previous change"},
    ]


def test_commits_endpoint_rejects_invalid_repository_url():
    response = client.get(
        "/api/commits",
        params={"repository_url": "https://example.com/project"},
    )

    assert response.status_code == 400

def test_local_analysis_requires_configured_root(monkeypatch):
    monkeypatch.delenv("ATLAS_LOCAL_REPOSITORY_ROOT", raising=False)
    response = client.post(
        "/api/analyze/local",
        json={"repository_path": "C:/temporary/repository"},
    )
    assert response.status_code == 503


def test_job_status_returns_not_found_for_unknown_id():
    response = client.get("/api/jobs/not-a-real-job")
    assert response.status_code == 404


def test_job_submission_returns_job_id(monkeypatch):
    from app.services import repository_input_service

    class FakeExecutor:
        def submit(self, *args, **kwargs):
            return None

    monkeypatch.setattr(repository_input_service, "_executor", FakeExecutor())

    response = client.post(
        "/api/analyze/jobs",
        json={"repository_url": "https://github.com/example/project"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["job_id"]
    assert payload["status_url"].endswith(payload["job_id"])


def test_upload_endpoint_rejects_missing_inputs():
    response = client.post("/api/analyze/upload")
    assert response.status_code == 400


def test_upload_endpoint_rejects_invalid_zip():
    response = client.post(
        "/api/analyze/upload",
        files={"archive": ("repository.zip", b"not-a-zip", "application/zip")},
    )
    assert response.status_code == 400


def test_job_status_returns_job_payload(monkeypatch):
    from app.services import repository_input_service

    job_id = "test-job-123"
    monkeypatch.setitem(
        repository_input_service._jobs,
        job_id,
        {
            "job_id": job_id,
            "status": "completed",
            "progress": 100,
            "message": "Analysis completed.",
            "result": {"summary": {"findings": 0}},
        },
    )

    response = client.get(f"/api/jobs/{job_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["progress"] == 100
