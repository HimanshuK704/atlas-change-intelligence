from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import tempfile

from app.analyzers.change_mapper import ChangeMapper, ChangedEntity
from app.analyzers.change_validation import ChangeValidationAnalyzer
from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.documentation_analyzer import DocumentationAnalyzer
from app.analyzers.git_analyzer import GitAnalyzer
from app.analyzers.impact_analyzer import ImpactAnalyzer, ImpactResult
from app.analyzers.relationship_resolver import RelationshipResolver
from app.analyzers.repository import RepositoryScanner
from app.models.codebase import CodebaseModel, EntityType, RelationshipType
from app.models.findings import Finding, FindingEvidence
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
                documentation_analyzer = DocumentationAnalyzer()
                documentation_root = target_root if base_commit and target_commit else root
                documented_changes: set[str] = set()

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

                    # Every supported concrete change can produce dependency findings.
                    if changed.entity.type not in {
                        EntityType.REPOSITORY,
                        EntityType.MODULE,
                        EntityType.TEST,
                    }:
                        findings.extend(
                            finding_generator.generate(
                                impact,
                                changed.entity.id,
                            )
                        )

                    # TESTS edges identify tests that exercise the changed symbol.
                    # Avoid claiming that a test failed: these are impact suggestions.
                    affected_tests = sorted(
                        {
                            entity.id: entity
                            for entity in (
                                impact.directly_affected
                                + impact.indirectly_affected
                            )
                            if entity.type == EntityType.TEST
                        }.values(),
                        key=lambda entity: entity.id,
                    )

                    for test in affected_tests:
                        findings.append(
                            Finding(
                                id=f"test-impact-{changed.entity.id}-{test.id}",
                                severity="medium",
                                category="test_impact",
                                title=f"Review test: {test.name}",
                                description=(
                                    f"{test.name} may need to be rerun or updated "
                                    f"because {changed.entity.name} changed."
                                ),
                                confidence="high",
                                evidence=[
                                    FindingEvidence(
                                        type="test_dependency",
                                        description="Test dependency detected in the codebase graph.",
                                        file_path=test.file_path,
                                        line_start=test.line_start,
                                        line_end=test.line_end,
                                        entity_id=test.id,
                                    )
                                ],
                                affected_entities=[changed.entity.id, test.id],
                                source="deterministic",
                            )
                        )

                    # Documentation analysis applies to named code symbols,
                    # not generic file/module containers or short CSS selectors.
                    if (
                        changed.entity.type in {
                            EntityType.FUNCTION,
                            EntityType.METHOD,
                            EntityType.CLASS,
                            EntityType.API_ENDPOINT,
                            EntityType.REACT_COMPONENT,
                            EntityType.ANGULAR_COMPONENT,
                            EntityType.ANGULAR_SERVICE,
                        }
                        and len(changed.entity.name) >= 3
                        and changed.entity.id not in documented_changes
                    ):
                        documented_changes.add(changed.entity.id)
                        documentation_references = documentation_analyzer.find_references(
                            documentation_root,
                            [changed.entity.name],
                        )

                        for reference in documentation_references:
                            findings.append(
                                Finding(
                                    id=(
                                        f"documentation-impact-{changed.entity.id}-"
                                        f"{reference.file_path}"
                                    ),
                                    severity="low",
                                    category="documentation_impact",
                                    title=f"Review documentation: {reference.file_path}",
                                    description=(
                                        f"{reference.file_path} references "
                                        f"{changed.entity.name}. Check whether "
                                        f"the documentation needs updating."
                                    ),
                                    confidence="high",
                                    evidence=[
                                        FindingEvidence(
                                            type="documentation_reference",
                                            description=(
                                                f"Documentation contains the term "
                                                f"'{reference.matched_text}'."
                                            ),
                                            file_path=reference.file_path,
                                        )
                                    ],
                                    affected_entities=[changed.entity.id],
                                    source="deterministic",
                                )
                            )

                validation_findings = ChangeValidationAnalyzer().analyze(
                    base_root=base_root,
                    target_root=documentation_root,
                    changed_entities=changed_entities,
                    entity_impacts=entity_impacts,
                )
                findings.extend(validation_findings)

                return AnalysisResult(
                    repository=str(root),
                    model=model,
                    changed_entities=entity_impacts,
                    findings=findings,
                )