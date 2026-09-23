from pathlib import Path

from app.analyzers.python.ast_analyzer import PythonASTAnalyzer


DEMO_REPOSITORY = Path("examples/demo-repository")


def test_analyzer_extracts_functions_and_classes():
    analyzer = PythonASTAnalyzer()

    result = analyzer.analyze_file(
        DEMO_REPOSITORY / "services/payment.py",
        "services/payment.py",
    )

    assert result.path == "services/payment.py"
    assert len(result.classes) == 1

    payment = result.classes[0]

    assert payment.name == "PaymentService"
    assert len(payment.methods) == 1
    assert payment.methods[0].name == "process_payment"


def test_analyzer_extracts_imports():
    analyzer = PythonASTAnalyzer()

    result = analyzer.analyze_file(
        DEMO_REPOSITORY / "services/checkout.py",
        "services/checkout.py",
    )

    assert len(result.imports) == 1

    imported = result.imports[0]

    assert imported.module == "services.payment"
    assert "PaymentService" in imported.names


def test_analyzer_extracts_function_calls():
    analyzer = PythonASTAnalyzer()

    result = analyzer.analyze_file(
        DEMO_REPOSITORY / "services/checkout.py",
        "services/checkout.py",
    )

    checkout = result.classes[0]
    complete_order = checkout.methods[0]

    assert "PaymentService" in complete_order.calls
    assert "payment.process_payment" in complete_order.calls


def test_analyzer_extracts_source_locations():
    analyzer = PythonASTAnalyzer()

    result = analyzer.analyze_file(
        DEMO_REPOSITORY / "services/payment.py",
        "services/payment.py",
    )

    payment = result.classes[0]

    assert payment.location.file_path == "services/payment.py"
    assert payment.location.line_start > 0
    assert payment.location.line_end >= payment.location.line_start