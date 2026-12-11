from pathlib import Path

from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.parsers.python_parser import PythonParser
from app.analyzers.parsers.registry import ParserRegistry
from app.models.codebase import EntityType


def test_registry_selects_python_parser():
    registry = ParserRegistry()

    parser = registry.get_parser("src/example.py")

    assert isinstance(parser, PythonParser)
    assert parser.language == "python"


def test_registry_returns_none_for_unsupported_extension():
    registry = ParserRegistry()

    assert registry.get_parser("src/example.txt") is None
    assert registry.get_parser("src/example.java") is not None
    assert registry.get_parser("src/example.c") is not None
    assert registry.get_parser("src/example.cpp") is not None
    assert registry.get_parser("src/example.go") is not None
    assert registry.get_parser("src/example.rs") is not None
    assert registry.get_parser("src/example.cs") is not None


def test_registry_reports_supported_extensions():
    registry = ParserRegistry()

    assert set(registry.supported_extensions()) == {
        ".c", ".cc", ".cpp", ".cs", ".css", ".cxx",
        ".go", ".h", ".hh", ".hpp", ".hxx",
        ".htm", ".html", ".java", ".js", ".jsx",
        ".py", ".rs", ".ts", ".tsx",
    }


def test_python_adapter_returns_common_parser_model(tmp_path: Path):
    source = tmp_path / "sample.py"
    source.write_text(
        "def calculate(value):\n"
        "    return helper(value)\n"
        "\n"
        "class Example:\n"
        "    def run(self):\n"
        "        calculate(1)\n",
        encoding="utf-8",
    )

    module = PythonParser().parse_file(source, "sample.py")

    assert module.path == "sample.py"
    assert module.functions[0].name == "calculate"
    assert module.functions[0].calls == ["helper"]
    assert module.classes[0].name == "Example"
    assert module.classes[0].methods[0].name == "run"


def test_builder_skips_unsupported_source_extensions(tmp_path: Path):
    (tmp_path / "example.txt").write_text(
        "function example() {}",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(tmp_path, ["example.txt"])

    assert not any(
        entity.type == EntityType.FUNCTION
        for entity in model.entities.values()
    )
    assert not any(
        entity.type == EntityType.MODULE
        for entity in model.entities.values()
    )