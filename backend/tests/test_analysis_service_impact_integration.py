import subprocess
from pathlib import Path

from app.services.analysis_service import AnalysisService


def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def make_repository(tmp_path: Path):
    repo = tmp_path / "sample"
    repo.mkdir()
    git(repo, "init")
    git(repo, "config", "user.name", "ATLAS Test")
    git(repo, "config", "user.email", "atlas@example.com")

    (repo / "calculator.py").write_text(
        "def calculate(value):\n    return value + 1\n",
        encoding="utf-8",
    )
    (repo / "test_calculator.py").write_text(
        "from calculator import calculate\n"
        "def test_calculate():\n"
        "    assert calculate(2) == 3\n",
        encoding="utf-8",
    )
    (repo / "README.md").write_text(
        "The calculate function returns a calculated value.\n",
        encoding="utf-8",
    )

    git(repo, "add", ".")
    git(repo, "commit", "-m", "Initial version")
    base = git(repo, "rev-parse", "HEAD")

    (repo / "calculator.py").write_text(
        "def calculate(value):\n    return value + 2\n",
        encoding="utf-8",
    )

    git(repo, "add", ".")
    git(repo, "commit", "-m", "Change calculation")
    target = git(repo, "rev-parse", "HEAD")
    return repo, base, target


def test_commit_analysis_reports_test_and_documentation_impact(tmp_path):
    repo, base, target = make_repository(tmp_path)

    result = AnalysisService().analyze(
        repo,
        base_commit=base,
        target_commit=target,
    )

    categories = {finding.category for finding in result.findings}
    assert "test_impact" in categories
    assert "documentation_impact" in categories

    test_findings = [
        finding for finding in result.findings
        if finding.category == "test_impact"
    ]
    assert any(
        evidence.file_path == "test_calculator.py"
        for finding in test_findings
        for evidence in finding.evidence
    )

    documentation_findings = [
        finding for finding in result.findings
        if finding.category == "documentation_impact"
    ]
    assert any(
        evidence.file_path == "README.md"
        for finding in documentation_findings
        for evidence in finding.evidence
    )


def test_documentation_impact_is_deterministic(tmp_path):
    repo, base, target = make_repository(tmp_path)
    service = AnalysisService()

    first = service.analyze(repo, base_commit=base, target_commit=target)
    second = service.analyze(repo, base_commit=base, target_commit=target)

    first_ids = [finding.id for finding in first.findings]
    second_ids = [finding.id for finding in second.findings]
    assert first_ids == second_ids
