from __future__ import annotations

import json
import sys
from pathlib import Path

from app.services.analysis_service import AnalysisService


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python backend\\app\\analyze.py <repository_path>")
        return 1

    repository_path = Path(sys.argv[1])

    try:
        result = AnalysisService().analyze(repository_path)
    except Exception as exc:
        print(f"ATLAS analysis failed: {exc}")
        return 1

    output = {
        "repository": result.repository,
        "entities": len(result.model.entities),
        "relationships": len(result.model.relationships),
        "changed_entities": [
            {
                "id": item.changed.entity.id,
                "name": item.changed.entity.name,
                "type": item.changed.entity.type.value,
                "file_path": item.changed.entity.file_path,
                "change_type": item.changed.change_type,
                "evidence": item.changed.evidence,
                "direct_impact": [
                    entity.id
                    for entity in item.impact.directly_affected
                ],
                "indirect_impact": [
                    entity.id
                    for entity in item.impact.indirectly_affected
                ],
            }
            for item in result.changed_entities
        ],
        "findings": [
            finding.to_dict()
            for finding in result.findings
        ],
    }

    print(json.dumps(output, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
