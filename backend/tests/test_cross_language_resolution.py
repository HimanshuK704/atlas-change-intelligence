from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.relationship_resolver import RelationshipResolver
from app.models.codebase import RelationshipType


def test_javascript_relative_import_resolves_to_module_and_symbol(tmp_path):
    (tmp_path / "users.js").write_text(
        "export function saveUser() { persist(); }\n",
        encoding="utf-8",
    )

    (tmp_path / "app.js").write_text(
        'import { saveUser } from "./users";\n'
        "function createUser() { saveUser(); }\n",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["users.js", "app.js"],
    )

    RelationshipResolver().resolve(model)

    import_relationships = [
        item for item in model.relationships
        if item.type == RelationshipType.IMPORTS
    ]

    assert len(import_relationships) == 1
    assert import_relationships[0].target_entity_id == "module:users.js"

    save_user = next(
        entity for entity in model.entities.values()
        if entity.name == "saveUser"
    )

    calls = [
        item for item in model.relationships
        if item.type == RelationshipType.CALLS
        and item.target_entity_id == save_user.id
    ]

    assert calls


def test_typescript_relative_import_resolves_across_files(tmp_path):
    (tmp_path / "base.ts").write_text(
        "export class BaseService {}\n",
        encoding="utf-8",
    )

    (tmp_path / "service.ts").write_text(
        'import { BaseService } from "./base";\n'
        "class PaymentService extends BaseService {}\n",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["base.ts", "service.ts"],
    )

    RelationshipResolver().resolve(model)

    imports = [
        item for item in model.relationships
        if item.type == RelationshipType.IMPORTS
    ]

    assert imports[0].target_entity_id == "module:base.ts"

    base_class = next(
        entity for entity in model.entities.values()
        if entity.name == "BaseService"
    )

    inheritance = [
        item for item in model.relationships
        if item.type == RelationshipType.INHERITS
    ]

    assert inheritance
    assert inheritance[0].target_entity_id == base_class.id


def test_imported_symbol_ambiguity_remains_unresolved(tmp_path):
    (tmp_path / "a.js").write_text(
        "export function saveUser() {}\n",
        encoding="utf-8",
    )

    (tmp_path / "b.js").write_text(
        "export function saveUser() {}\n",
        encoding="utf-8",
    )

    (tmp_path / "app.js").write_text(
        'import { saveUser } from "./a";\n'
        "function run() { saveUser(); }\n",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["a.js", "b.js", "app.js"],
    )

    RelationshipResolver().resolve(model)

    calls = [
        item for item in model.relationships
        if item.type == RelationshipType.CALLS
        and item.source_entity_id.endswith(":run")
    ]

    assert calls
    assert calls[0].target_entity_id == "symbol:saveUser"