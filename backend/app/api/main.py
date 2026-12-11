from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator

from app.services.analysis_service import AnalysisService
from app.services.chat_service import ChatService
from app.services.semantic_analyzer import SemanticAnalyzer
from app.services.report_store import persist_report, get_report, list_reports
from app.reporting.report_generator import generate_pdf


app = FastAPI(title="ATLAS API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    repository_url: str
    base_commit: str | None = None
    target_commit: str | None = None

    @model_validator(mode="after")
    def validate_commit_pair(self):
        if (self.base_commit is None) != (self.target_commit is None):
            raise ValueError(
                "base_commit and target_commit must be supplied together."
            )
        return self


class ChatRequest(BaseModel):
    question: str
    analysis_context: dict[str, Any] | None = None


def validate_repository_url(value: str) -> str:
    url = value.strip()
    parsed = urlsplit(url)

    if (
        parsed.scheme != "https"
        or parsed.hostname not in {"github.com", "gitlab.com"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(
            status_code=400,
            detail="Only valid GitHub and GitLab HTTPS repository URLs are supported.",
        )

    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2 or any(part in {".", ".."} for part in parts):
        raise HTTPException(
            status_code=400,
            detail="Repository URL must include an owner/group and repository name.",
        )

    if parts[-1].endswith(".git"):
        parts[-1] = parts[-1][:-4]

    if not parts[-1]:
        raise HTTPException(status_code=400, detail="Invalid repository name.")

    return url


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def clone_repository(url: str, destination: Path, full_history: bool) -> None:
    command = ["git", "clone"]
    if not full_history:
        command.extend(["--depth", "2"])
    command.extend([url, str(destination)])

    subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True,
    )


def resolve_commit(repo: Path, commit: str) -> str:
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", commit):
        raise HTTPException(
            status_code=400,
            detail="Commit IDs must be valid 40- or 64-character hexadecimal hashes.",
        )

    try:
        return run_git(
            repo,
            "rev-parse",
            "--verify",
            "--end-of-options",
            f"{commit}^{{commit}}",
        )
    except subprocess.CalledProcessError:
        raise HTTPException(
            status_code=400,
            detail=f"Commit not found in repository: {commit}",
        )


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "atlas"}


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


@app.get("/api/commits")
def get_repository_commits(
    repository_url: str = Query(..., min_length=1),
    limit: int = Query(default=50, ge=1, le=100),
):
    url = validate_repository_url(repository_url)
    temp_dir = Path(tempfile.mkdtemp(prefix="atlas-commits-"))

    try:
        repo_dir = temp_dir / "repo"
        clone_repository(url, repo_dir, full_history=True)

        output = run_git(
            repo_dir,
            "log",
            f"-{limit}",
            "--format=%H%x1f%s%x1e",
        )

        commits = []
        for entry in output.split("\x1e"):
            entry = entry.strip()
            if not entry:
                continue

            parts = entry.split("\x1f", 1)
            if len(parts) != 2:
                continue

            commits.append({
                "hash": parts[0],
                "message": parts[1],
            })

        return {
            "repository": url,
            "count": len(commits),
            "commits": commits,
        }

    except HTTPException:
        raise
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or "Git operation failed."
        raise HTTPException(status_code=400, detail=detail)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.post("/api/analyze")
def analyze_repository(request: AnalyzeRequest):
    url = validate_repository_url(request.repository_url)
    manual_selection = request.base_commit is not None

    temp_dir = Path(tempfile.mkdtemp(prefix="atlas-"))

    try:
        repo_dir = temp_dir / "repo"
        clone_repository(url, repo_dir, full_history=manual_selection)

        if manual_selection:
            base_commit = resolve_commit(repo_dir, request.base_commit)
            target_commit = resolve_commit(repo_dir, request.target_commit)
            if base_commit == target_commit:
                raise HTTPException(
                    status_code=400,
                    detail="Base and target commits must be different.",
                )
        else:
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
            "repository": url,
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
        response_payload = persist_report(response_payload)
        return response_payload

    except HTTPException:
        raise
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or "Git operation failed."
        raise HTTPException(status_code=400, detail=detail)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
from fastapi import File, Form, UploadFile
from app.services.repository_input_service import (
    analyze_local_repository,
    analyze_remote_patch,
    analyze_zip,
    get_job,
    submit_job,
)


class LocalAnalyzeRequest(BaseModel):
    repository_path: str


class JobAnalyzeRequest(BaseModel):
    repository_url: str


@app.post("/api/analyze/local")
def analyze_local(request: LocalAnalyzeRequest):
    return analyze_local_repository(request.repository_path)


@app.post("/api/analyze/upload")
async def analyze_uploaded_repository(
    archive: UploadFile | None = File(default=None),
    patch: UploadFile | None = File(default=None),
    repository_url: str | None = Form(default=None),
):
    if archive is None and not repository_url:
        raise HTTPException(
            status_code=400,
            detail="Provide a ZIP archive or a repository URL.",
        )

    patch_bytes = await patch.read() if patch else None

    if archive is not None:
        archive_bytes = await archive.read()
        if not archive.filename or not archive.filename.lower().endswith(".zip"):
            raise HTTPException(status_code=400, detail="Archive must be a .zip file.")
        return analyze_zip(archive_bytes, patch_bytes)

    if patch_bytes is None:
        raise HTTPException(status_code=400, detail="A Git diff file is required with a repository URL.")

    url = validate_repository_url(repository_url)
    return analyze_remote_patch(url, patch_bytes)


@app.post("/api/analyze/jobs")
def create_analysis_job(request: JobAnalyzeRequest):
    url = validate_repository_url(request.repository_url)
    return submit_job(analyze_repository, AnalyzeRequest(repository_url=url))


@app.get("/api/jobs/{job_id}")
def analysis_job_status(job_id: str):
    return get_job(job_id)


@app.post("/api/analyze/local/jobs")
def create_local_analysis_job(request: LocalAnalyzeRequest):
    return submit_job(analyze_local_repository, request.repository_path)


@app.get("/api/reports")
def report_history(limit: int = Query(default=50, ge=1, le=200)):
    """Return recent saved analysis reports."""
    return {"reports": list_reports(limit)}


@app.get("/api/reports/{report_id}/json")
def export_report_json(report_id: str):
    try:
        return get_report(report_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Report not found.")
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/reports/{report_id}/pdf")
def export_report_pdf(report_id: str):
    try:
        report = get_report(report_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Report not found.")
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    pdf_bytes = generate_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="atlas-report-{report_id}.pdf"'
        },
    )


@app.get("/api/reports/{report_id}")
def retrieve_report(report_id: str):
    try:
        return get_report(report_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Report not found.")
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
