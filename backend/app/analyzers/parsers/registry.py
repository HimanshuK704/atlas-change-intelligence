from __future__ import annotations

from pathlib import Path

from app.analyzers.parsers.base import LanguageParser
from app.analyzers.parsers.python_parser import PythonParser
from app.analyzers.parsers.javascript_parser import JavaScriptParser
from app.analyzers.parsers.html_parser import HTMLParser
from app.analyzers.parsers.css_parser import CSSParser
from app.analyzers.parsers.multilanguage_parsers import (
    JavaParser, CParser, CppParser, GoParser, RustParser, CSharpParser,
)


class ParserRegistry:
    """Selects a language parser using a source file extension."""

    def __init__(self, parsers: list[LanguageParser] | None = None) -> None:
        registered = (
            parsers
            if parsers is not None
            else [
                PythonParser(),
                JavaScriptParser(),
                HTMLParser(),
                CSSParser(),
                JavaParser(),
                CParser(),
                CppParser(),
                GoParser(),
                RustParser(),
                CSharpParser(),
            ]
        )

        self._parsers: dict[str, LanguageParser] = {}

        for parser in registered:
            for extension in parser.extensions:
                normalized = extension.lower()

                if normalized in self._parsers:
                    raise ValueError(
                        f"Multiple parsers registered for {normalized}"
                    )

                self._parsers[normalized] = parser

    def get_parser(self, file_path: str) -> LanguageParser | None:
        return self._parsers.get(Path(file_path).suffix.lower())

    def supported_extensions(self) -> tuple[str, ...]:
        return tuple(sorted(self._parsers))
