from __future__ import annotations

from pathlib import Path

from tree_sitter_language_pack import Pack

from app.analyzers.parsers.base import (
    ParsedClass,
    ParsedFunction,
    ParsedImport,
    ParsedLocation,
    ParsedModule,
)


class JavaScriptParser:
    """Tree-sitter adapter for JavaScript, JSX, TypeScript and TSX."""

    language = "javascript"
    extensions = (".js", ".jsx", ".ts", ".tsx")

    _LANGUAGES = {
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "tsx",
    }

    def __init__(self) -> None:
        self.pack = Pack.new()
        self._parsers = {}

    @staticmethod
    def _text(node) -> str:
        if node is None or node.text is None:
            return ""
        return node.text.decode("utf-8", errors="replace")

    @staticmethod
    def _walk(node):
        yield node
        for child in node.children:
            yield from JavaScriptParser._walk(child)

    @staticmethod
    def _location(file_path: str, node) -> ParsedLocation:
        return ParsedLocation(
            file_path=file_path,
            line_start=node.start_point.row + 1,
            line_end=node.end_point.row + 1,
        )

    @staticmethod
    def _name(node) -> str:
        if node is None:
            return ""

        if node.type in ("identifier", "property_identifier", "type_identifier"):
            return JavaScriptParser._text(node)

        return JavaScriptParser._text(node)

    def _get_parser(self, language: str):
        if language not in self._parsers:
            self._parsers[language] = self.pack.parser(language)
        return self._parsers[language]

    def _extract_imports(self, root, file_path: str) -> list[ParsedImport]:
        imports = []

        for node in self._walk(root):
            module_name = None
            names = []

            if node.type == "import_statement":
                source = node.child_by_field_name("source")
                module_name = self._text(source).strip("'\"")

                for child in self._walk(node):
                    if child.type in (
                        "identifier",
                        "property_identifier",
                        "namespace_import",
                        "named_imports",
                    ):
                        value = self._text(child)
                        if value and value not in names:
                            names.append(value)

            elif node.type == "export_statement":
                source = node.child_by_field_name("source")
                if source is not None:
                    module_name = self._text(source).strip("'\"")
                    names.append("*")

            elif node.type == "call_expression":
                function = node.child_by_field_name("function")
                arguments = node.child_by_field_name("arguments")

                if (
                    self._text(function) == "require"
                    and arguments is not None
                    and arguments.named_children
                ):
                    first_argument = arguments.named_children[0]
                    if first_argument.type == "string":
                        module_name = self._text(first_argument).strip("'\"")
                        names.append("require")

            if module_name:
                imports.append(
                    ParsedImport(
                        module=module_name,
                        names=names,
                        location=self._location(file_path, node),
                    )
                )

        return imports

    def _extract_calls(self, node) -> list[str]:
        calls = []

        for child in self._walk(node):
            if child.type != "call_expression":
                continue

            function = child.child_by_field_name("function")
            call_name = self._text(function)

            if call_name:
                # Keep the final identifier for member calls such as api.save()
                call_name = call_name.split(".")[-1]
                if call_name not in calls:
                    calls.append(call_name)

        return calls

    def _extract_functions(
        self,
        root,
        file_path: str,
        excluded_nodes: set[int],
    ) -> list[ParsedFunction]:
        functions = []

        function_types = {
            "function_declaration",
            "generator_function_declaration",
        }

        for node in self._walk(root):
            if node.type not in function_types:
                continue

            name_node = node.child_by_field_name("name")
            name = self._name(name_node)

            if not name:
                continue

            functions.append(
                ParsedFunction(
                    name=name,
                    location=self._location(file_path, node),
                    calls=self._extract_calls(node),
                )
            )

        # Also capture const/let/var functions and arrow functions.
        for node in self._walk(root):
            if node.type != "variable_declarator":
                continue

            value = node.child_by_field_name("value")
            name_node = node.child_by_field_name("name")

            if value is None or value.type not in (
                "arrow_function",
                "function_expression",
                "generator_function",
            ):
                continue

            name = self._name(name_node)
            if not name:
                continue

            functions.append(
                ParsedFunction(
                    name=name,
                    location=self._location(file_path, node),
                    calls=self._extract_calls(value),
                )
            )

        return functions

    def _extract_classes(self, root, file_path: str) -> list[ParsedClass]:
        classes = []

        class_types = {
            "class_declaration",
            "class_expression",
        }

        for node in self._walk(root):
            if node.type not in class_types:
                continue

            name_node = node.child_by_field_name("name")
            name = self._name(name_node) or "<anonymous>"

            body = node.child_by_field_name("body")
            methods = []

            if body is not None:
                for child in body.named_children:
                    if child.type not in (
                        "method_definition",
                        "public_field_definition",
                    ):
                        continue

                    method_name_node = child.child_by_field_name("name")
                    method_name = self._name(method_name_node)

                    if not method_name:
                        continue

                    methods.append(
                        ParsedFunction(
                            name=method_name,
                            location=self._location(file_path, child),
                            parent_class=name,
                            calls=self._extract_calls(child),
                        )
                    )

            bases = []

            # JavaScript and TypeScript grammars represent class inheritance
            # using different node types.
            for heritage in self._walk(node):
                if heritage.type not in ("class_heritage", "extends_clause"):
                    continue

                for child in self._walk(heritage):
                    if child.type in ("identifier", "type_identifier"):
                        value = self._text(child)
                        if value and value not in bases:
                            bases.append(value)

            classes.append(
                ParsedClass(
                    name=name,
                    location=self._location(file_path, node),
                    bases=bases,
                    methods=methods,
                )
            )

        return classes

    def parse_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> ParsedModule:
        path = Path(file_path)
        relative_path = display_path or str(path)
        extension = path.suffix.lower()

        language = self._LANGUAGES.get(extension)
        if language is None:
            raise ValueError(f"Unsupported JavaScript/TypeScript extension: {extension}")

        source = path.read_text(encoding="utf-8", errors="replace")
        tree = self._get_parser(language).parse(source.encode("utf-8"))

        if tree is None:
            raise RuntimeError(f"Tree-sitter failed to parse {relative_path}")

        root = tree.root_node

        return ParsedModule(
            path=relative_path,
            location=ParsedLocation(
                file_path=relative_path,
                line_start=1,
                line_end=max(1, len(source.splitlines())),
            ),
            imports=self._extract_imports(root, relative_path),
            functions=self._extract_functions(root, relative_path, set()),
            classes=self._extract_classes(root, relative_path),
        )