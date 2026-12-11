from __future__ import annotations

from pathlib import Path

from app.analyzers.python.ast_analyzer import PythonASTAnalyzer
from app.analyzers.parsers.base import (
    ParsedClass,
    ParsedFunction,
    ParsedImport,
    ParsedLocation,
    ParsedModule,
)


class PythonParser:
    """Adapts the existing Python AST analyzer to ATLAS's common parser model."""

    language = "python"
    extensions = (".py",)

    def __init__(self) -> None:
        self.analyzer = PythonASTAnalyzer()

    def parse_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> ParsedModule:
        module = self.analyzer.analyze_file(file_path, display_path)

        def convert_location(location) -> ParsedLocation:
            return ParsedLocation(
                file_path=location.file_path,
                line_start=location.line_start,
                line_end=location.line_end,
            )

        def convert_function(function) -> ParsedFunction:
            return ParsedFunction(
                name=function.name,
                location=convert_location(function.location),
                parent_class=function.parent_class,
                docstring=function.docstring,
                calls=list(function.calls),
            )

        classes = [
            ParsedClass(
                name=python_class.name,
                location=convert_location(python_class.location),
                bases=list(python_class.bases),
                docstring=python_class.docstring,
                methods=[
                    convert_function(method)
                    for method in python_class.methods
                ],
            )
            for python_class in module.classes
        ]

        return ParsedModule(
            path=module.path,
            location=convert_location(module.location),
            imports=[
                ParsedImport(
                    module=item.module,
                    names=list(item.names),
                    location=convert_location(item.location),
                )
                for item in module.imports
            ],
            functions=[
                convert_function(function)
                for function in module.functions
            ],
            classes=classes,
            docstring=module.docstring,
        )