from __future__ import annotations

from typing import Any

from app.services.gemini_service import GeminiService


ALLOWED_RISKS = {"low", "moderate", "high", "critical", "undetermined"}


class SemanticAnalyzer:
    """Adds evidence-grounded AI interpretation to deterministic findings."""

    def __init__(self, gemini_service: GeminiService | None = None) -> None:
        self.gemini = gemini_service or GeminiService()

    @staticmethod
    def _entity_payload(entity: Any) -> dict[str, Any]:
        entity_type = getattr(entity, "type", None)
        return {
            "id": getattr(entity, "id", None),
            "name": getattr(entity, "name", "unknown"),
            "type": getattr(entity_type, "value", str(entity_type or "unknown")),
            "file": getattr(entity, "file_path", None),
            "line_start": getattr(entity, "line_start", None),
            "line_end": getattr(entity, "line_end", None),
        }

    def _build_payload(self, result: Any) -> dict[str, Any]:
        changed_items = []
        entity_ids: set[str] = set()

        for item in result.changed_entities[:40]:
            changed = item.changed
            entity = changed.entity
            entity_payload = self._entity_payload(entity)

            if entity_payload["id"]:
                entity_ids.add(entity_payload["id"])

            direct = [
                self._entity_payload(entity)
                for entity in item.impact.directly_affected[:40]
            ]
            indirect = [
                self._entity_payload(entity)
                for entity in item.impact.indirectly_affected[:40]
            ]

            entity_ids.update(
                entry["id"]
                for entry in direct + indirect
                if entry["id"]
            )

            changed_items.append({
                "change_type": changed.change_type,
                "entity": entity_payload,
                "evidence": list(changed.evidence or [])[:10],
                "direct_impact": direct,
                "indirect_impact": indirect,
            })

        findings = [
            finding.to_dict()
            for finding in result.findings[:60]
        ]
        finding_ids = {
            finding["id"]
            for finding in findings
            if finding.get("id")
        }

        entity_ids.update(
            entity_id
            for finding in findings
            for entity_id in finding.get("affected_entities", [])
        )

        return {
            "repository": result.repository,
            "changed_entities": changed_items,
            "deterministic_findings": findings,
            "validation_categories": sorted({
                finding.get("category")
                for finding in findings
                if finding.get("category") in {
                    "intent_conflict", "architecture_impact",
                    "api_contract", "behavioral_test_coverage",
                }
            }),
            "scope": {
                "changed_entities_included": len(changed_items),
                "findings_included": len(findings),
                "truncated": (
                    len(result.changed_entities) > 40
                    or len(result.findings) > 60
                ),
            },
            "_allowed_finding_ids": finding_ids,
            "_allowed_evidence_refs": finding_ids | entity_ids,
        }

    @staticmethod
    def _validate_response(
        response: dict[str, Any],
        finding_ids: set[str],
        evidence_refs: set[str],
    ) -> dict[str, Any]:
        required = {
            "executive_summary",
            "overall_risk",
            "risk_reasons",
            "finding_explanations",
            "intent_conflicts",
            "recommendations",
            "limitations",
        }
        if not required.issubset(response):
            raise ValueError("Gemini response is missing required analysis fields.")

        if response["overall_risk"] not in ALLOWED_RISKS:
            raise ValueError("Gemini returned an unsupported risk level.")

        for field in (
            "executive_summary",
            "risk_reasons",
            "finding_explanations",
            "intent_conflicts",
            "recommendations",
            "limitations",
        ):
            if field == "executive_summary":
                if not isinstance(response[field], str):
                    raise ValueError("Invalid executive summary.")
            elif not isinstance(response[field], list):
                raise ValueError(f"Invalid Gemini response field: {field}")

        explanations = []
        for item in response["finding_explanations"]:
            if not isinstance(item, dict):
                continue
            if item.get("finding_id") not in finding_ids:
                continue
            if not all(
                isinstance(item.get(key), str)
                for key in (
                    "explanation",
                    "potential_consequence",
                    "recommended_action",
                )
            ):
                continue
            explanations.append(item)

        conflicts = []
        for item in response["intent_conflicts"]:
            if not isinstance(item, dict) or not isinstance(
                item.get("description"), str
            ):
                continue
            refs = item.get("evidence_refs", [])
            if not isinstance(refs, list):
                refs = []
            conflicts.append({
                "description": item["description"],
                "evidence_refs": [
                    ref for ref in refs
                    if isinstance(ref, str) and ref in evidence_refs
                ],
            })

        return {
            "executive_summary": response["executive_summary"],
            "overall_risk": response["overall_risk"],
            "risk_reasons": [
                value for value in response["risk_reasons"]
                if isinstance(value, str)
            ],
            "finding_explanations": explanations,
            "intent_conflicts": conflicts,
            "recommendations": [
                value for value in response["recommendations"]
                if isinstance(value, str)
            ],
            "limitations": [
                value for value in response["limitations"]
                if isinstance(value, str)
            ],
        }

    def analyze(self, result: Any) -> dict[str, Any]:
        if not self.gemini.is_configured:
            return {
                "status": "not_configured",
                "provider": "gemini",
                "message": "Set GEMINI_API_KEY on the backend to enable AI analysis.",
            }

        try:
            payload = self._build_payload(result)
            finding_ids = payload.pop("_allowed_finding_ids")
            evidence_refs = payload.pop("_allowed_evidence_refs")

            response = self.gemini.analyze_change(payload)
            analysis = self._validate_response(
                response,
                finding_ids,
                evidence_refs,
            )

            return {
                "status": "available",
                "provider": "gemini",
                "model": self.gemini.model,
                "analysis": analysis,
            }
        except Exception:
            # AI failure must never invalidate deterministic repository analysis.
            return {
                "status": "unavailable",
                "provider": "gemini",
                "message": (
                    "AI interpretation is temporarily unavailable. "
                    "Deterministic ATLAS findings are unchanged."
                ),
            }
