from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import HTTPException

from app.services.analysis_service import AnalysisService
from app.services.semantic_analyzer import SemanticAnalyzer
from app.services.report_store import persist_report


MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_EXTRACTED_BYTES = 250 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 10000
MAX_PATCH_BYTES = 5 * 1024 * 1024

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="atlas-analysis")
_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()


def _run(command: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=True,
        timeout=180,
    )
    return result.stdout.strip()


def _git(repo: Path, *args: str) -> str:
    return _run(["git", "-C", str(repo), *args])


def _serialize_result(result: Any, repository: str, commits: dict | None = None) -> dict:
    payload = {
        "repository": repository,
        "commits": commits,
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
                    "direct": [entity.name for entity in item.impact.directly_affected],
                    "indirect": [entity.name for entity in item.impact.indirectly_affected],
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
    payload["ai_analysis"] = SemanticAnalyzer().analyze(result)
    return persist_report(payload)


def _safe_extract(archive_path: Path, destination: Path) -> Path:
    total_size = 0

    try:
        with zipfile.ZipFile(archive_path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise HTTPException(status_code=413, detail="ZIP contains too many entries.")

            for entry in entries:
                name = entry.filename.replace("\\", "/")
                member = PurePosixPath(name)

                if member.is_absolute() or ".." in member.parts:
                    raise HTTPException(status_code=400, detail="ZIP contains an unsafe path.")

                # Reject symbolic links and special filesystem entries.
                mode = (entry.external_attr >> 16) & 0xFFFF
                if mode and (mode & 0o170000) not in (0, 0o100000, 0o040000):
                    raise HTTPException(status_code=400, detail="ZIP contains an unsupported filesystem entry.")

                total_size += entry.file_size
                if total_size > MAX_EXTRACTED_BYTES:
                    raise HTTPException(status_code=413, detail="Extracted ZIP exceeds the 250 MB limit.")

            archive.extractall(destination)

    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid ZIP archive.")

    children = list(destination.iterdir())
    if len(children) == 1 and children[0].is_dir():
        return children[0]
    return destination


def _initialize_snapshot(repo: Path) -> tuple[str, str]:
    _run(["git", "init"], cwd=repo)
    _run(["git", "config", "user.name", "ATLAS"], cwd=repo)
    _run(["git", "config", "user.email", "atlas@localhost"], cwd=repo)

    empty_tree = _run(["git", "hash-object", "-t", "tree", os.devnull], cwd=repo)
    base = _run(
        ["git", "commit-tree", empty_tree, "-m", "ATLAS empty baseline"],
        cwd=repo,
    )
    _run(["git", "add", "-A"], cwd=repo)
    _run(["git", "commit", "--allow-empty", "-m", "ATLAS uploaded snapshot"], cwd=repo)
    target = _git(repo, "rev-parse", "HEAD")
    return base, target


def _apply_patch(repo: Path, patch: bytes) -> str:
    if len(patch) > MAX_PATCH_BYTES:
        raise HTTPException(status_code=413, detail="Patch exceeds the 5 MB limit.")

    try:
        patch_text = patch.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Patch must be UTF-8 text.")

    if not patch_text.strip() or not (
        "diff --git " in patch_text or patch_text.startswith("--- ")
    ):
        raise HTTPException(status_code=400, detail="Uploaded file does not contain a valid Git diff.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".patch") as handle:
        handle.write(patch)
        patch_path = Path(handle.name)

    try:
        _run(["git", "-C", str(repo), "apply", "--check", str(patch_path)])
        _run(["git", "-C", str(repo), "apply", str(patch_path)])
        _run(["git", "-C", str(repo), "add", "-A"])
        _run(
            [
                "git", "-C", str(repo),
                "-c", "user.name=ATLAS",
                "-c", "user.email=atlas@localhost",
                "commit", "--allow-empty", "-m", "ATLAS proposed patch",
            ]
        )
        return _git(repo, "rev-parse", "HEAD")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or "Git could not apply the uploaded patch."
        raise HTTPException(status_code=400, detail=detail)
    finally:
        patch_path.unlink(missing_ok=True)


def analyze_local_repository(repository_path: str) -> dict:
    allowed_root = os.getenv("ATLAS_LOCAL_REPOSITORY_ROOT")
    if not allowed_root:
        raise HTTPException(
            status_code=503,
            detail="Local repository analysis is disabled. Configure ATLAS_LOCAL_REPOSITORY_ROOT.",
        )

    root = Path(allowed_root).resolve()
    requested = Path(repository_path).resolve()

    if not requested.is_dir():
        raise HTTPException(status_code=400, detail="Repository directory does not exist.")

    try:
        requested.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=403, detail="Repository path is outside the configured ATLAS root.")

    result = AnalysisService().analyze(requested)
    return _serialize_result(result, str(requested))


def analyze_zip(archive_bytes: bytes, patch: bytes | None = None) -> dict:
    if len(archive_bytes) > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=413, detail="ZIP upload exceeds the 50 MB limit.")

    with tempfile.TemporaryDirectory(prefix="atlas-upload-") as temp:
        temp_root = Path(temp)
        archive_path = temp_root / "upload.zip"
        archive_path.write_bytes(archive_bytes)

        repo = _safe_extract(archive_path, temp_root / "source")
        base, target = _initialize_snapshot(repo)

        if patch:
            target = _apply_patch(repo, patch)
            base = _git(repo, "rev-parse", f"{target}^")

        result = AnalysisService().analyze(
            repo,
            base_commit=base,
            target_commit=target,
        )
        return _serialize_result(result, "uploaded-zip", {"base": base, "target": target})


def analyze_remote_patch(repository_url: str, patch: bytes) -> dict:
    with tempfile.TemporaryDirectory(prefix="atlas-patch-") as temp:
        repo = Path(temp) / "repo"
        _run(["git", "clone", "--depth", "2", repository_url, str(repo)])
        base = _git(repo, "rev-parse", "HEAD")
        target = _apply_patch(repo, patch)

        result = AnalysisService().analyze(
            repo,
            base_commit=base,
            target_commit=target,
        )
        return _serialize_result(
            result,
            repository_url,
            {"base": base, "target": target},
        )


def _execute_job(job_id: str, operation, *args) -> None:
    with _jobs_lock:
        _jobs[job_id]["status"] = "running"
        _jobs[job_id]["progress"] = 10
        _jobs[job_id]["message"] = "Analysis started."

    try:
        with _jobs_lock:
            _jobs[job_id]["progress"] = 30
            _jobs[job_id]["message"] = "Processing repository input."

        result = operation(*args)

        with _jobs_lock:
            _jobs[job_id]["status"] = "completed"
            _jobs[job_id]["progress"] = 100
            _jobs[job_id]["message"] = "Analysis completed."
            _jobs[job_id]["result"] = result

    except Exception as exc:
        with _jobs_lock:
            _jobs[job_id]["status"] = "failed"
            _jobs[job_id]["message"] = str(exc)
            _jobs[job_id]["progress"] = 100


def submit_job(operation, *args) -> dict:
    job_id = str(uuid.uuid4())
    with _jobs_lock:
        _jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "progress": 0,
            "message": "Waiting for an analysis worker.",
            "result": None,
        }

    _executor.submit(_execute_job, job_id, operation, *args)
    return {
        "job_id": job_id,
        "status": "queued",
        "status_url": f"/api/jobs/{job_id}",
    }


def get_job(job_id: str) -> dict:
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Analysis job not found.")
        return dict(job)
