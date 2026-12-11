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
def test_does_not_mark_every_entity_when_changed_line_matches_nothing():
    from types import SimpleNamespace
    from app.models.codebase import CodebaseModel, Entity, EntityType

    model = CodebaseModel()
    model.add_entity(Entity(
        id="file:sample.py",
        type=EntityType.FILE,
        name="sample.py",
        file_path="sample.py",
        line_start=1,
        line_end=30,
    ))
    model.add_entity(Entity(
        id="function:sample.py:alpha",
        type=EntityType.FUNCTION,
        name="alpha",
        file_path="sample.py",
        line_start=3,
        line_end=8,
    ))
    model.add_entity(Entity(
        id="function:sample.py:beta",
        type=EntityType.FUNCTION,
        name="beta",
        file_path="sample.py",
        line_start=15,
        line_end=20,
    ))

    changed = ChangeMapper().map_changes(
        model,
        [SimpleNamespace(path="sample.py", status="modified")],
        [SimpleNamespace(
            path="sample.py",
            start_line=100,
            line_count=1,
            change_type="modified",
        )],
    )

    assert changed == []


def test_maps_entire_changed_line_range():
    from types import SimpleNamespace
    from app.models.codebase import CodebaseModel, Entity, EntityType

    model = CodebaseModel()
    model.add_entity(Entity(
        id="function:sample.py:alpha",
        type=EntityType.FUNCTION,
        name="alpha",
        file_path="sample.py",
        line_start=5,
        line_end=12,
    ))

    changed = ChangeMapper().map_changes(
        model,
        [SimpleNamespace(path="sample.py", status="modified")],
        [SimpleNamespace(
            path="sample.py",
            start_line=10,
            line_count=2,
            change_type="modified",
        )],
    )

    assert [item.entity.name for item in changed] == ["alpha"]


def test_preserves_evidence_from_multiple_ranges_for_same_entity():
    from types import SimpleNamespace
    from app.models.codebase import CodebaseModel, Entity, EntityType

    model = CodebaseModel()
    model.add_entity(Entity(
        id="function:sample.py:alpha",
        type=EntityType.FUNCTION,
        name="alpha",
        file_path="sample.py",
        line_start=1,
        line_end=20,
    ))

    changed = ChangeMapper().map_changes(
        model,
        [SimpleNamespace(path="sample.py", status="modified")],
        [
            SimpleNamespace(
                path="sample.py",
                start_line=3,
                line_count=1,
                change_type="modified",
            ),
            SimpleNamespace(
                path="sample.py",
                start_line=15,
                line_count=2,
                change_type="modified",
            ),
        ],
    )

    assert len(changed) == 1
    assert "3-3" in changed[0].evidence
    assert "15-16" in changed[0].evidence


def test_zero_line_deletion_does_not_guess_target_entity():
    from types import SimpleNamespace
    from app.models.codebase import CodebaseModel, Entity, EntityType

    model = CodebaseModel()
    model.add_entity(Entity(
        id="function:sample.py:alpha",
        type=EntityType.FUNCTION,
        name="alpha",
        file_path="sample.py",
        line_start=1,
        line_end=10,
    ))

    changed = ChangeMapper().map_changes(
        model,
        [SimpleNamespace(path="sample.py", status="modified")],
        [SimpleNamespace(
            path="sample.py",
            start_line=5,
            line_count=0,
            change_type="deleted",
        )],
    )

    assert changed == []
def test_deleted_lines_map_against_base_model():
    from types import SimpleNamespace
    from app.models.codebase import CodebaseModel, Entity, EntityType

    base_model = CodebaseModel()
    base_model.add_entity(Entity(
        id="function:sample.py:removed",
        type=EntityType.FUNCTION,
        name="removed",
        file_path="sample.py",
        line_start=4,
        line_end=9,
    ))

    target_model = CodebaseModel()
    target_model.add_entity(Entity(
        id="file:sample.py",
        type=EntityType.FILE,
        name="sample.py",
        file_path="sample.py",
        line_start=1,
        line_end=10,
    ))

    changed = ChangeMapper().map_changes(
        target_model,
        [SimpleNamespace(path="sample.py", status="modified")],
        [SimpleNamespace(
            path="sample.py",
            start_line=6,
            line_count=1,
            change_type="deleted",
        )],
        base_model=base_model,
    )

    assert len(changed) == 1
    assert changed[0].entity.name == "removed"
    assert changed[0].change_type == "deleted"