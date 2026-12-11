from __future__ import annotations

from pathlib import Path
import posixpath

from app.analyzers.parsers.registry import ParserRegistry
from app.models.codebase import (
    CodebaseModel,
    Entity,
    EntityType,
    Evidence,
    Relationship,
    RelationshipType,
)


class CodebaseBuilder:
    """Builds the generic ATLAS codebase model from supported source files."""

    def __init__(self) -> None:
        self.parser_registry = ParserRegistry()

    def build(
        self,
        repository_root: str | Path,
        source_files: list[str],
    ) -> CodebaseModel:
        root = Path(repository_root).resolve()
        model = CodebaseModel()

        repository_id = "repository:root"

        model.add_entity(
            Entity(
                id=repository_id,
                type=EntityType.REPOSITORY,
                name=root.name,
                metadata={"root": str(root)},
            )
        )

        for relative_path in source_files:
            self._add_source_file(
                model=model,
                repository_root=root,
                relative_path=relative_path,
                repository_id=repository_id,
            )

        self._resolve_html_css_relationships(model)
        self._resolve_angular_template_components(model)

        return model

    def _add_source_file(
        self,
        model: CodebaseModel,
        repository_root: Path,
        relative_path: str,
        repository_id: str,
    ) -> None:
        file_path = repository_root / relative_path

        parser = self.parser_registry.get_parser(relative_path)

        if parser is None:
            return

        module = parser.parse_file(file_path, relative_path)

        file_id = f"file:{relative_path}"
        module_id = f"module:{relative_path}"

        model.add_entity(
            Entity(
                id=file_id,
                type=EntityType.FILE,
                name=Path(relative_path).name,
                file_path=relative_path,
                line_start=1,
                line_end=module.location.line_end,
            )
        )

        model.add_entity(
            Entity(
                id=module_id,
                type=EntityType.MODULE,
                name=Path(relative_path).with_suffix("").as_posix().replace("/", "."),
                file_path=relative_path,
                line_start=module.location.line_start,
                line_end=module.location.line_end,
            )
        )

        self._add_relationship(
            model,
            repository_id,
            file_id,
            RelationshipType.CONTAINS,
            Evidence(
                type="source_structure",
                description="Repository contains source file.",
                file_path=relative_path,
            ),
        )

        self._add_relationship(
            model,
            file_id,
            module_id,
            RelationshipType.CONTAINS,
            Evidence(
                type="source_structure",
                description="Source file defines a module.",
                file_path=relative_path,
            ),
        )

        for python_import in module.imports:
            self._add_import_relationship(
                model,
                module_id,
                python_import.module,
                relative_path,
                python_import.location.line_start,
                python_import.location.line_end,
            )

        for function in module.functions:
            self._add_function(
                model,
                module_id,
                function,
                relative_path,
            )

        for python_class in module.classes:
            self._add_class(
                model,
                module_id,
                python_class,
                relative_path,
            )

        self._add_web_entities(
            model,
            file_id,
            relative_path,
            module,
        )


        self._add_react_entities(model, module_id, relative_path, module)
        self._add_angular_entities(model, module_id, relative_path, module)

    def _add_web_entities(
        self,
        model: CodebaseModel,
        file_id: str,
        relative_path: str,
        module,
    ) -> None:
        for index, element in enumerate(module.html_elements):
            element_id = f"html_element:{relative_path}:{index}"

            model.add_entity(
                Entity(
                    id=element_id,
                    type=EntityType.HTML_ELEMENT,
                    name=element.tag,
                    file_path=relative_path,
                    line_start=element.location.line_start,
                    line_end=element.location.line_end,
                    metadata={
                        "attributes": element.attributes,
                        "classes": element.attributes.get("class", "").split(),
                        "html_id": element.attributes.get("id"),
                    },
                )
            )

            self._add_relationship(
                model,
                file_id,
                element_id,
                RelationshipType.CONTAINS,
                Evidence(
                    type="html_element",
                    description=f"HTML document contains <{element.tag}>.",
                    file_path=relative_path,
                    line_start=element.location.line_start,
                    line_end=element.location.line_end,
                    entity_id=element_id,
                ),
            )

        for reference in module.asset_references:
            raw_path = reference.path.strip()

            # External, inline and fragment-only references are not
            # repository files and must not become fake file entities.
            if (
                not raw_path
                or raw_path.startswith(("//", "#", "data:", "http:", "https:"))
                or "://" in raw_path
            ):
                continue

            clean_path = raw_path.split("?", 1)[0].split("#", 1)[0]

            if not clean_path:
                continue

            if clean_path.startswith("/"):
                target_path = posixpath.normpath(clean_path.lstrip("/"))
            else:
                target_path = posixpath.normpath(
                    posixpath.join(
                        posixpath.dirname(relative_path),
                        clean_path,
                    )
                )

            if target_path == ".." or target_path.startswith("../"):
                continue

            target_id = f"file:{target_path}"

            self._add_relationship(
                model,
                file_id,
                target_id,
                RelationshipType.REFERENCES,
                Evidence(
                    type="html_asset_reference",
                    description=(
                        f"HTML references {reference.kind}: {reference.path}"
                    ),
                    file_path=relative_path,
                    line_start=reference.location.line_start,
                    line_end=reference.location.line_end,
                    metadata={
                        "asset_path": reference.path,
                        "asset_kind": reference.kind,
                    },
                ),
            )

        for index, rule in enumerate(module.css_rules):
            rule_id = f"style_rule:{relative_path}:{index}"

            model.add_entity(
                Entity(
                    id=rule_id,
                    type=EntityType.STYLE_RULE,
                    name=", ".join(rule.selectors),
                    file_path=relative_path,
                    line_start=rule.location.line_start,
                    line_end=rule.location.line_end,
                    metadata={
                        "selectors": rule.selectors,
                        "classes": rule.classes,
                        "ids": rule.ids,
                        "declarations": rule.declarations,
                    },
                )
            )

            self._add_relationship(
                model,
                file_id,
                rule_id,
                RelationshipType.CONTAINS,
                Evidence(
                    type="css_rule",
                    description="Stylesheet contains a CSS rule.",
                    file_path=relative_path,
                    line_start=rule.location.line_start,
                    line_end=rule.location.line_end,
                    entity_id=rule_id,
                ),
            )

    @staticmethod
    def _resolve_html_css_relationships(
        model: CodebaseModel,
    ) -> None:
        stylesheet_targets: dict[str, set[str]] = {}

        for relationship in model.relationships:
            if relationship.type != RelationshipType.REFERENCES:
                continue

            if not any(
                evidence.metadata.get("asset_kind") == "stylesheet"
                for evidence in relationship.evidence
            ):
                continue

            stylesheet_targets.setdefault(
                relationship.source_entity_id,
                set(),
            ).add(relationship.target_entity_id)

        rules_by_file: dict[str, list[Entity]] = {}

        for entity in model.entities.values():
            if entity.type == EntityType.STYLE_RULE and entity.file_path:
                rules_by_file.setdefault(entity.file_path, []).append(entity)

        for element in list(model.entities.values()):
            if element.type != EntityType.HTML_ELEMENT or not element.file_path:
                continue

            html_file_id = f"file:{element.file_path}"
            linked_files = stylesheet_targets.get(html_file_id, set())

            if not linked_files:
                continue

            element_classes = set(element.metadata.get("classes", []))
            element_id = element.metadata.get("html_id")

            for target_file_id in linked_files:
                css_path = target_file_id.removeprefix("file:")

                for rule in rules_by_file.get(css_path, []):
                    rule_classes = set(rule.metadata.get("classes", []))
                    rule_ids = set(rule.metadata.get("ids", []))

                    class_match = bool(element_classes.intersection(rule_classes))
                    id_match = bool(element_id and element_id in rule_ids)

                    if not class_match and not id_match:
                        continue

                    evidence = Evidence(
                        type="html_css_selector_match",
                        description="HTML element matches a selector in a linked stylesheet.",
                        file_path=element.file_path,
                        line_start=element.line_start,
                        line_end=element.line_end,
                        entity_id=element.id,
                        metadata={
                            "matched_classes": sorted(
                                element_classes.intersection(rule_classes)
                            ),
                            "matched_id": element_id if id_match else None,
                            "stylesheet": css_path,
                        },
                    )

                    CodebaseBuilder._add_relationship(
                        model,
                        element.id,
                        rule.id,
                        RelationshipType.STYLES,
                        evidence,
                    )

    def _add_react_entities(self, model, module_id, relative_path, module):
        component_ids = {}
        for component in module.react_components:
            component_id = f"react_component:{relative_path}:{component.name}"
            component_ids[component.name] = component_id
            model.add_entity(Entity(
                id=component_id,
                type=EntityType.REACT_COMPONENT,
                name=component.name,
                file_path=relative_path,
                line_start=component.location.line_start,
                line_end=component.location.line_end,
                metadata={"component_kind": component.kind, "exported": component.exported},
            ))
            self._add_relationship(
                model, module_id, component_id, RelationshipType.CONTAINS,
                Evidence(
                    type="react_component_definition",
                    description=f"React {component.kind} component '{component.name}' defined in module.",
                    file_path=relative_path,
                    line_start=component.location.line_start,
                    line_end=component.location.line_end,
                    entity_id=component_id,
                ),
            )

        for usage in module.react_usages:
            source_id = component_ids.get(usage.owner_component, module_id)
            target_id = component_ids.get(usage.name, f"symbol:{usage.name}")
            self._add_relationship(
                model, source_id, target_id, RelationshipType.RENDERS,
                Evidence(
                    type="react_jsx_usage",
                    description=f"JSX renders component '{usage.name}'.",
                    file_path=relative_path,
                    line_start=usage.location.line_start,
                    line_end=usage.location.line_end,
                    entity_id=source_id,
                    metadata={"component": usage.name, "props": usage.props},
                ),
            )
            if usage.props:
                self._add_relationship(
                    model, source_id, target_id, RelationshipType.PASSES_PROPS,
                    Evidence(
                        type="react_props",
                        description=f"Component '{usage.name}' receives props: {', '.join(usage.props)}.",
                        file_path=relative_path,
                        line_start=usage.location.line_start,
                        line_end=usage.location.line_end,
                        entity_id=source_id,
                        metadata={"props": usage.props},
                    ),
                )

        for index, hook in enumerate(module.react_hooks):
            hook_id = f"react_hook:{relative_path}:{hook.name}:{hook.location.line_start}:{index}"
            model.add_entity(Entity(
                id=hook_id,
                type=EntityType.REACT_HOOK,
                name=hook.name,
                file_path=relative_path,
                line_start=hook.location.line_start,
                line_end=hook.location.line_end,
                metadata={"owner_component": hook.owner_component},
            ))
            self._add_relationship(
                model,
                component_ids.get(hook.owner_component, module_id),
                hook_id,
                RelationshipType.USES_HOOK,
                Evidence(
                    type="react_hook_call",
                    description=f"Code invokes hook '{hook.name}'.",
                    file_path=relative_path,
                    line_start=hook.location.line_start,
                    line_end=hook.location.line_end,
                    entity_id=hook_id,
                ),
            )



    @staticmethod
    def _resolve_angular_template_components(model):
        components = [
            e for e in model.entities.values()
            if e.type == EntityType.ANGULAR_COMPONENT
            and e.metadata.get("selector")
        ]
        for element in list(model.entities.values()):
            if element.type != EntityType.HTML_ELEMENT or not element.file_path:
                continue
            for component in components:
                selector = component.metadata.get("selector", "")
                if selector.startswith("."):
                    matched = selector[1:] in element.metadata.get("classes", [])
                elif selector.startswith("[") and selector.endswith("]"):
                    matched = selector[1:-1] in element.metadata.get("attributes", {})
                else:
                    matched = selector.lower() == element.name.lower()
                if not matched:
                    continue
                CodebaseBuilder._add_relationship(
                    model, element.id, component.id, RelationshipType.RENDERS,
                    Evidence(
                        type="angular_component_selector",
                        description=f"Template element matches Angular component selector '{selector}'.",
                        file_path=element.file_path,
                        line_start=element.line_start,
                        line_end=element.line_end,
                        entity_id=element.id,
                        metadata={"selector": selector},
                    ),
                )

    def _add_angular_entities(self, model, module_id, relative_path, module):
        component_ids = {}
        for component in module.angular_components:
            cid = f"angular_component:{relative_path}:{component.name}"
            component_ids[component.name] = cid
            model.add_entity(Entity(
                id=cid, type=EntityType.ANGULAR_COMPONENT,
                name=component.name, file_path=relative_path,
                line_start=component.location.line_start,
                line_end=component.location.line_end,
                metadata={
                    "selector": component.selector,
                    "template_url": component.template_url,
                },
            ))
            self._add_relationship(
                model, module_id, cid, RelationshipType.CONTAINS,
                Evidence(
                    type="angular_component_definition",
                    description=f"Angular component {component.name} is defined here.",
                    file_path=relative_path,
                    line_start=component.location.line_start,
                    line_end=component.location.line_end,
                    entity_id=cid,
                ),
            )
            if component.template_url:
                target = posixpath.normpath(posixpath.join(
                    posixpath.dirname(relative_path), component.template_url
                ))
                self._add_relationship(
                    model, cid, f"file:{target}", RelationshipType.USES_TEMPLATE,
                    Evidence(
                        type="angular_template_url",
                        description=f"Component {component.name} references template {component.template_url}.",
                        file_path=relative_path,
                        line_start=component.location.line_start,
                        line_end=component.location.line_end,
                        entity_id=cid,
                    ),
                )

        for service in module.angular_services:
            sid = f"angular_service:{relative_path}:{service.name}"
            model.add_entity(Entity(
                id=sid, type=EntityType.ANGULAR_SERVICE,
                name=service.name, file_path=relative_path,
                line_start=service.location.line_start,
                line_end=service.location.line_end,
                metadata={"provided_in": service.provided_in},
            ))
            self._add_relationship(
                model, module_id, sid, RelationshipType.CONTAINS,
                Evidence(
                    type="angular_service_definition",
                    description=f"Angular injectable service {service.name} is defined here.",
                    file_path=relative_path,
                    line_start=service.location.line_start,
                    line_end=service.location.line_end,
                    entity_id=sid,
                ),
            )

        for injection in module.angular_injections:
            owner = component_ids.get(injection.owner)
            if owner is None:
                owner = f"class:{relative_path}:{injection.owner}"
            candidates = [
                e for e in model.entities.values()
                if e.type == EntityType.ANGULAR_SERVICE
                and e.name == injection.dependency
            ]
            target = candidates[0].id if len(candidates) == 1 else f"symbol:{injection.dependency}"
            self._add_relationship(
                model, owner, target, RelationshipType.INJECTS,
                Evidence(
                    type="angular_constructor_injection",
                    description=f"{injection.owner} constructor declares dependency {injection.dependency}.",
                    file_path=relative_path,
                    line_start=injection.location.line_start,
                    line_end=injection.location.line_end,
                    entity_id=owner,
                    metadata={"dependency": injection.dependency},
                ),
            )

        for index, binding in enumerate(module.angular_bindings):
            bid = f"angular_binding:{relative_path}:{binding.location.line_start}:{index}"
            model.add_entity(Entity(
                id=bid, type=EntityType.ANGULAR_BINDING,
                name=binding.name, file_path=relative_path,
                line_start=binding.location.line_start,
                line_end=binding.location.line_end,
                metadata={
                    "binding_kind": binding.kind,
                    "expression": binding.expression,
                },
            ))
            self._add_relationship(
                model, f"file:{relative_path}", bid, RelationshipType.BINDS,
                Evidence(
                    type="angular_template_binding",
                    description=f"Angular {binding.kind} binding for {binding.name}.",
                    file_path=relative_path,
                    line_start=binding.location.line_start,
                    line_end=binding.location.line_end,
                    entity_id=bid,
                    metadata={"expression": binding.expression},
                ),
            )

    def _add_function(
        self,
        model: CodebaseModel,
        module_id: str,
        function,
        relative_path: str,
    ) -> None:
        function_id = f"function:{relative_path}:{function.name}"

        entity_type = (
            EntityType.TEST
            if function.name.startswith("test_")
            else EntityType.FUNCTION
        )

        model.add_entity(
            Entity(
                id=function_id,
                type=entity_type,
                name=function.name,
                file_path=relative_path,
                line_start=function.location.line_start,
                line_end=function.location.line_end,
                metadata={
                    "parent_class": function.parent_class,
                    "docstring": function.docstring,
                },
            )
        )

        self._add_relationship(
            model,
            module_id,
            function_id,
            RelationshipType.CONTAINS,
            Evidence(
                type="ast_definition",
                description=f"Function '{function.name}' defined in module.",
                file_path=relative_path,
                line_start=function.location.line_start,
                line_end=function.location.line_end,
                entity_id=function_id,
            ),
        )

        self._add_calls(
            model,
            function_id,
            function.calls,
            relative_path,
        )

    def _add_class(
        self,
        model: CodebaseModel,
        module_id: str,
        python_class,
        relative_path: str,
    ) -> None:
        class_id = f"class:{relative_path}:{python_class.name}"

        model.add_entity(
            Entity(
                id=class_id,
                type=EntityType.CLASS,
                name=python_class.name,
                file_path=relative_path,
                line_start=python_class.location.line_start,
                line_end=python_class.location.line_end,
                metadata={
                    "bases": python_class.bases,
                    "docstring": python_class.docstring,
                },
            )
        )

        self._add_relationship(
            model,
            module_id,
            class_id,
            RelationshipType.CONTAINS,
            Evidence(
                type="ast_definition",
                description=f"Class '{python_class.name}' defined in module.",
                file_path=relative_path,
                line_start=python_class.location.line_start,
                line_end=python_class.location.line_end,
                entity_id=class_id,
            ),
        )

        for base in python_class.bases:
            if base:
                base_id = f"symbol:{base}"

                self._add_relationship(
                    model,
                    class_id,
                    base_id,
                    RelationshipType.INHERITS,
                    Evidence(
                        type="ast_inheritance",
                        description=f"Class inherits from '{base}'.",
                        file_path=relative_path,
                        line_start=python_class.location.line_start,
                        line_end=python_class.location.line_end,
                    ),
                )

        for method in python_class.methods:
            method_id = (
                f"method:{relative_path}:{python_class.name}:{method.name}"
            )

            model.add_entity(
                Entity(
                    id=method_id,
                    type=EntityType.METHOD,
                    name=method.name,
                    file_path=relative_path,
                    line_start=method.location.line_start,
                    line_end=method.location.line_end,
                    metadata={
                        "parent_class": python_class.name,
                        "docstring": method.docstring,
                    },
                )
            )

            self._add_relationship(
                model,
                class_id,
                method_id,
                RelationshipType.CONTAINS,
                Evidence(
                    type="ast_definition",
                    description=(
                        f"Class '{python_class.name}' contains "
                        f"method '{method.name}'."
                    ),
                    file_path=relative_path,
                    line_start=method.location.line_start,
                    line_end=method.location.line_end,
                    entity_id=method_id,
                ),
            )

            self._add_calls(
                model,
                method_id,
                method.calls,
                relative_path,
            )

    def _add_import_relationship(
        self,
        model: CodebaseModel,
        source_id: str,
        imported_module: str,
        relative_path: str,
        line_start: int,
        line_end: int,
        imported_names: list[str] | None = None,
    ) -> None:
        # Python uses dotted module names. JavaScript and TypeScript
        # relative imports are resolved against the importing file.
        source_extension = Path(relative_path).suffix.lower()

        if (
            source_extension in {".js", ".jsx", ".ts", ".tsx"}
            and imported_module.startswith(".")
        ):
            import posixpath

            source_directory = Path(relative_path).parent.as_posix()
            normalized = posixpath.normpath(
                posixpath.join(source_directory, imported_module)
            )

            for extension in (".js", ".jsx", ".ts", ".tsx"):
                if normalized.endswith(extension):
                    normalized = normalized[:-len(extension)]
                    break

            target_id = f"module:{normalized}"
        else:
            target_id = f"module:{imported_module.replace('.', '/')}"

        self._add_relationship(
            model,
            source_id,
            target_id,
            RelationshipType.IMPORTS,
            Evidence(
                type="ast_import",
                description=f"Module imports '{imported_module}'.",
                file_path=relative_path,
                line_start=line_start,
                line_end=line_end,
                metadata={
                    "import_specifier": imported_module,
                    "imported_names": list(imported_names or []),
                },
            ),
        )

    def _add_calls(
        self,
        model: CodebaseModel,
        source_id: str,
        calls: list[str],
        relative_path: str,
    ) -> None:
        source_entity = model.get_entity(source_id)

        for call in calls:
            target_id = f"symbol:{call}"

            relationship_type = RelationshipType.CALLS

            if (
                source_entity is not None
                and source_entity.type == EntityType.TEST
            ):
                relationship_type = RelationshipType.TESTS

            self._add_relationship(
                model,
                source_id,
                target_id,
                relationship_type,
                Evidence(
                    type="ast_call",
                    description=f"Code calls '{call}'.",
                    file_path=relative_path,
                ),
            )

    @staticmethod
    def _add_relationship(
        model: CodebaseModel,
        source_id: str,
        target_id: str,
        relationship_type: RelationshipType,
        evidence: Evidence,
    ) -> None:
        relationship_id = (
            f"{relationship_type.value}:{source_id}:{target_id}"
        )

        model.add_relationship(
            Relationship(
                id=relationship_id,
                source_entity_id=source_id,
                target_entity_id=target_id,
                type=relationship_type,
                evidence=[evidence],
            )
        )
