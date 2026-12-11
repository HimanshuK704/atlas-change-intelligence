from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator


DEFAULT_IGNORED_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    ".idea",
    ".vscode",
}

DEFAULT_IGNORED_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".so",
    ".dll",
    ".exe",
    ".bin",
    ".class",
}

SUPPORTED_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".html",
    ".htm",
    ".css",
    ".java",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".cxx",
    ".hpp",
    ".hh",
    ".hxx",
    ".go",
    ".rs",
    ".cs",
}


@dataclass(frozen=True)
class FileInfo:
    path: str
    extension: str
    size_bytes: int
    is_source: bool


@dataclass(frozen=True)
class RepositorySnapshot:
    root: str
    files: list[FileInfo]

    @property
    def total_files(self) -> int:
        return len(self.files)

    @property
    def source_files(self) -> list[FileInfo]:
        return [file for file in self.files if file.is_source]

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "total_files": self.total_files,
            "source_files": len(self.source_files),
            "files": [asdict(file) for file in self.files],
        }


class RepositoryScanner:
    """Scans a repository and creates a structured file snapshot."""

    def __init__(
        self,
        ignored_directories: set[str] | None = None,
        ignored_extensions: set[str] | None = None,
        supported_extensions: set[str] | None = None,
    ) -> None:
        self.ignored_directories = (
            ignored_directories
            if ignored_directories is not None
            else DEFAULT_IGNORED_DIRECTORIES
        )

        self.ignored_extensions = (
            ignored_extensions
            if ignored_extensions is not None
            else DEFAULT_IGNORED_EXTENSIONS
        )

        self.supported_extensions = (
            supported_extensions
            if supported_extensions is not None
            else SUPPORTED_EXTENSIONS
        )

    def scan(self, repository_path: str | Path) -> RepositorySnapshot:
        root = Path(repository_path).resolve()

        if not root.exists():
            raise FileNotFoundError(f"Repository does not exist: {root}")

        if not root.is_dir():
            raise NotADirectoryError(f"Repository path is not a directory: {root}")

        files = [
            self._build_file_info(root, path)
            for path in self._iter_files(root)
        ]

        files.sort(key=lambda file: file.path.lower())

        return RepositorySnapshot(
            root=str(root),
            files=files,
        )

    def _iter_files(self, root: Path) -> Iterator[Path]:
        for path in root.rglob("*"):
            if not path.is_file():
                continue

            relative_parts = path.relative_to(root).parts

            if any(
                directory in self.ignored_directories
                for directory in relative_parts[:-1]
            ):
                continue

            if path.suffix.lower() in self.ignored_extensions:
                continue

            yield path

    def _build_file_info(self, root: Path, path: Path) -> FileInfo:
        relative_path = path.relative_to(root).as_posix()
        extension = path.suffix.lower()

        return FileInfo(
            path=relative_path,
            extension=extension,
            size_bytes=path.stat().st_size,
            is_source=extension in self.supported_extensions,
        )