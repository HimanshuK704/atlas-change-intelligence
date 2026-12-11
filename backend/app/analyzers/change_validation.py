from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

from app.models.findings import Finding, FindingEvidence
from app.models.codebase import EntityType, RelationshipType


class ChangeValidationAnalyzer:
    """Evidence-first validation of intent, architecture, API contracts and tests."""

    DOC_EXTENSIONS = {".md", ".rst", ".txt"}
    REQUIREMENT_MARKERS = (
        "must", "must not", "shall", "shall not",
        "never", "required", "requirement",
    )

    @staticmethod
    def _read(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return ""

    @staticmethod
    def _evidence(kind: str, description: str, path: str | None,
                  line: int | None = None, entity_id: str | None = None):
        return FindingEvidence(
            type=kind,
            description=description,
            file_path=path,
            line_start=line,
            line_end=line,
            entity_id=entity_id,
        )

    @staticmethod
    def _raw_entity(item: Any):
        # ChangedEntity is the raw change-mapper result. EntityImpact wraps it
        # under .changed, so accept both shapes without confusing the two.
        return item.entity if hasattr(item, "entity") else item.changed.entity

    @staticmethod
    def _raw_change_type(item: Any):
        return item.change_type if hasattr(item, "change_type") else item.changed.change_type

    @classmethod
    def _changed_names(cls, changed_entities: list[Any]) -> list[tuple[str, str, str]]:
        values = []
        for item in changed_entities:
            entity = cls._raw_entity(item)
            name = getattr(entity, "name", "") or ""
            path = getattr(entity, "file_path", "") or ""
            values.append((name, path, cls._raw_change_type(item)))
        return values

    def _intent_findings(self, target_root: Path, changed_entities: list[Any]):
        findings = []
        changed = self._changed_names(changed_entities)
        if not changed:
            return findings

        docs = []
        for path in target_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in self.DOC_EXTENSIONS:
                continue
            if any(part in {".git", "node_modules", ".venv", "venv", "dist", "build"}
                   for part in path.parts):
                continue
            docs.append(path)

        for doc in docs:
            text = self._read(doc)
            for line_number, line in enumerate(text.splitlines(), 1):
                normalized = line.strip()
                if not normalized or not any(
                    marker in normalized.lower() for marker in self.REQUIREMENT_MARKERS
                ):
                    continue

                lower = normalized.lower()
                for name, source_path, change_type in changed:
                    if len(name) < 3 or name.lower() not in lower:
                        continue

                    # Only report explicit prohibitions that name the changed symbol.
                    prohibited = bool(re.search(
                        r"\b(must\s+not|shall\s+not|never|prohibited|forbidden)\b",
                        lower,
                    ))
                    if not prohibited:
                        continue

                    findings.append(Finding(
                        id=f"intent-conflict-{doc.relative_to(target_root).as_posix()}-{line_number}-{name}",
                        severity="high",
                        category="intent_conflict",
                        title=f"Check explicit requirement: {name}",
                        description=(
                            f"An explicit prohibition names {name}, which is part of "
                            f"a {change_type} change. Review whether the proposed change "
                            "violates this stated constraint."
                        ),
                        confidence="moderate",
                        evidence=[
                            self._evidence(
                                "explicit_requirement",
                                normalized,
                                doc.relative_to(target_root).as_posix(),
                                line_number,
                            ),
                            self._evidence(
                                "changed_symbol",
                                f"{name} changed in {source_path}.",
                                source_path,
                            ),
                        ],
                        affected_entities=[
                            self._raw_entity(item).id for item in changed_entities
                            if self._raw_entity(item).name == name
                        ],
                        source="deterministic",
                    ))
        return findings

    @staticmethod
    def _architecture_findings(entity_impacts: list[Any]):
        findings = []
        for item in entity_impacts:
            changed = item.changed.entity
            impacted = item.impact.directly_affected + item.impact.indirectly_affected
            modules = sorted({
                entity.file_path for entity in impacted
                if entity.file_path
                and entity.file_path != getattr(changed, "file_path", None)
            })
            if not modules:
                continue

            cross_module = sorted({
                str(Path(path).parent).replace("\\", "/") for path in modules
            })
            if not cross_module:
                continue

            evidence = [
                ChangeValidationAnalyzer._evidence(
                    "changed_component",
                    f"Changed component: {changed.name}.",
                    changed.file_path,
                    getattr(changed, "line_start", None),
                    changed.id,
                )
            ]
            for entity in impacted[:20]:
                if entity.file_path:
                    evidence.append(
                        ChangeValidationAnalyzer._evidence(
                            "dependency_chain",
                            f"{entity.name} is in the impact graph for {changed.name}.",
                            entity.file_path,
                            getattr(entity, "line_start", None),
                            entity.id,
                        )
                    )

            findings.append(Finding(
                id=f"architecture-impact-{changed.id}",
                severity="medium",
                category="architecture_impact",
                title=f"Review cross-module impact: {changed.name}",
                description=(
                    f"The change to {changed.name} has graph-linked dependents "
                    f"across {len(cross_module)} module area(s): "
                    f"{', '.join(cross_module[:8])}. Review module boundaries "
                    "and downstream assumptions."
                ),
                confidence="high",
                evidence=evidence,
                affected_entities=[changed.id] + [e.id for e in impacted[:20]],
                source="deterministic",
            ))
        return findings

    @staticmethod
    def _route_contracts(repository_root: Path):
        contracts = {}
        for path in repository_root.rglob("*.py"):
            if any(part in {".git", "node_modules", ".venv", "venv", "dist", "build"}
                   for part in path.parts):
                continue
            source = ChangeValidationAnalyzer._read(path)
            if not source:
                continue
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for decorator in node.decorator_list:
                    call = decorator if isinstance(decorator, ast.Call) else None
                    if call is None:
                        continue
                    func = call.func
                    if not isinstance(func, ast.Attribute):
                        continue
                    method = func.attr.lower()
                    if method not in {"get", "post", "put", "patch", "delete", "options", "head"}:
                        continue
                    if not isinstance(func.value, ast.Name):
                        continue
                    if func.value.id.lower() not in {"app", "router", "api"}:
                        continue
                    if not call.args or not isinstance(call.args[0], ast.Constant):
                        continue
                    route = str(call.args[0].value)
                    parameters = []
                    for arg in node.args.args:
                        if arg.arg in {"self", "cls"}:
                            continue
                        annotation = ast.unparse(arg.annotation) if arg.annotation else "untyped"
                        parameters.append(f"{arg.arg}:{annotation}")
                    key = (method.upper(), route)
                    contracts[key] = {
                        "path": path.relative_to(repository_root).as_posix(),
                        "line": node.lineno,
                        "function": node.name,
                        "parameters": tuple(parameters),
                    }
        return contracts

    def _api_findings(self, base_root: Path, target_root: Path, changed_entities: list[Any]):
        old = self._route_contracts(base_root)
        new = self._route_contracts(target_root)
        findings = []

        for key, before in old.items():
            after = new.get(key)
            if after is None:
                method, route = key
                findings.append(Finding(
                    id=f"api-contract-removed-{method.lower()}-{re.sub(r'[^a-zA-Z0-9]+', '-', route).strip('-')}",
                    severity="high",
                    category="api_contract",
                    title=f"API route removed: {method} {route}",
                    description=(
                        f"The base snapshot defines {method} {route} in "
                        f"{before['path']}:{before['line']}, but the target snapshot "
                        "does not contain that route."
                    ),
                    confidence="high",
                    evidence=[
                        self._evidence(
                            "base_api_contract",
                            f"{method} {route} defined by {before['function']}.",
                            before["path"],
                            before["line"],
                        )
                    ],
                    affected_entities=[
                        self._raw_entity(item).id for item in changed_entities
                        if self._raw_entity(item).file_path in {before["path"], after["path"] if after else before["path"]}
                    ],
                    source="deterministic",
                ))
                continue

            if before["parameters"] != after["parameters"]:
                method, route = key
                findings.append(Finding(
                    id=f"api-contract-changed-{method.lower()}-{re.sub(r'[^a-zA-Z0-9]+', '-', route).strip('-')}",
                    severity="medium",
                    category="api_contract",
                    title=f"API parameters changed: {method} {route}",
                    description=(
                        f"The parameter signature for {method} {route} changed "
                        f"from {before['parameters']} to {after['parameters']}. "
                        "Review client compatibility and request validation."
                    ),
                    confidence="high",
                    evidence=[
                        self._evidence("base_api_contract", str(before["parameters"]), before["path"], before["line"]),
                        self._evidence("target_api_contract", str(after["parameters"]), after["path"], after["line"]),
                    ],
                    affected_entities=[
                        self._raw_entity(item).id for item in changed_entities
                        if self._raw_entity(item).file_path in {before["path"], after["path"]}
                    ],
                    source="deterministic",
                ))
        return findings

    @staticmethod
    def _test_coverage_findings(entity_impacts: list[Any]):
        findings = []
        for item in entity_impacts:
            changed = item.changed.entity
            if changed.type in {EntityType.TEST, EntityType.FILE, EntityType.MODULE}:
                continue

            impacted = item.impact.directly_affected + item.impact.indirectly_affected
            tests = sorted(
                {entity.id: entity for entity in impacted if entity.type == EntityType.TEST}.values(),
                key=lambda entity: entity.id,
            )
            if tests:
                continue

            findings.append(Finding(
                id=f"behavioral-coverage-unmapped-{changed.id}",
                severity="medium",
                category="behavioral_test_coverage",
                title=f"No linked test detected: {changed.name}",
                description=(
                    f"No test entity is connected to {changed.name} through the "
                    "currently resolved static dependency graph. This is not proof "
                    "that tests do not exist or that runtime coverage is absent."
                ),
                confidence="moderate",
                evidence=[
                    ChangeValidationAnalyzer._evidence(
                        "changed_component",
                        f"Changed component: {changed.name}.",
                        changed.file_path,
                        getattr(changed, "line_start", None),
                        changed.id,
                    )
                ],
                affected_entities=[changed.id],
                source="deterministic",
            ))
        return findings

    def analyze(self, base_root: str | Path, target_root: str | Path,
                changed_entities: list[Any], entity_impacts: list[Any]):
        base_root = Path(base_root)
        target_root = Path(target_root)
        findings = []
        findings.extend(self._intent_findings(target_root, changed_entities))
        findings.extend(self._architecture_findings(entity_impacts))
        findings.extend(self._api_findings(base_root, target_root, changed_entities))
        findings.extend(self._test_coverage_findings(entity_impacts))
        return findings
