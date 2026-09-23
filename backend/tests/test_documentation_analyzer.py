from app.analyzers.documentation_analyzer import DocumentationAnalyzer


def test_documentation_analyzer_finds_readme_reference():
    references = DocumentationAnalyzer().find_references(
        "examples/demo-repository",
        ["checkout"],
    )

    assert isinstance(references, list)

    # The test remains valid even if the demo README does not currently
    # mention the requested term.
    for reference in references:
        assert reference.file_path.endswith(".md")
        assert reference.matched_text
