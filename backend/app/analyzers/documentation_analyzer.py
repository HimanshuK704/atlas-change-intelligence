from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DocumentationReference:
    file_path: str
    matched_text: str


class DocumentationAnalyzer:
    """Finds documentation files that explicitly reference changed entities."""

    DOCUMENTATION_FILES = {
        "README.md",
    }

    def find_references(
        self,
        repository_root: str | Path,
        search_terms: list[str],
    ) -> list[DocumentationReference]:
        root = Path(repository_root).resolve()

        documentation_files: list[Path] = []

        for path in root.rglob("*.md"):
            if ".git" in path.parts:
                continue

            relative = path.relative_to(root).as_posix()

            if (
                relative in self.DOCUMENTATION_FILES
                or relative.startswith("docs/")
            ):
                documentation_files.append(path)

        references: list[DocumentationReference] = []

        normalized_terms = [
            term.lower()
            for term in search_terms
            if term.strip()
        ]

        for path in documentation_files:
            try:
                content = path.read_text(
                    encoding="utf-8-sig",
                    errors="replace",
                )
            except OSError:
                continue

            content_lower = content.lower()

            for term in normalized_terms:
                if term in content_lower:
                    references.append(
                        DocumentationReference(
                            file_path=path.relative_to(root).as_posix(),
                            matched_text=term,
                        )
                    )
                    break

        return references
