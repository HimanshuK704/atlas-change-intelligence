from app.analyzers.parsers.html_parser import HTMLParser
from app.analyzers.parsers.css_parser import CSSParser
from app.analyzers.parsers.registry import ParserRegistry
from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType


def test_html_parser_extracts_elements_and_assets(tmp_path):
    source = """
    <div id="app" class="container active">
        <script src="./app.js"></script>
        <link rel="stylesheet" href="./styles.css">
    </div>
    """

    file_path = tmp_path / "index.html"
    file_path.write_text(source, encoding="utf-8")

    result = HTMLParser().parse_file(file_path, "index.html")

    assert any(
        element.tag == "div"
        and element.attributes.get("id") == "app"
        and "container" in element.attributes.get("class", "")
        for element in result.html_elements
    )

    assert {reference.kind for reference in result.asset_references} == {
        "script",
        "stylesheet",
    }


def test_css_parser_extracts_selectors_and_declarations(tmp_path):
    source = """
    .container.active, #app {
        display: flex;
        color: red;
    }
    """

    file_path = tmp_path / "styles.css"
    file_path.write_text(source, encoding="utf-8")

    result = CSSParser().parse_file(file_path, "styles.css")

    assert len(result.css_rules) == 1

    rule = result.css_rules[0]

    assert "container" in rule.classes
    assert "active" in rule.classes
    assert "app" in rule.ids
    assert rule.declarations.get("display") == "flex"
    assert rule.declarations.get("color") == "red"


def test_parser_registry_includes_html_and_css():
    registry = ParserRegistry()
    extensions = registry.supported_extensions()

    assert ".html" in extensions
    assert ".htm" in extensions
    assert ".css" in extensions


def test_builder_creates_html_and_css_entities(tmp_path):
    (tmp_path / "index.html").write_text(
        '<div id="app" class="container"></div>'
        '<link rel="stylesheet" href="./styles.css">',
        encoding="utf-8",
    )

    (tmp_path / "styles.css").write_text(
        ".container { display: flex; } #app { color: red; }",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["index.html", "styles.css"],
    )

    assert any(
        entity.type == EntityType.HTML_ELEMENT
        for entity in model.entities.values()
    )

    assert any(
        entity.type == EntityType.STYLE_RULE
        for entity in model.entities.values()
    )

    assert any(
        relationship.type == RelationshipType.STYLES
        for relationship in model.relationships
    )


def test_builder_does_not_match_unlinked_stylesheet(tmp_path):
    (tmp_path / "index.html").write_text(
        '<div class="container"></div>',
        encoding="utf-8",
    )

    (tmp_path / "unrelated.css").write_text(
        ".container { color: red; }",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["index.html", "unrelated.css"],
    )

    assert not any(
        relationship.type == RelationshipType.STYLES
        for relationship in model.relationships
    )
