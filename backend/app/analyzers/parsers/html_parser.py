from __future__ import annotations

from pathlib import Path

from tree_sitter_language_pack import Pack

from app.analyzers.parsers.base import (
    ParsedAssetReference,
    ParsedHtmlElement,
    ParsedLocation,
    ParsedModule,
    ParsedAngularBinding,
)


class HTMLParser:
    """Extract HTML elements, attributes and linked assets."""

    language = "html"
    extensions = (".html", ".htm")

    def __init__(self) -> None:
        self.parser = Pack.new().parser("html")

    @staticmethod
    def _text(node) -> str:
        if node is None or node.text is None:
            return ""
        return node.text.decode("utf-8", errors="replace")

    @staticmethod
    def _walk(node):
        yield node
        for child in node.children:
            yield from HTMLParser._walk(child)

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

        elements = []
        references = []
        angular_bindings = []

        for node in self._walk(tree.root_node):
            if node.type not in ("element", "script_element"):
                continue

            start_tag = next(
                (
                    child for child in node.named_children
                    if child.type == "start_tag"
                ),
                None,
            )

            if start_tag is None:
                continue

            tag_node = next(
                (
                    child for child in start_tag.named_children
                    if child.type == "tag_name"
                ),
                None,
            )

            tag = self._text(tag_node).lower()
            attributes = {}

            for child in start_tag.named_children:
                if child.type != "attribute":
                    continue

                name_node = next(
                    (
                        item for item in child.named_children
                        if item.type == "attribute_name"
                    ),
                    None,
                )

                value_node = next(
                    (
                        item for item in self._walk(child)
                        if item.type == "attribute_value"
                    ),
                    None,
                )

                if name_node is None:
                    continue

                name = self._text(name_node)
                value = self._text(value_node) if value_node else ""
                attributes[name] = value

                binding_kind = None
                binding_name = name
                if name.startswith("[(") and name.endswith(")]"):
                    binding_kind, binding_name = "two_way", name[2:-2]
                elif name.startswith("[") and name.endswith("]"):
                    binding_kind, binding_name = "property", name[1:-1]
                elif name.startswith("(") and name.endswith(")"):
                    binding_kind, binding_name = "event", name[1:-1]
                elif name.startswith("*"):
                    binding_kind, binding_name = "structural", name[1:]
                if binding_kind:
                    angular_bindings.append(ParsedAngularBinding(
                        kind=binding_kind,
                        name=binding_name,
                        expression=value,
                        location=self._location(relative_path, child),
                    ))

            location = self._location(relative_path, node)

            elements.append(
                ParsedHtmlElement(
                    tag=tag,
                    attributes=attributes,
                    location=location,
                )
            )

            asset_path = None
            asset_kind = None

            if tag == "link" and attributes.get("href"):
                rel = attributes.get("rel", "").lower()
                if "stylesheet" in rel.split():
                    asset_path = attributes["href"]
                    asset_kind = "stylesheet"

            elif tag == "script" and attributes.get("src"):
                asset_path = attributes["src"]
                asset_kind = "script"

            if asset_path:
                references.append(
                    ParsedAssetReference(
                        path=asset_path,
                        kind=asset_kind,
                        location=location,
                    )
                )

        return ParsedModule(
            path=relative_path,
            location=ParsedLocation(
                file_path=relative_path,
                line_start=1,
                line_end=max(1, len(source.splitlines())),
            ),
            html_elements=elements,
            asset_references=references,
            angular_bindings=angular_bindings,
        )
