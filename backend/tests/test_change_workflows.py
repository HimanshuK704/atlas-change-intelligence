from pathlib import Path
import subprocess

from app.services.analysis_service import AnalysisService


def _git(repository: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repository), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _initialize_repository(repository: Path) -> None:
    repository.mkdir(parents=True, exist_ok=True)
    _git(repository, "init")
    _git(repository, "config", "user.name", "ATLAS Test")
    _git(repository, "config", "user.email", "atlas@test.local")


def _commit_all(repository: Path, message: str) -> None:
    _git(repository, "add", "-A")
    _git(repository, "commit", "-m", message)


def _has_changed_entity(result, name: str, change_type: str) -> bool:
    return any(
        item.changed.entity.name == name
        and item.changed.change_type == change_type
        for item in result.changed_entities
    )


def test_deleted_function_is_mapped_from_base_and_impact_is_preserved(tmp_path):
    repository = tmp_path / "repo"
    _initialize_repository(repository)

    (repository / "service.py").write_text(
        "def removed_operation():\n"
        "    return True\n",
        encoding="utf-8",
    )
    (repository / "consumer.py").write_text(
        "from service import removed_operation\n"
        "\n"
        "def caller():\n"
        "    return removed_operation()\n",
        encoding="utf-8",
    )
    _commit_all(repository, "initial version")

    (repository / "service.py").write_text(
        "# operation removed\n",
        encoding="utf-8",
    )

    result = AnalysisService().analyze(repository)

    assert _has_changed_entity(
        result, "removed_operation", "deleted"
    )

    deleted_impact = next(
        item
        for item in result.changed_entities
        if item.changed.entity.name == "removed_operation"
        and item.changed.change_type == "deleted"
    )

    affected_names = {
        entity.name
        for entity in deleted_impact.impact.directly_affected
    }
    assert "caller" in affected_names


def test_deleted_file_maps_entities_from_base_snapshot(tmp_path):
    repository = tmp_path / "repo"
    _initialize_repository(repository)

    (repository / "legacy.py").write_text(
        "def legacy_operation():\n"
        "    return 'legacy'\n",
        encoding="utf-8",
    )
    _commit_all(repository, "initial version")

    (repository / "legacy.py").unlink()

    result = AnalysisService().analyze(repository)

    assert _has_changed_entity(
        result, "legacy_operation", "deleted"
    )


def test_untracked_file_maps_new_function_from_added_lines(tmp_path):
    repository = tmp_path / "repo"
    _initialize_repository(repository)

    (repository / "README.md").write_text(
        "# Test repository\n",
        encoding="utf-8",
    )
    _commit_all(repository, "initial version")

    (repository / "new_module.py").write_text(
        "def newly_added_operation():\n"
        "    return 'new'\n",
        encoding="utf-8",
    )

    result = AnalysisService().analyze(repository)

    assert _has_changed_entity(
        result, "newly_added_operation", "added"
    )