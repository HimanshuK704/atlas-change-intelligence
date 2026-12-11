from app.services.chat_service import ChatService


class FakeGemini:
    is_configured = True

    def __init__(self, answer="ATLAS maps changes to potentially affected code."):
        self.answer = answer
        self.received_question = None
        self.received_context = None

    def answer_question(self, question, analysis_context=None):
        self.received_question = question
        self.received_context = analysis_context
        return self.answer


def test_chat_returns_grounded_answer():
    gemini = FakeGemini("The changed function affects format_total.")
    result = ChatService(gemini).answer(
        "What is affected?",
        {"findings": [{"id": "finding-1"}]},
    )

    assert result == {
        "status": "ok",
        "answer": "The changed function affects format_total.",
    }
    assert gemini.received_question == "What is affected?"
    assert gemini.received_context == {"findings": [{"id": "finding-1"}]}


def test_chat_reports_missing_api_configuration():
    gemini = FakeGemini()
    gemini.is_configured = False

    result = ChatService(gemini).answer("Explain ATLAS.")

    assert result["status"] == "not_configured"
    assert "GEMINI_API_KEY" in result["message"]


def test_chat_rejects_oversized_context():
    gemini = FakeGemini()
    result = ChatService(gemini).answer(
        "Explain this analysis.",
        {"large": "x" * (ChatService.MAX_CONTEXT_CHARS + 1)},
    )

    assert result["status"] == "context_too_large"
    assert gemini.received_question is None


def test_chat_handles_provider_failure_without_crashing():
    class FailingGemini(FakeGemini):
        def answer_question(self, question, analysis_context=None):
            raise RuntimeError("provider unavailable")

    result = ChatService(FailingGemini()).answer("Explain this finding.")

    assert result["status"] == "unavailable"
    assert "temporarily unavailable" in result["message"]


def test_chat_rejects_non_json_context():
    result = ChatService(FakeGemini()).answer(
        "Explain this.",
        {"bad": object()},
    )

    assert result["status"] == "invalid_context"
