from __future__ import annotations

from pathlib import Path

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
