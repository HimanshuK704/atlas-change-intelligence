from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.services.analysis_service import AnalysisService
from app.services.chat_service import ChatService
from app.services.semantic_analyzer import SemanticAnalyzer


app = FastAPI(
    title="ATLAS API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    repository_url: str


class ChatRequest(BaseModel):
    question: str
    analysis_context: dict[str, Any] | None = None



@app.post("/api/chat")
def chat_with_atlas(request: ChatRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if len(question) > 4000:
        raise HTTPException(
            status_code=413,
            detail="Question exceeds the 4000-character limit.",
        )
    return ChatService().answer(question, request.analysis_context)


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "atlas",
    }


@app.post("/api/analyze")
def analyze_repository(request: AnalyzeRequest):
    url = request.repository_url.strip()

    if not (
        url.startswith("https://github.com/")
        or url.startswith("https://gitlab.com/")
    ):
        raise HTTPException(
            status_code=400,
            detail="Only GitHub and GitLab HTTPS repository URLs are supported.",
        )

    temp_dir = Path(tempfile.mkdtemp(prefix="atlas-"))

    try:
        repo_dir = temp_dir / "repo"

        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "2",
                url,
                str(repo_dir),
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        target_commit = run_git(repo_dir, "rev-parse", "HEAD")

        try:
            base_commit = run_git(repo_dir, "rev-parse", "HEAD^")
        except subprocess.CalledProcessError:
            raise HTTPException(
                status_code=400,
                detail="Repository must contain at least two commits.",
            )

        result = AnalysisService().analyze(
            repo_dir,
            base_commit=base_commit,
            target_commit=target_commit,
        )

        response_payload = {
            "repository": request.repository_url,
            "commits": {
                "base": base_commit,
                "target": target_commit,
            },
            "summary": {
                "entities": len(result.model.entities),
                "relationships": len(result.model.relationships),
                "changed_entities": len(result.changed_entities),
                "findings": len(result.findings),
            },
            "changed_entities": [
                {
                    "name": item.changed.entity.name,
                    "type": item.changed.entity.type.value,
                    "file": item.changed.entity.file_path,
                    "change_type": item.changed.change_type,
                    "evidence": item.changed.evidence,
                    "impact": {
                        "direct": [
                            entity.name
                            for entity in item.impact.directly_affected
                        ],
                        "indirect": [
                            entity.name
                            for entity in item.impact.indirectly_affected
                        ],
                    },
                }
                for item in result.changed_entities
            ],
            "findings": [
                {
                    "id": finding.id,
                    "severity": finding.severity,
                    "category": finding.category,
                    "title": finding.title,
                    "description": finding.description,
                    "confidence": finding.confidence,
                    "evidence": finding.evidence,
                    "affected_entities": finding.affected_entities,
                    "source": finding.source,
                }
                for finding in result.findings
            ],
        }

        response_payload["ai_analysis"] = SemanticAnalyzer().analyze(result)
        return response_payload

    except HTTPException:
        raise

    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() or "Git operation failed."
        raise HTTPException(
            status_code=400,
            detail=detail,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

