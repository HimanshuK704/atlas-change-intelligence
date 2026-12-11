from pathlib import Path
import subprocess

from app.analyzers.git_analyzer import GitAnalyzer


def initialize_git_repository(path: Path) -> None:
    subprocess.run(
        ["git", "init"],
        cwd=path,
        capture_output=True,
        text=True,
        check=True,
    )


def test_detects_modified_file(tmp_path):
    initialize_git_repository(tmp_path)

    file = tmp_path / "example.py"
    file.write_text(
        "def hello():\n"
        "    return 'hello'\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["git", "add", "."],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    subprocess.run(
        [
            "git",
            "-c",
            "user.name=ATLAS Test",
            "-c",
            "user.email=atlas@test.local",
            "commit",
            "-m",
            "initial",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    file.write_text(
        "def hello():\n"
        "    return 'changed'\n",
        encoding="utf-8",
    )

    changes = GitAnalyzer(tmp_path).analyze_working_tree()

    assert len(changes.files) == 1
    assert changes.files[0].path == "example.py"
    assert changes.files[0].status == "modified"


def test_detects_untracked_file(tmp_path):
    initialize_git_repository(tmp_path)

    file = tmp_path / "new_file.py"
    file.write_text(
        "print('hello')\n",
        encoding="utf-8",
    )

    changes = GitAnalyzer(tmp_path).analyze_working_tree()

    assert len(changes.files) == 1
    assert changes.files[0].path == "new_file.py"
    assert changes.files[0].status == "untracked"


def test_extracts_changed_line_ranges(tmp_path):
    initialize_git_repository(tmp_path)

    file = tmp_path / "example.py"
    file.write_text(
        "def hello():\n"
        "    return 'hello'\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["git", "add", "."],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    subprocess.run(
        [
            "git",
            "-c",
            "user.name=ATLAS Test",
            "-c",
            "user.email=atlas@test.local",
            "commit",
            "-m",
            "initial",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    file.write_text(
        "def hello():\n"
        "    return 'changed'\n",
        encoding="utf-8",
    )

    changes = GitAnalyzer(tmp_path).analyze_working_tree()

    assert changes.line_changes
    assert changes.line_changes[0].path == "example.py"
    assert changes.line_changes[0].start_line == 2
def test_detects_deleted_file_line_ranges(tmp_path):
    initialize_git_repository(tmp_path)

    file = tmp_path / "removed.py"
    file.write_text(
        "def removed_function():\n"
        "    return True\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["git", "add", "."],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "git", "-c", "user.name=ATLAS Test",
            "-c", "user.email=atlas@test.local",
            "commit", "-m", "initial",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    file.unlink()

    changes = GitAnalyzer(tmp_path).analyze_working_tree()

    assert any(item.path == "removed.py" for item in changes.files)
    assert any(
        item.path == "removed.py" and item.change_type == "deleted"
        for item in changes.line_changes
    )