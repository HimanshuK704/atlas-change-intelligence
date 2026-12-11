from __future__ import annotations

import re
from pathlib import Path

from tree_sitter_language_pack import get_parser

from app.analyzers.parsers.base import (
    ParsedClass,
    ParsedFunction,
    ParsedImport,
    ParsedLocation,
    ParsedModule,
)


LANGUAGES = {
    "java": {
        "extensions": (".java",),
        "imports": {"import_declaration"},
        "functions": {"method_declaration", "constructor_declaration"},
        "classes": {
            "class_declaration", "interface_declaration",
            "enum_declaration", "record_declaration",
        },
        "calls": {"method_invocation"},
    },
    "c": {
        "extensions": (".c", ".h"),
        "imports": {"preproc_include"},
        "functions": {"function_definition"},
        "classes": {"struct_specifier", "union_specifier"},
        "calls": {"call_expression"},
    },
    "cpp": {
        "extensions": (".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx"),
        "imports": {"preproc_include"},
        "functions": {"function_definition"},
        "classes": {
            "class_specifier", "struct_specifier", "union_specifier",
        },
        "calls": {"call_expression"},
    },
    "go": {
        "extensions": (".go",),
        "imports": {"import_spec"},
        "functions": {"function_declaration", "method_declaration"},
        "classes": {"type_spec"},
        "calls": {"call_expression"},
    },
    "rust": {
        "extensions": (".rs",),
        "imports": {"use_declaration"},
        "functions": {"function_item"},
        "classes": {"struct_item", "enum_item", "trait_item", "impl_item"},
        "calls": {"call_expression"},
    },
    "csharp": {
        "extensions": (".cs",),
        "imports": {"using_directive"},
        "functions": {"method_declaration", "constructor_declaration"},
        "classes": {
            "class_declaration", "struct_declaration",
            "interface_declaration", "enum_declaration",
        },
        "calls": {"invocation_expression"},
    },
}


