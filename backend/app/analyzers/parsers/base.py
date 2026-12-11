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
class ParsedModule:
    path: str
    location: ParsedLocation
    imports: list[ParsedImport] = field(default_factory=list)
    functions: list[ParsedFunction] = field(default_factory=list)
    classes: list[ParsedClass] = field(default_factory=list)
    docstring: str | None = None


class LanguageParser(Protocol):
    language: str
    extensions: tuple[str, ...]

    def parse_file(
        self,
        file_path: str | Path,
        display_path: str | None = None,
    ) -> ParsedModule:
        ...