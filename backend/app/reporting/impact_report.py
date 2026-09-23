from __future__ import annotations

from app.analyzers.impact_analyzer import ImpactResult


class ImpactReportGenerator:
    """Generates a human-readable report from impact analysis."""

    def generate(self, result: ImpactResult) -> str:
        lines = [
            "ATLAS CHANGE IMPACT REPORT",
            "=" * 28,
            "",
            "CHANGED ENTITY",
            f"  {result.changed_entity.name}",
        ]

        if result.changed_entity.file_path:
            lines.append(
                f"  {result.changed_entity.file_path}:"
                f"{result.changed_entity.line_start}"
            )

        lines.extend([
            "",
            "DIRECT IMPACT",
            "-" * 12,
        ])

        if result.directly_affected:
            for entity in result.directly_affected:
                lines.append(self._format_entity(entity))
        else:
            lines.append("  None detected.")

        lines.extend([
            "",
            "INDIRECT IMPACT",
            "-" * 14,
        ])

        if result.indirectly_affected:
            for entity in result.indirectly_affected:
                lines.append(self._format_entity(entity))
        else:
            lines.append("  None detected.")

        return "\n".join(lines)

    @staticmethod
    def _format_entity(entity) -> str:
        location = ""

        if entity.file_path:
            location = (
                f" ({entity.file_path}:"
                f"{entity.line_start}-{entity.line_end})"
            )

        return f"  → {entity.name}{location}"