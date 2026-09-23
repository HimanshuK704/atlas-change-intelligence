from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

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
    """Runs the complete deterministic ATLAS analysis pipeline."""

    def analyze(
        self,
        repository_path: str | Path,
        base_commit: str | None = None,
        target_commit: str | None = None,
    ) -> AnalysisResult:
        root = Path(repository_path).resolve()

        snapshot = RepositoryScanner().scan(root)

        source_files = [
            file.path
            for file in snapshot.source_files
            if file.extension == ".py"
        ]

        model = CodebaseBuilder().build(
            root,
            source_files,
        )

        model = RelationshipResolver().resolve(model)

        git_analyzer = GitAnalyzer(root)

        if base_commit and target_commit:
            git_changes = git_analyzer.analyze(
                base_commit=base_commit,
                target_commit=target_commit,
            )
        else:
            git_changes = git_analyzer.analyze_working_tree()

        changed_entities = ChangeMapper().map_changes(
            model,
            git_changes.files,
            git_changes.line_changes,
        )

        impact_analyzer = ImpactAnalyzer()
        finding_generator = FindingGenerator()

        entity_impacts: list[EntityImpact] = []
        findings: list[Finding] = []

        for changed in changed_entities:
            impact = impact_analyzer.analyze(
                model,
                changed.entity.id,
            )

            entity_impacts.append(
                EntityImpact(
                    changed=changed,
                    impact=impact,
                )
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
