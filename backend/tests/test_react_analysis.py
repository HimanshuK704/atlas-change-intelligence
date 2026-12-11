from app.analyzers.parsers.javascript_parser import JavaScriptParser
from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType


def test_react_parser_extracts_components_props_and_hooks(tmp_path):
    source = """
import { useState } from "react";
export function Dashboard() {
    const [count, setCount] = useState(0);
    return <UserCard name="Alex" active={true} />;
}
"""
    path = tmp_path / "Dashboard.tsx"
    path.write_text(source, encoding="utf-8")
    module = JavaScriptParser().parse_file(path, "Dashboard.tsx")

    assert any(c.name == "Dashboard" and c.exported for c in module.react_components)
    usage = next(u for u in module.react_usages if u.name == "UserCard")
    assert usage.owner_component == "Dashboard"
    assert set(usage.props) == {"name", "active"}
    assert any(h.name == "useState" and h.owner_component == "Dashboard" for h in module.react_hooks)


def test_react_builder_creates_component_relationships(tmp_path):
    (tmp_path / "Dashboard.jsx").write_text(
        'export const Dashboard = () => { const [x, setX] = useState(0); return <UserCard title="Hello" />; };',
        encoding="utf-8",
    )
    (tmp_path / "UserCard.jsx").write_text(
        'export default function UserCard() { return <article />; }',
        encoding="utf-8",
    )
    model = CodebaseBuilder().build(tmp_path, ["Dashboard.jsx", "UserCard.jsx"])

    components = [e for e in model.entities.values() if e.type == EntityType.REACT_COMPONENT]
    assert {e.name for e in components} == {"Dashboard", "UserCard"}
    assert any(r.type == RelationshipType.RENDERS for r in model.relationships)
    assert any(r.type == RelationshipType.PASSES_PROPS for r in model.relationships)
    assert any(r.type == RelationshipType.USES_HOOK for r in model.relationships)
