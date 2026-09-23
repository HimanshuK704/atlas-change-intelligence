from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SourceLocation:
    file_path: str
    line_start: int
    line_end: int


@dataclass
class PythonImport:
    module: str
    names: list[str]
    location: SourceLocation


@dataclass
class PythonFunction:
    name: str
    location: SourceLocation
    parent_class: str | None = None
    docstring: str | None = None
    calls: list[str] = field(default_factory=list)


@dataclass
class PythonClass:
    name: str
    location: SourceLocation
    bases: list[str] = field(default_factory=list)
    docstring: str | None = None
    methods: list[PythonFunction] = field(default_factory=list)


@dataclass
class PythonModule:
    path: str
    location: SourceLocation
    imports: list[PythonImport] = field(default_factory=list)
    functions: list[PythonFunction] = field(default_factory=list)
    classes: list[PythonClass] = field(default_factory=list)
    docstring: str | None = None


class PythonASTAnalyzer:
    """Extract deterministic structural information from a Python file."""

    def analyze_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> PythonModule:
        path = Path(file_path)

        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source, filename=str(path))

        relative_path = display_path or path.name

        module = PythonModule(
            path=relative_path,
            location=SourceLocation(
                file_path=relative_path,
                line_start=1,
                line_end=max(1, len(source.splitlines())),
            ),
            docstring=ast.get_docstring(tree),
        )

        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module.imports.append(
                    self._extract_import(node, relative_path)
                )

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                module.functions.append(
                    self._extract_function(node, relative_path)
                )

            elif isinstance(node, ast.ClassDef):
                module.classes.append(
                    self._extract_class(node, relative_path)
                )

        return module

    def _extract_import(
        self,
        node: ast.Import | ast.ImportFrom,
        file_path: str,
    ) -> PythonImport:
        if isinstance(node, ast.Import):
            module = ""
            names = [alias.name for alias in node.names]
        else:
            module = node.module or ""
            names = [alias.name for alias in node.names]

        return PythonImport(
            module=module,
            names=names,
            location=self._location(node, file_path),
        )

    def _extract_class(
        self,
        node: ast.ClassDef,
        file_path: str,
    ) -> PythonClass:
        class_info = PythonClass(
            name=node.name,
            location=self._location(node, file_path),
            bases=[self._name_from_node(base) for base in node.bases],
            docstring=ast.get_docstring(node),
        )

        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                class_info.methods.append(
                    self._extract_function(
                        child,
                        file_path,
                        parent_class=node.name,
                    )
                )

        return class_info

    def _extract_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        file_path: str,
        parent_class: str | None = None,
    ) -> PythonFunction:
        calls = []

        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                name = self._name_from_node(child.func)

                if name:
                    calls.append(name)

        return PythonFunction(
            name=node.name,
            location=self._location(node, file_path),
            parent_class=parent_class,
            docstring=ast.get_docstring(node),
            calls=calls,
        )

    @staticmethod
    def _location(
        node: ast.AST,
        file_path: str,
    ) -> SourceLocation:
        return SourceLocation(
            file_path=file_path,
            line_start=getattr(node, "lineno", 1),
            line_end=getattr(
                node,
                "end_lineno",
                getattr(node, "lineno", 1),
            ),
        )

    @staticmethod
    def _name_from_node(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id

        if isinstance(node, ast.Attribute):
            parts = []

            current = node

            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value

            if isinstance(current, ast.Name):
                parts.append(current.id)

            return ".".join(reversed(parts))

        return ""