from pathlib import Path
import subprocess

from app.analyzers.change_mapper import ChangeMapper
from app.analyzers.codebase_builder import CodebaseBuilder
from app.analyzers.git_analyzer import GitAnalyzer
from app.analyzers.relationship_resolver import RelationshipResolver


DEMO_REPOSITORY = Path("examples/demo-repository")


def build_model():
    builder = CodebaseBuilder()

    model = builder.build(
        DEMO_REPOSITORY,
        [
            "services/payment.py",
            "services/checkout.py",
        ],
    )

    return RelationshipResolver().resolve(model)


def test_maps_changed_line_to_entity(tmp_path):
    repository = tmp_path

    subprocess.run(
        ["git", "init"],
        cwd=repository,
        check=True,
        capture_output=True,
    )

    source = repository / "payment.py"
    source.write_text(
        "class PaymentService:\n"
        "    def process_payment(self):\n"
        "        return True\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["git", "add", "."],
        cwd=repository,
        check=True,
        capture_output=True,
    )

    subprocess.run(
        [
            "git",
            "-c",
            "user.name=ATLAS Test",
            "-c",
            "user.email=atlas@test.local",
            "commit",
            "-m",
            "initial",
        ],
        cwd=repository,
        check=True,
        capture_output=True,
    )

    source.write_text(
        "class PaymentService:\n"
        "    def process_payment(self):\n"
        "        return False\n",
        encoding="utf-8",
    )

    git_changes = GitAnalyzer(repository).analyze_working_tree()

    model = CodebaseBuilder().build(
        repository,
        ["payment.py"],
    )

    changed = ChangeMapper().map_changes(
        model,
        git_changes.files,
        git_changes.line_changes,
    )

    names = {change.entity.name for change in changed}

    assert "process_payment" in names


def test_maps_demo_entities():
    model = build_model()

    payment_method = next(
        entity
        for entity in model.entities.values()
        if entity.name == "process_payment"
        and entity.file_path == "services/payment.py"
    )

    changed_file = [
        type(
            "ChangedFileStub",
            (),
            {
                "path": "services/payment.py",
                "status": "modified",
                "old_path": None,
            },
        )()
    ]

    line_changes = [
        type(
            "LineChangeStub",
            (),
            {
                "path": "services/payment.py",
                "start_line": payment_method.line_start,
                "line_count": 1,
                "change_type": "modified",
            },
        )()
    ]

    changed = ChangeMapper().map_changes(
        model,
        changed_file,
        line_changes,
    )

    names = {change.entity.name for change in changed}

    assert "process_payment" in names