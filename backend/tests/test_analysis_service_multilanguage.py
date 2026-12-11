from pathlib import Path

from app.models.codebase import EntityType
from app.services.analysis_service import AnalysisService


def test_analysis_service_builds_model_from_all_supported_languages(tmp_path: Path):
    samples = {
        "main.py": "def calculate(value):\n    return value\n",
        "app.js": "export function renderApp() { return true; }\n",
        "widget.jsx": "export function Widget() { return <div />; }\n",
        "types.ts": "export function parseValue(value: string) { return value; }\n",
        "view.tsx": "export function View() { return <main />; }\n",
        "index.html": '<div class="card">Hello</div>\n',
        "legacy.htm": "<main>Legacy page</main>\n",
        "styles.css": ".card { color: red; }\n",
    }

    for relative_path, content in samples.items():
        (tmp_path / relative_path).write_text(content, encoding="utf-8")

    model = AnalysisService._build_model(tmp_path)

    file_paths = {
        entity.file_path
        for entity in model.entities.values()
        if entity.type == EntityType.FILE
    }

    assert set(samples).issubset(file_paths)
    assert any(entity.type == EntityType.HTML_ELEMENT for entity in model.entities.values())
    assert any(entity.type == EntityType.STYLE_RULE for entity in model.entities.values())
    assert any(entity.type == EntityType.REACT_COMPONENT for entity in model.entities.values())
