from pathlib import Path

from app.analyzers.repository import RepositoryScanner


def test_repository_scanner_finds_files():
    repository = Path("examples/demo-repository")

    scanner = RepositoryScanner()
    snapshot = scanner.scan(repository)

    paths = {file.path for file in snapshot.files}

    assert "services/payment.py" in paths
    assert "services/checkout.py" in paths
    assert "tests/test_checkout.py" in paths
    assert "README.md" in paths


def test_repository_scanner_identifies_python_files():
    repository = Path("examples/demo-repository")

    scanner = RepositoryScanner()
    snapshot = scanner.scan(repository)

    source_paths = {
        file.path
        for file in snapshot.source_files
    }

    assert "services/payment.py" in source_paths
    assert "services/checkout.py" in source_paths
    assert "tests/test_checkout.py" in source_paths
    assert "README.md" not in source_paths


def test_repository_scanner_ignores_directories(tmp_path):
    ignored = tmp_path / ".venv"
    ignored.mkdir()

    ignored_file = ignored / "ignored.py"
    ignored_file.write_text("print('ignored')")

    valid_file = tmp_path / "valid.py"
    valid_file.write_text("print('valid')")

    scanner = RepositoryScanner()
    snapshot = scanner.scan(tmp_path)

    paths = {file.path for file in snapshot.files}

    assert "valid.py" in paths
    assert ".venv/ignored.py" not in paths