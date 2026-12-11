from __future__ import annotations

import json
from typing import Any

from app.services.gemini_service import GeminiNotConfiguredError, GeminiService


class ChatService:
    """Stateless, context-grounded assistant for the ATLAS application."""

    MAX_CONTEXT_CHARS = 25000

    def __init__(self, gemini: GeminiService | None = None) -> None:
        self.gemini = gemini or GeminiService()

    def answer(
        self,
        question: str,
        analysis_context: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        context = analysis_context or {}
        try:
            serialized = json.dumps(context, ensure_ascii=False)
            if len(serialized) > self.MAX_CONTEXT_CHARS:
                return {
                    "status": "context_too_large",
                    "message": (
                        "The supplied analysis context is too large. "
                        "Send a smaller summary of the current analysis."
                    ),
                }
        except (TypeError, ValueError):
            return {
                "status": "invalid_context",
                "message": "Analysis context must contain valid JSON data.",
            }

        if not self.gemini.is_configured:
            return {
                "status": "not_configured",
                "message": (
                    "The ATLAS Help Assistant is not configured yet. "
                    "Set GEMINI_API_KEY on the backend."
                ),
            }

        try:
            answer = self.gemini.answer_question(question, context)
            return {"status": "ok", "answer": answer}
        except GeminiNotConfiguredError:
            return {
                "status": "not_configured",
                "message": "Gemini API key is not configured.",
            }
        except Exception:
            return {
                "status": "unavailable",
                "message": (
                    "The ATLAS Help Assistant is temporarily unavailable. "
                    "Your deterministic analysis data is unaffected."
                ),
            }
