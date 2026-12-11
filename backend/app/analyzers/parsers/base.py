from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class ParsedLocation:
    file_path: str
    line_start: int
    line_end: int


@dataclass
class ParsedImport:
    module: str
    names: list[str]
    location: ParsedLocation


@dataclass
class ParsedFunction:
    name: str
    location: ParsedLocation
    parent_class: str | None = None
    docstring: str | None = None
    calls: list[str] = field(default_factory=list)


@dataclass
class ParsedClass:
    name: str
    location: ParsedLocation
    bases: list[str] = field(default_factory=list)
    docstring: str | None = None
    methods: list[ParsedFunction] = field(default_factory=list)


@dataclass
class ParsedHtmlElement:
    tag: str
    attributes: dict[str, str]
    location: ParsedLocation


@dataclass
class ParsedAssetReference:
    path: str
    kind: str
    location: ParsedLocation


@dataclass
class ParsedCssRule:
    selectors: list[str]
    classes: list[str]
    ids: list[str]
    declarations: dict[str, str]
    location: ParsedLocation


@dataclass
class ParsedModule:
    path: str
    location: ParsedLocation
    imports: list[ParsedImport] = field(default_factory=list)
    functions: list[ParsedFunction] = field(default_factory=list)
    classes: list[ParsedClass] = field(default_factory=list)
    docstring: str | None = None
    html_elements: list[ParsedHtmlElement] = field(default_factory=list)
    asset_references: list[ParsedAssetReference] = field(default_factory=list)
    css_rules: list[ParsedCssRule] = field(default_factory=list)


class LanguageParser(Protocol):
    language: str
    extensions: tuple[str, ...]

    def parse_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> ParsedModule:
        ...
