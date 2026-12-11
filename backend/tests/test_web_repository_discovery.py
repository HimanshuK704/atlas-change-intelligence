from app.analyzers.repository import RepositoryScanner
from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType


def test_scanner_discovers_and_builds_html_css_relationships(tmp_path):
    (tmp_path / "index.html").write_text(
        """
        <!DOCTYPE html>
        <html>
          <head>
            <link rel="stylesheet" href="styles.css">
          </head>
          <body>
            <div class="card">ATLAS</div>
          </body>
        </html>
        """,
        encoding="utf-8",
    )

    (tmp_path / "styles.css").write_text(
        ".card { color: red; }\n",
        encoding="utf-8",
    )

    snapshot = RepositoryScanner().scan(tmp_path)
    source_paths = {file.path for file in snapshot.source_files}

    assert "index.html" in source_paths
    assert "styles.css" in source_paths

    model = CodebaseBuilder().build(
        tmp_path,
        sorted(source_paths),
    )

    html_elements = [
        entity for entity in model.entities.values()
        if entity.type == EntityType.HTML_ELEMENT
    ]

    style_rules = [
        entity for entity in model.entities.values()
        if entity.type == EntityType.STYLE_RULE
    ]

    assert any(
        "card" in entity.metadata.get("classes", [])
        for entity in html_elements
    )
    assert any(
        "card" in entity.metadata.get("classes", [])
        for entity in style_rules
    )

    assert any(
        relationship.type == RelationshipType.STYLES
        for relationship in model.relationships
    )