class TreeSitterAdapter:
    """Maps a language-specific Tree-sitter AST into ATLAS ParsedModule."""

    def __init__(self, language: str):
        if language not in LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")
        self.language = language
        self.config = LANGUAGES[language]
        self.extensions = self.config["extensions"]
        self._parser = get_parser(language)

    @staticmethod
    def _text(node):
        if node is None or node.text is None:
            return ""
        return node.text.decode("utf-8", errors="replace")

    @staticmethod
    def _walk(node):
        yield node
        for child in node.children:
            yield from TreeSitterAdapter._walk(child)

    @staticmethod
    def _location(path, node):
        return ParsedLocation(
            file_path=path,
            line_start=node.start_point.row + 1,
            line_end=node.end_point.row + 1,
        )

    def _field(self, node, *names):
        for name in names:
            value = node.child_by_field_name(name)
            if value is not None:
                return value
        return None

    def _identifier(self, node):
        if node is None:
            return ""
        if node.type in {
            "identifier", "type_identifier", "field_identifier",
            "namespace_name", "scoped_identifier",
        }:
            return self._text(node)
        return self._text(node)

    def _calls(self, node):
        result = []
        for child in self._walk(node):
            if child.type not in self.config["calls"]:
                continue
            target = self._field(child, "function", "name")
            name = self._text(target).strip()
            if not name:
                named = child.named_children
                if named:
                    name = self._text(named[0]).strip()
            name = re.split(r"::|\.|->", name)[-1].strip()
            if name and name not in result:
                result.append(name)
        return result

    def _imports(self, root, path):
        imports = []
        for node in self._walk(root):
            if node.type not in self.config["imports"]:
                continue

            raw = self._text(node).strip()
            module = ""

            if self.language in {"java", "csharp"}:
                raw = re.sub(r"^(import|using)\s+", "", raw)
                raw = raw.rstrip(";").strip()
                raw = re.sub(r"^(static|global)\s+", "", raw)
                module = raw
            elif self.language in {"c", "cpp"}:
                path_node = self._field(node, "path")
                module = self._text(path_node).strip().strip('"<>')
            elif self.language == "go":
                path_node = self._field(node, "path")
                module = self._text(path_node).strip().strip('"`')
            elif self.language == "rust":
                argument = self._field(node, "argument")
                module = self._text(argument).strip().rstrip(";")

            if module:
                imports.append(ParsedImport(
                    module=module,
                    names=[],
                    location=self._location(path, node),
                ))
        return imports

    def _class_name(self, node):
        name = self._field(node, "name")
        if name is not None:
            return self._identifier(name)

        if self.language == "rust" and node.type == "impl_item":
            target = self._field(node, "type")
            return self._text(target).strip()

        return ""

    def _bases(self, node):
        bases = []
        accepted = {
            "superclass", "base_list", "base_class_clause",
            "extends_clause", "extends_interfaces",
            "super_interfaces", "type_parameters",
        }
        for child in self._walk(node):
            if child.type not in accepted:
                continue
            for descendant in self._walk(child):
                if descendant.type in {
                    "type_identifier", "identifier", "generic_type",
                    "scoped_type_identifier",
                }:
                    value = self._text(descendant).strip()
                    if value and value not in bases:
                        bases.append(value)
        return bases

    def _function(self, node, path, parent=None):
        name_node = self._field(node, "name", "declarator")
        name = self._identifier(name_node)

        if self.language in {"c", "cpp"} and name_node is not None:
            # Follow the declarator chain instead of collecting every
            # identifier. Parameters may otherwise be mistaken for the
            # function name (for example, "b" in add(int a, int b)).
            declarator = name_node
            while declarator is not None:
                nested = declarator.child_by_field_name("declarator")
                if nested is None:
                    break
                declarator = nested

            if declarator is not None and declarator.type in {
                "identifier", "field_identifier"
            }:
                name = self._text(declarator)

        if not name:
            return None

        return ParsedFunction(
            name=name,
            location=self._location(path, node),
            parent_class=parent,
            calls=self._calls(node),
        )

    def _is_method_node(self, node):
        if node.type not in self.config["functions"]:
            return False
        if self.language == "go":
            return node.type == "method_declaration"
        return True

    def _class_methods(self, node, path, class_name):
        methods = []
        for child in self._walk(node):
            if child is node or not self._is_method_node(child):
                continue
            function = self._function(child, path, class_name)
            if function:
                methods.append(function)

        # Rust impl blocks contain functions but are not ordinary class declarations.
        return methods

    def _extract_classes(self, root, path):
        classes = []
        rust_impls = []

        for node in self._walk(root):
            if node.type not in self.config["classes"]:
                continue

            if self.language == "go":
                declared_type = self._field(node, "type")
                if declared_type is None or declared_type.type not in {
                    "struct_type", "interface_type",
                }:
                    continue

            name = self._class_name(node)
            if not name:
                continue

            methods = self._class_methods(node, path, name)

            parsed_class = ParsedClass(
                name=name,
                location=self._location(path, node),
                bases=self._bases(node),
                methods=methods,
            )

            if self.language == "rust" and node.type == "impl_item":
                rust_impls.append(parsed_class)
            else:
                classes.append(parsed_class)

        if self.language == "go":
            # Go methods are top-level AST nodes. Attach them by receiver type.
            for method_node in self._walk(root):
                if method_node.type != "method_declaration":
                    continue

                receiver = self._field(method_node, "receiver")
                if receiver is None:
                    continue

                receiver_types = {
                    self._text(item).strip()
                    for item in self._walk(receiver)
                    if item.type in {"type_identifier", "identifier"}
                }

                for parsed_class in classes:
                    if parsed_class.name not in receiver_types:
                        continue

                    method = self._function(
                        method_node, path, parsed_class.name
                    )
                    if method and all(
                        existing.name != method.name
                        for existing in parsed_class.methods
                    ):
                        parsed_class.methods.append(method)
                    break

        if self.language == "rust":
            # Rust impl blocks define methods for an existing type.
            # Merge them into that type instead of creating duplicate
            # class-like entities for the same declared type.
            classes_by_name = {item.name: item for item in classes}

            for implementation in rust_impls:
                target = classes_by_name.get(implementation.name)

                if target is None:
                    # The type may be declared in another file or crate.
                    # Preserve the implementation as a standalone container.
                    classes.append(implementation)
                    classes_by_name[implementation.name] = implementation
                    continue

                existing_methods = {method.name for method in target.methods}
                for method in implementation.methods:
                    if method.name not in existing_methods:
                        target.methods.append(method)
                        existing_methods.add(method.name)

        return classes

    def _extract_functions(self, root, path, classes):
        functions = []
        class_ranges = [
            (item.location.line_start, item.location.line_end)
            for item in classes
        ]

        for node in self._walk(root):
            if node.type not in self.config["functions"]:
                continue

            if self.language == "go" and node.type == "method_declaration":
                continue

            if self.language == "rust":
                ancestor = node.parent
                inside_impl = False
                while ancestor is not None:
                    if ancestor.type == "impl_item":
                        inside_impl = True
                        break
                    ancestor = ancestor.parent
                if inside_impl:
                    continue

            function = self._function(node, path)
            if function is None:
                continue

            line = function.location.line_start
            if any(start <= line <= end for start, end in class_ranges):
                continue

            functions.append(function)

        return functions

    def parse_file(self, file_path, display_path=None):
        path = Path(file_path)
        relative_path = display_path or str(path)
        source = path.read_text(encoding="utf-8", errors="replace")
        tree = self._parser.parse(source.encode("utf-8"))

        if tree is None:
            raise RuntimeError(f"Tree-sitter failed to parse {relative_path}")

        root = tree.root_node
        classes = self._extract_classes(root, relative_path)

        return ParsedModule(
            path=relative_path,
            location=ParsedLocation(
                file_path=relative_path,
                line_start=1,
                line_end=max(1, len(source.splitlines())),
            ),
            imports=self._imports(root, relative_path),
            functions=self._extract_functions(root, relative_path, classes),
            classes=classes,
        )
