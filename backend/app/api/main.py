from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.services.analysis_service import AnalysisService


app = FastAPI(
    title="ATLAS",
    description="AI-Assisted Software Change Intelligence",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

analysis_service = AnalysisService()


class AnalyzeRequest(BaseModel):
    repository_url: str


@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "atlas",
    }


@app.post("/api/analyze")
def analyze(request: AnalyzeRequest) -> dict:
    repository_url = request.repository_url.strip()

    if not repository_url.startswith(
        ("https://github.com/", "https://gitlab.com/")
    ):
        raise HTTPException(
            status_code=400,
            detail="Please provide a public GitHub or GitLab repository URL.",
        )

    temp_dir = Path(tempfile.mkdtemp(prefix="atlas_repo_"))
    repository = temp_dir / "repo"

    try:
        clone = subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "2",
                repository_url,
                str(repository),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )

        if clone.returncode != 0:
            raise HTTPException(
                status_code=400,
                detail="Could not clone the repository. Make sure the URL is public and valid.",
            )

        previous = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD^"],
            capture_output=True,
            text=True,
        )

        if previous.returncode != 0:
            raise HTTPException(
                status_code=400,
                detail="Repository must contain at least two commits.",
            )

        previous_commit = previous.stdout.strip()

        restore = subprocess.run(
            [
                "git",
                "-C",
                str(repository),
                "restore",
                "--source",
                previous_commit,
                "--worktree",
                "--",
                ".",
            ],
            capture_output=True,
            text=True,
        )

        if restore.returncode != 0:
            raise HTTPException(
                status_code=500,
                detail="Could not prepare the repository change for analysis.",
            )

        analysis = analysis_service.analyze(repository)

        return {
            "repository": repository_url,
            "entities": len(analysis.model.entities),
            "relationships": len(analysis.model.relationships),
            "changed_entities": [
                {
                    "id": item.changed.entity.id,
                    "name": item.changed.entity.name,
                    "type": item.changed.entity.type.value,
                    "file_path": item.changed.entity.file_path,
                    "line_start": item.changed.entity.line_start,
                    "line_end": item.changed.entity.line_end,
                    "change_type": item.changed.change_type,
                    "evidence": item.changed.evidence,
                    "direct_impact": [
                        entity.id
                        for entity in item.impact.directly_affected
                    ],
                    "indirect_impact": [
                        entity.id
                        for entity in item.impact.indirectly_affected
                    ],
                }
                for item in analysis.changed_entities
            ],
            "findings": [
                finding.to_dict()
                for finding in analysis.findings
            ],
        }

    except HTTPException:
        raise

    except subprocess.TimeoutExpired as exc:
        raise HTTPException(
            status_code=408,
            detail="Repository operation timed out.",
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
