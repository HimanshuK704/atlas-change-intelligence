from __future__ import annotations

from pathlib import Path
import re

from tree_sitter_language_pack import Pack

from app.analyzers.parsers.base import (
    ParsedClass,
    ParsedFunction,
    ParsedImport,
    ParsedLocation,
    ParsedModule,
    ParsedReactComponent,
    ParsedReactUsage,
    ParsedReactHook,
    ParsedAngularComponent,
    ParsedAngularService,
    ParsedAngularInjection,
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


    @staticmethod
    def _is_jsx_node(node):
        return node.type in {"jsx_element", "jsx_self_closing_element"}

    def _owning_component(self, node, components):
        matches = [
            item for item in components
            if item.location.line_start <= node.start_point.row + 1
            <= item.location.line_end
        ]
        if not matches:
            return None
        return min(
            matches,
            key=lambda item: item.location.line_end - item.location.line_start,
        ).name

    def _extract_react_components(self, root, file_path):
        components = []
        seen = set()

        for node in self._walk(root):
            name = None
            kind = None

            if node.type == "function_declaration":
                candidate = self._name(node.child_by_field_name("name"))
                if candidate and candidate[:1].isupper() and any(
                    self._is_jsx_node(child) for child in self._walk(node)
                ):
                    name, kind = candidate, "function"

            elif node.type == "variable_declarator":
                candidate = self._name(node.child_by_field_name("name"))
                value = node.child_by_field_name("value")
                if (
                    candidate and candidate[:1].isupper()
                    and value is not None
                    and value.type in {"arrow_function", "function_expression"}
                    and any(self._is_jsx_node(child) for child in self._walk(value))
                ):
                    name, kind = candidate, "function"

            elif node.type == "class_declaration":
                candidate = self._name(node.child_by_field_name("name"))
                text = self._text(node)
                has_render = any(
                    child.type == "method_definition"
                    and self._name(child.child_by_field_name("name")) == "render"
                    and any(self._is_jsx_node(item) for item in self._walk(child))
                    for child in self._walk(node)
                )
                if candidate and candidate[:1].isupper() and (
                    "React.Component" in text
                    or "React.PureComponent" in text
                    or "extends Component" in text
                    or "extends PureComponent" in text
                    or has_render
                ):
                    name, kind = candidate, "class"

            if not name or not kind:
                continue

            key = (name, node.start_point.row)
            if key in seen:
                continue
            seen.add(key)

            ancestor = node.parent
            exported = False
            while ancestor is not None:
                if ancestor.type == "export_statement":
                    exported = True
                    break
                if ancestor.type in {"program", "statement_block"}:
                    break
                ancestor = ancestor.parent

            components.append(ParsedReactComponent(
                name=name,
                location=self._location(file_path, node),
                kind=kind,
                exported=exported,
            ))

        return components

    def _extract_react_usages(self, root, file_path, components):
        usages = []
        for node in self._walk(root):
            if node.type not in {"jsx_opening_element", "jsx_self_closing_element"}:
                continue
            named = node.named_children
            if not named:
                continue

            tag = self._text(named[0]).strip()
            name = tag.split(".")[0]
            if not name or not name[0].isupper():
                continue

            props = []
            for child in named[1:]:
                if child.type == "jsx_attribute" and child.named_children:
                    prop = self._text(child.named_children[0])
                    if prop and prop not in props:
                        props.append(prop)

            usages.append(ParsedReactUsage(
                name=name,
                owner_component=self._owning_component(node, components),
                props=props,
                location=self._location(file_path, node),
            ))
        return usages

    def _extract_react_hooks(self, root, file_path, components):
        hooks = []
        for node in self._walk(root):
            if node.type != "call_expression":
                continue
            function = node.child_by_field_name("function")
            name = self._text(function).split(".")[-1]
            if len(name) <= 3 or not name.startswith("use") or not name[3].isupper():
                continue
            hooks.append(ParsedReactHook(
                name=name,
                owner_component=self._owning_component(node, components),
                location=self._location(file_path, node),
            ))
        return hooks



    def _extract_angular(self, source, root, file_path):
        components, services, injections = [], [], []
        class_nodes = {
            self._name(n.child_by_field_name("name")): n
            for n in self._walk(root)
            if n.type == "class_declaration"
            and self._name(n.child_by_field_name("name"))
        }

        decorator_pattern = re.compile(
            r"@(Component|Injectable)\s*\(\s*\{([\s\S]*?)\}\s*\)"
            r"\s*(?:(?:export|default|abstract)\s+)*class\s+([A-Za-z_$][\w$]*)"
        )

        for match in decorator_pattern.finditer(source):
            decorator, metadata, name = match.groups()
            node = class_nodes.get(name)
            if node is None:
                continue

            if decorator == "Component":
                selector_match = re.search(
                    r"\bselector\s*:\s*['\"]([^'\"]+)['\"]", metadata
                )
                template_match = re.search(
                    r"\btemplateUrl\s*:\s*['\"]([^'\"]+)['\"]", metadata
                )
                components.append(ParsedAngularComponent(
                    name=name,
                    selector=selector_match.group(1) if selector_match else "",
                    template_url=template_match.group(1) if template_match else None,
                    location=self._location(file_path, node),
                ))
            else:
                provided_match = re.search(
                    r"\bprovidedIn\s*:\s*['\"]([^'\"]+)['\"]", metadata
                )
                services.append(ParsedAngularService(
                    name=name,
                    provided_in=provided_match.group(1) if provided_match else None,
                    location=self._location(file_path, node),
                ))

        lines = source.splitlines()
        for name, node in class_nodes.items():
            block = "\n".join(lines[node.start_point.row:node.end_point.row + 1])
            constructor = re.search(r"constructor\s*\(([\s\S]*?)\)", block)
            if not constructor:
                continue
            for param in constructor.group(1).split(","):
                dep = re.search(
                    r"(?:private|public|protected|readonly)?\s*"
                    r"\w+\s*:\s*([A-Za-z_$][\w$]*)",
                    param.strip()
                )
                if dep:
                    injections.append(ParsedAngularInjection(
                        owner=name,
                        dependency=dep.group(1),
                        location=self._location(file_path, node),
                    ))

        return components, services, injections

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
        angular_components, angular_services, angular_injections = (
            self._extract_angular(source, root, relative_path)
        )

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
            react_components=self._extract_react_components(root, relative_path),
            react_usages=self._extract_react_usages(
                root, relative_path,
                self._extract_react_components(root, relative_path),
            ),
            react_hooks=self._extract_react_hooks(
                root, relative_path,
                self._extract_react_components(root, relative_path),
            ),
            angular_components=angular_components,
            angular_services=angular_services,
            angular_injections=angular_injections,
        )