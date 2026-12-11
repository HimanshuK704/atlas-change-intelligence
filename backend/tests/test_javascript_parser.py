from pathlib import Path

from app.analyzers.parsers.javascript_parser import JavaScriptParser
from app.analyzers.parsers.registry import ParserRegistry
from app.analyzers.codebase_builder import CodebaseBuilder
from app.models.codebase import EntityType, RelationshipType


def test_registry_supports_javascript_and_typescript():
    registry = ParserRegistry()

    assert registry.get_parser("src/app.js") is not None
    assert registry.get_parser("src/app.jsx") is not None
    assert registry.get_parser("src/app.ts") is not None
    assert registry.get_parser("src/app.tsx") is not None

    assert ".js" in registry.supported_extensions()
    assert ".jsx" in registry.supported_extensions()
    assert ".ts" in registry.supported_extensions()
    assert ".tsx" in registry.supported_extensions()


def test_javascript_parser_extracts_imports_functions_and_calls(tmp_path):
    source = '''
import { saveUser } from "./users";

function createUser() {
    saveUser();
}

const removeUser = () => {
    deleteUser();
};
'''

    file_path = tmp_path / "app.js"
    file_path.write_text(source, encoding="utf-8")

    module = JavaScriptParser().parse_file(file_path, "app.js")

    assert any(item.module == "./users" for item in module.imports)

    function_names = {item.name for item in module.functions}
    assert "createUser" in function_names
    assert "removeUser" in function_names

    create_user = next(
        item for item in module.functions if item.name == "createUser"
    )
    assert "saveUser" in create_user.calls


def test_typescript_parser_extracts_class_and_methods(tmp_path):
    source = '''
class UserService extends BaseService {
    getUser() {
        fetchUser();
    }

    deleteUser() {
        removeUser();
    }
}
'''

    file_path = tmp_path / "users.ts"
    file_path.write_text(source, encoding="utf-8")

    module = JavaScriptParser().parse_file(file_path, "users.ts")

    assert len(module.classes) == 1

    user_class = module.classes[0]

    assert user_class.name == "UserService"
    assert "BaseService" in user_class.bases

    method_names = {method.name for method in user_class.methods}
    assert "getUser" in method_names
    assert "deleteUser" in method_names


def test_builder_creates_entities_for_javascript_and_typescript(tmp_path):
    (tmp_path / "app.js").write_text(
        "function startApp() { initialize(); }\n",
        encoding="utf-8",
    )

    (tmp_path / "service.ts").write_text(
        "class Service { run() { execute(); } }\n",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["app.js", "service.ts"],
    )

    entities = list(model.entities.values())

    assert any(
        entity.name == "startApp" and entity.type == EntityType.FUNCTION
        for entity in entities
    )

    assert any(
        entity.name == "Service" and entity.type == EntityType.CLASS
        for entity in entities
    )

    assert any(
        entity.name == "run" and entity.type == EntityType.METHOD
        for entity in entities
    )


def test_builder_keeps_python_and_javascript_module_names(tmp_path):
    (tmp_path / "main.py").write_text(
        "def python_entry():\n    pass\n",
        encoding="utf-8",
    )

    (tmp_path / "main.js").write_text(
        "function javascriptEntry() {}\n",
        encoding="utf-8",
    )

    model = CodebaseBuilder().build(
        tmp_path,
        ["main.py", "main.js"],
    )

    module_names = {
        entity.name
        for entity in model.entities.values()
        if entity.type == EntityType.MODULE
    }

    assert "main" in module_names

    function_names = {
        entity.name
        for entity in model.entities.values()
        if entity.type == EntityType.FUNCTION
    }

    assert "python_entry" in function_names
    assert "javascriptEntry" in function_names