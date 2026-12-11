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
class ParsedReactComponent:
    name: str
    location: ParsedLocation
    kind: str
    exported: bool = False


@dataclass
class ParsedReactUsage:
    name: str
    owner_component: str | None
    props: list[str]
    location: ParsedLocation


@dataclass
class ParsedReactHook:
    name: str
    owner_component: str | None
    location: ParsedLocation


@dataclass
class ParsedAngularComponent:
    name: str
    selector: str
    template_url: str | None
    location: ParsedLocation


@dataclass
class ParsedAngularService:
    name: str
    provided_in: str | None
    location: ParsedLocation


@dataclass
class ParsedAngularInjection:
    owner: str
    dependency: str
    location: ParsedLocation


@dataclass
class ParsedAngularBinding:
    kind: str
    name: str
    expression: str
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
    react_components: list[ParsedReactComponent] = field(default_factory=list)
    react_usages: list[ParsedReactUsage] = field(default_factory=list)
    react_hooks: list[ParsedReactHook] = field(default_factory=list)
    angular_components: list[ParsedAngularComponent] = field(default_factory=list)
    angular_services: list[ParsedAngularService] = field(default_factory=list)
    angular_injections: list[ParsedAngularInjection] = field(default_factory=list)
    angular_bindings: list[ParsedAngularBinding] = field(default_factory=list)


class LanguageParser(Protocol):
    language: str
    extensions: tuple[str, ...]

    def parse_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> ParsedModule:
        ...
