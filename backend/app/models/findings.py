from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class FindingEvidence:
    type: str
    description: str
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    entity_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Finding:
    id: str
    severity: str
    category: str
    title: str
    description: str
    confidence: str
    evidence: list[FindingEvidence]
    affected_entities: list[str]
    source: str = "deterministic"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "severity": self.severity,
            "category": self.category,
            "title": self.title,
            "description": self.description,
            "confidence": self.confidence,
            "evidence": [
                evidence.to_dict()
                for evidence in self.evidence
            ],
            "affected_entities": self.affected_entities,
            "source": self.source,
        }
