from __future__ import annotations

from app.analyzers.impact_analyzer import ImpactResult
from app.models.codebase import EntityType
from app.models.findings import Finding, FindingEvidence


class FindingGenerator:
    """Converts deterministic impact analysis into evidence-backed findings."""

    def generate(
        self,
        impact: ImpactResult,
        changed_entity_id: str,
    ) -> list[Finding]:
        findings: list[Finding] = []

        changed = impact.changed_entity

        # Prefer concrete code symbols over file/module/class containers.
        direct_entities = [
            entity
            for entity in impact.directly_affected
            if entity.type
            in {
                EntityType.FUNCTION,
                EntityType.METHOD,
                EntityType.API_ENDPOINT,
            }
        ]

        # Fall back to all direct entities when no concrete symbol exists.
        if not direct_entities:
            direct_entities = impact.directly_affected

        for index, entity in enumerate(direct_entities, start=1):
            findings.append(
                Finding(
                    id=f"direct-impact-{changed_entity_id}-{index}",
                    severity="medium",
                    category="structural_impact",
                    title=f"{entity.name} may be affected",
                    description=(
                        f"{entity.name} directly depends on "
                        f"{changed.name}. A change to "
                        f"{changed.name} may therefore affect this entity."
                    ),
                    confidence="high",
                    evidence=[
                        FindingEvidence(
                            type="relationship",
                            description=(
                                f"Direct dependency relationship detected "
                                f"between {entity.name} and {changed.name}."
                            ),
                            file_path=entity.file_path,
                            line_start=entity.line_start,
                            line_end=entity.line_end,
                            entity_id=entity.id,
                        )
                    ],
                    affected_entities=[
                        changed.id,
                        entity.id,
                    ],
                    source="deterministic",
                )
            )

        return findings
