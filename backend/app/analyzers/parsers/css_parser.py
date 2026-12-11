from __future__ import annotations

from pathlib import Path

from tree_sitter_language_pack import Pack

from app.analyzers.parsers.base import (
    ParsedCssRule,
    ParsedLocation,
    ParsedModule,
)


class CSSParser:
    """Extract CSS selectors and declarations."""

    language = "css"
    extensions = (".css",)

    def __init__(self) -> None:
        self.parser = Pack.new().parser("css")

    @staticmethod
    def _text(node) -> str:
        if node is None or node.text is None:
            return ""
        return node.text.decode("utf-8", errors="replace")

    @staticmethod
    def _walk(node):
        yield node
        for child in node.children:
            yield from CSSParser._walk(child)

    @staticmethod
    def _location(path: str, node) -> ParsedLocation:
        return ParsedLocation(
            file_path=path,
            line_start=node.start_point.row + 1,
            line_end=node.end_point.row + 1,
        )

    def parse_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> ParsedModule:
        path = Path(file_path)
        relative_path = display_path or str(path)
        source = path.read_text(encoding="utf-8", errors="replace")
        tree = self.parser.parse(source.encode("utf-8"))

        rules = []

        for node in self._walk(tree.root_node):
            if node.type != "rule_set":
                continue

            selectors_node = next(
                (
                    child for child in node.named_children
                    if child.type == "selectors"
                ),
                None,
            )

            block_node = next(
                (
                    child for child in node.named_children
                    if child.type == "block"
                ),
                None,
            )

            if selectors_node is None:
                continue

            selectors = [
                self._text(child).strip()
                for child in selectors_node.named_children
                if self._text(child).strip()
            ]

            classes = []
            ids = []

            for child in self._walk(selectors_node):
                if child.type == "class_name":
                    value = self._text(child).strip()
                    if value and value not in classes:
                        classes.append(value)

                elif child.type == "id_name":
                    value = self._text(child).strip()
                    if value and value not in ids:
                        ids.append(value)

            declarations = {}

            if block_node is not None:
                for child in self._walk(block_node):
                    if child.type != "declaration":
                        continue

                    property_node = next(
                        (
                            item for item in child.named_children
                            if item.type == "property_name"
                        ),
                        None,
                    )

                    value_node = next(
                        (
                            item for item in child.named_children
                            if item.type in (
                                "plain_value",
                                "call_expression",
                                "integer_value",
                                "float_value",
                                "string_value",
                            )
                        ),
                        None,
                    )

                    if property_node is not None:
                        declarations[self._text(property_node)] = (
                            self._text(value_node).strip()
                            if value_node is not None
                            else ""
                        )

            rules.append(
                ParsedCssRule(
                    selectors=selectors,
                    classes=classes,
                    ids=ids,
                    declarations=declarations,
                    location=self._location(relative_path, node),
                )
            )

        return ParsedModule(
            path=relative_path,
            location=ParsedLocation(
                file_path=relative_path,
                line_start=1,
                line_end=max(1, len(source.splitlines())),
            ),
            css_rules=rules,
        )
