from pathlib import Path

import pytest

from app.analyzers.parsers.multilanguage_parsers import (
    JavaParser, CParser, CppParser, GoParser, RustParser, CSharpParser,
)
from app.analyzers.parsers.registry import ParserRegistry
from app.analyzers.repository import RepositoryScanner
from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType


CASES = [
    (
        JavaParser, "sample.java",
        "import java.util.List;\n"
        "class Calculator extends BaseCalculator {\n"
        " int add(int a, int b) { return helper(a,b); }\n"
        " int helper(int a, int b) { return a+b; }\n"
        "}\n",
        "Calculator", "add", "helper",
    ),
    (
        CParser, "sample.c",
        "#include <stdio.h>\n"
        "int add(int a, int b) { return helper(a,b); }\n"
        "int helper(int a, int b) { return a+b; }\n",
        None, "add", "helper",
    ),
    (
        CppParser, "sample.cpp",
        "#include <vector>\n"
        "class Calculator : public BaseCalculator {\n"
        "public:\n"
        " int add(int a, int b) { return helper(a,b); }\n"
        " int helper(int a, int b) { return a+b; }\n"
        "};\n",
        "Calculator", "add", "helper",
    ),
    (
        GoParser, "sample.go",
        'package main\nimport "fmt"\n'
        "type Calculator struct {}\n"
        "func (c *Calculator) Add(a int, b int) int { return helper(a,b) }\n"
        "func helper(a int, b int) int { fmt.Println(a); return a+b }\n",
        "Calculator", "Add", "helper",
    ),
    (
        RustParser, "sample.rs",
        "use std::collections::HashMap;\n"
        "struct Calculator;\n"
        "impl Calculator { fn add(&self, a:i32, b:i32)->i32 { helper(a,b) } }\n"
        "fn helper(a:i32, b:i32)->i32 { a+b }\n",
        "Calculator", "add", "helper",
    ),
    (
        CSharpParser, "sample.cs",
        "using System;\n"
        "class Calculator : BaseCalculator {\n"
        " public int Add(int a, int b) { return Helper(a,b); }\n"
        " private int Helper(int a, int b) { return a+b; }\n"
        "}\n",
        "Calculator", "Add", "Helper",
    ),
]


@pytest.mark.parametrize(
    "parser_type,filename,source,class_name,method_name,called_name",
    CASES,
)
def test_language_parser_extracts_symbols(
    tmp_path, parser_type, filename, source,
    class_name, method_name, called_name,
):
    path = tmp_path / filename
    path.write_text(source, encoding="utf-8")

    module = parser_type().parse_file(path, filename)

    all_functions = list(module.functions)
    for parsed_class in module.classes:
        all_functions.extend(parsed_class.methods)

    names = {item.name for item in all_functions}
    assert method_name in names
    assert any(called_name in item.calls for item in all_functions)

    if class_name:
        assert any(item.name == class_name for item in module.classes)

    assert module.path == filename
    assert module.location.line_end >= 1


def test_registry_registers_all_six_languages():
    registry = ParserRegistry()

    expected = {
        ".java", ".c", ".h", ".cc", ".cpp", ".cxx",
        ".hpp", ".hh", ".hxx", ".go", ".rs", ".cs",
    }
    assert expected.issubset(set(registry.supported_extensions()))

    for extension in expected:
        assert registry.get_parser("src/sample" + extension) is not None


def test_repository_scanner_recognizes_all_six_languages(tmp_path):
    extensions = [
        ".java", ".c", ".h", ".cpp", ".hpp", ".go", ".rs", ".cs",
    ]
    for extension in extensions:
        (tmp_path / f"sample{extension}").write_text("// sample", encoding="utf-8")

    snapshot = RepositoryScanner().scan(tmp_path)
    source_paths = {item.path for item in snapshot.source_files}

    assert {f"sample{extension}" for extension in extensions}.issubset(source_paths)


@pytest.mark.parametrize(
    "parser_type,filename,source,class_name,function_name",
    [
        (
            JavaParser, "Main.java",
            "class Main { int run() { return helper(); } int helper(){return 1;} }",
            "Main", "helper",
        ),
        (
            CParser, "main.c",
            "int run(){return helper();} int helper(){return 1;}",
            None, "helper",
        ),
        (
            CppParser, "main.cpp",
            "class Main { public: int run(){return helper();} int helper(){return 1;} };",
            "Main", "helper",
        ),
        (
            GoParser, "main.go",
            "package main\nfunc run() int { return helper() }\nfunc helper() int { return 1 }",
            None, "helper",
        ),
        (
            RustParser, "main.rs",
            "fn run() -> i32 { helper() }\nfn helper() -> i32 { 1 }",
            None, "helper",
        ),
        (
            CSharpParser, "Main.cs",
            "class Main { int Run(){return Helper();} int Helper(){return 1;} }",
            "Main", "Helper",
        ),
    ],
)
def test_codebase_builder_builds_multilanguage_functions(
    tmp_path, parser_type, filename, source, class_name, function_name,
):
    path = tmp_path / filename
    path.write_text(source, encoding="utf-8")

    model = CodebaseBuilder().build(tmp_path, [filename])

    assert any(
        entity.name == function_name
        and entity.type in {EntityType.FUNCTION, EntityType.METHOD}
        for entity in model.entities.values()
    )

    assert any(
        relationship.type == RelationshipType.CALLS
        for relationship in model.relationships
    )

    if class_name:
        assert any(
            entity.name == class_name and entity.type == EntityType.CLASS
            for entity in model.entities.values()
        )


def test_rust_impl_methods_merge_into_declared_type(tmp_path):
    from app.analyzers.parsers.multilanguage_parsers import RustParser

    source = tmp_path / "calculator.rs"
    source.write_text(
        "struct Calculator {}\n"
        "impl Calculator {\n"
        "    fn add(&self, a: i32, b: i32) -> i32 { helper(a, b) }\n"
        "}\n"
        "fn helper(a: i32, b: i32) -> i32 { a + b }\n",
        encoding="utf-8",
    )

    module = RustParser().parse_file(source, "calculator.rs")

    calculator_types = [
        item for item in module.classes
        if item.name == "Calculator"
    ]

    assert len(calculator_types) == 1
    assert [method.name for method in calculator_types[0].methods] == ["add"]
    assert calculator_types[0].methods[0].parent_class == "Calculator"
    assert any(function.name == "helper" for function in module.functions)
    assert module.classes[0].methods[0].calls == ["helper"]
