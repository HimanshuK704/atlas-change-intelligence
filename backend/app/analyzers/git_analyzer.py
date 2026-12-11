from dataclasses import dataclass
from pathlib import Path
import re
import subprocess


@dataclass
class LineChange:
    path: str
    start_line: int
    line_count: int
    change_type: str

    @property
    def start(self) -> int:
        return self.start_line

    @property
    def end(self) -> int:
        return self.start_line + self.line_count - 1


@dataclass
class ChangedFile:
    path: str
    status: str
    added_lines: list[LineChange]
    deleted_lines: list[LineChange]


@dataclass
class GitAnalysis:
    files: list[ChangedFile]
    line_changes: list[LineChange]

    @property
    def changed_files(self) -> list[ChangedFile]:
        return self.files


class GitAnalyzer:
    def __init__(self, repository: str | Path | None = None):
        self.repository = Path(repository).resolve() if repository else None

    def _run_git(self, repository: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(repository), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    def analyze_working_tree(self) -> GitAnalysis:
        if self.repository is None:
            raise ValueError("Repository is required")

        status_output = self._run_git(
            self.repository, "status", "--short"
        )
        diff_output = self._run_git(
            self.repository, "diff", "--unified=0"
        )

        # Include staged changes as well as unstaged changes.
        staged_diff = self._run_git(
            self.repository, "diff", "--cached", "--unified=0"
        )

        combined_diff = "\n".join(
            part for part in (diff_output, staged_diff) if part
        )

        analysis = self._parse_diff(
            status_output,
            combined_diff,
            status_mode=True,
        )

        # Git does not include untracked file contents in ordinary diffs.
        # Add their lines explicitly so the mapper can identify definitions.
        for changed_file in analysis.files:
            if changed_file.status != "untracked":
                continue

            untracked_path = self.repository / changed_file.path
            if not untracked_path.is_file():
                continue

            try:
                content = untracked_path.read_text(
                    encoding="utf-8-sig",
                    errors="replace",
                )
            except OSError:
                continue

            line_count = len(content.splitlines())
            if line_count == 0:
                continue

            item = LineChange(
                path=changed_file.path,
                start_line=1,
                line_count=line_count,
                change_type="added",
            )
            changed_file.added_lines.append(item)
            analysis.line_changes.append(item)

        return analysis

    def analyze(
        self,
        repository: str | Path | None = None,
        base_commit: str | None = None,
        target_commit: str | None = None,
    ) -> GitAnalysis:
        root = Path(repository).resolve() if repository else self.repository

        if root is None:
            raise ValueError("Repository is required")

        if base_commit and target_commit:
            status_output = self._run_git(
                root, "diff", "--name-status", base_commit, target_commit
            )
            diff_output = self._run_git(
                root, "diff", "--unified=0", base_commit, target_commit
            )
            return self._parse_diff(status_output, diff_output)

        return GitAnalyzer(root).analyze_working_tree()

    def _normalize_status(self, status: str) -> str:
        return {
            "M": "modified",
            "A": "added",
            "D": "deleted",
            "R": "renamed",
            "C": "copied",
            "??": "untracked",
        }.get(status, status)

    def _parse_diff(
        self,
        status_output: str,
        diff_output: str,
        status_mode: bool = False,
    ) -> GitAnalysis:
        statuses: dict[str, str] = {}

        for line in status_output.splitlines():
            if not line.strip():
                continue

            if status_mode:
                raw_status = line[:2].strip()
                path = line[2:].strip()
            else:
                parts = line.split("\t")
                raw_status = parts[0].strip()
                path = parts[-1].strip()

            if path:
                statuses[path] = self._normalize_status(raw_status)

        changes: dict[str, ChangedFile] = {
            path: ChangedFile(
                path=path,
                status=status,
                added_lines=[],
                deleted_lines=[],
            )
            for path, status in statuses.items()
        }

        current_file: str | None = None
        old_line: int | None = None
        new_line: int | None = None
        all_line_changes: list[LineChange] = []

        for line in diff_output.splitlines():
            if line.startswith("--- a/"):
                # This is essential for deleted files, where the new path
                # is /dev/null and no +++ b/path header exists.
                current_file = line[6:]
                changes.setdefault(
                    current_file,
                    ChangedFile(
                        path=current_file,
                        status=statuses.get(current_file, "modified"),
                        added_lines=[],
                        deleted_lines=[],
                    ),
                )
                continue

            if line.startswith("+++ b/"):
                current_file = line[6:]
                changes.setdefault(
                    current_file,
                    ChangedFile(
                        path=current_file,
                        status=statuses.get(current_file, "modified"),
                        added_lines=[],
                        deleted_lines=[],
                    ),
                )
                continue

            if line.startswith("+++ ") or line.startswith("--- "):
                continue

            if line.startswith("@@"):
                match = re.search(
                    r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@",
                    line,
                )
                if not match:
                    continue

                old_line = int(match.group(1))
                new_line = int(match.group(3))
                continue

            if current_file is None:
                continue

            change = changes[current_file]

            if line.startswith("+"):
                if new_line is not None:
                    item = LineChange(
                        path=current_file,
                        start_line=new_line,
                        line_count=1,
                        change_type="added",
                    )
                    change.added_lines.append(item)
                    all_line_changes.append(item)
                    new_line += 1
                continue

            if line.startswith("-"):
                if old_line is not None:
                    item = LineChange(
                        path=current_file,
                        start_line=old_line,
                        line_count=1,
                        change_type="deleted",
                    )
                    change.deleted_lines.append(item)
                    all_line_changes.append(item)
                    old_line += 1
                continue

            if line.startswith(" "):
                if old_line is not None:
                    old_line += 1
                if new_line is not None:
                    new_line += 1

        return GitAnalysis(
            files=list(changes.values()),
            line_changes=all_line_changes,
        )