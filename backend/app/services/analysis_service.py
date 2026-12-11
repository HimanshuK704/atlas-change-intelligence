from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import tempfile

from app.analyzers.change_mapper import ChangeMapper, ChangedEntity
from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.git_analyzer import GitAnalyzer
from app.analyzers.impact_analyzer import ImpactAnalyzer, ImpactResult
from app.analyzers.relationship_resolver import RelationshipResolver
from app.analyzers.repository import RepositoryScanner
from app.models.codebase import CodebaseModel, EntityType
from app.models.findings import Finding
from app.reporting.finding_generator import FindingGenerator


@dataclass
class EntityImpact:
    changed: ChangedEntity
    impact: ImpactResult


@dataclass
class AnalysisResult:
    repository: str
    model: CodebaseModel
    changed_entities: list[EntityImpact]
    findings: list[Finding]


class AnalysisService:
    """Runs deterministic change analysis against base and target snapshots."""

    @staticmethod
    def _build_model(repository_root: str | Path) -> CodebaseModel:
        root = Path(repository_root).resolve()
        snapshot = RepositoryScanner().scan(root)

        source_files = [
            file.path
            for file in snapshot.source_files
            if file.extension == ".py"
        ]

        model = CodebaseBuilder().build(root, source_files)
        return RelationshipResolver().resolve(model)

    @staticmethod
    def _extract_git_snapshot(
        repository: Path,
        commit: str,
        destination: str | Path,
    ) -> Path:
        result = subprocess.run(
            ["git", "-C", str(repository), "archive", "--format=tar", commit],
            capture_output=True,
            check=True,
        )

        destination_path = Path(destination)
        with tarfile.open(fileobj=BytesIO(result.stdout), mode="r:") as archive:
            archive.extractall(destination_path, filter="data")

        return destination_path

    def analyze(
        self,
        repository_path: str | Path,
        base_commit: str | None = None,
        target_commit: str | None = None,
    ) -> AnalysisResult:
        root = Path(repository_path).resolve()
        git_analyzer = GitAnalyzer(root)

        with tempfile.TemporaryDirectory(prefix="atlas-base-") as base_dir:
            with tempfile.TemporaryDirectory(prefix="atlas-target-") as target_dir:

                if base_commit and target_commit:
                    base_root = self._extract_git_snapshot(
                        root, base_commit, base_dir
                    )
                    target_root = self._extract_git_snapshot(
                        root, target_commit, target_dir
                    )
                    git_changes = git_analyzer.analyze(
                        base_commit=base_commit,
                        target_commit=target_commit,
                    )
                    model = self._build_model(target_root)
                else:
                    base_root = self._extract_git_snapshot(
                        root, "HEAD", base_dir
                    )
                    model = self._build_model(root)
                    git_changes = git_analyzer.analyze_working_tree()

                base_model = self._build_model(base_root)

                changed_entities = ChangeMapper().map_changes(
                    model,
                    git_changes.files,
                    git_changes.line_changes,
                    base_model=base_model,
                )

                impact_analyzer = ImpactAnalyzer()
                finding_generator = FindingGenerator()

                entity_impacts: list[EntityImpact] = []
                findings: list[Finding] = []

                for changed in changed_entities:
                    # Deleted entities are absent from the target model.
                    # Analyze their dependents in the base snapshot.
                    impact_model = (
                        base_model
                        if changed.change_type == "deleted"
                        else model
                    )

                    if changed.entity.id not in impact_model.entities:
                        continue

                    impact = impact_analyzer.analyze(
                        impact_model,
                        changed.entity.id,
                    )

                    entity_impacts.append(
                        EntityImpact(changed=changed, impact=impact)
                    )

                    if changed.entity.type in {
                        EntityType.FUNCTION,
                        EntityType.METHOD,
                        EntityType.API_ENDPOINT,
                    }:
                        findings.extend(
                            finding_generator.generate(
                                impact,
                                changed.entity.id,
                            )
                        )

                return AnalysisResult(
                    repository=str(root),
                    model=model,
                    changed_entities=entity_impacts,
                    findings=findings,
                )