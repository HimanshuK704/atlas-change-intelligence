from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.encoders import jsonable_encoder


def _database_path() -> Path:
    configured = os.getenv("ATLAS_REPORT_DB_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "data" / "atlas_reports.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def initialize_report_store() -> None:
    with _connect() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                report_id TEXT PRIMARY KEY,
                repository TEXT NOT NULL,
                created_at TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                sha256 TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_reports_created_at
            ON reports(created_at DESC)
        """)


def persist_report(payload: dict[str, Any]) -> dict[str, Any]:
    initialize_report_store()

    report = jsonable_encoder(payload)
    report_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    report["report_id"] = report_id
    report["created_at"] = created_at

    canonical = _canonical_json(report)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    summary = report.get("summary") or {}
    repository = str(report.get("repository") or "unknown")

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO reports
                (report_id, repository, created_at, summary_json, payload_json, sha256)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                repository,
                created_at,
                _canonical_json(summary),
                canonical,
                digest,
            ),
        )

    return report


def get_report(report_id: str) -> dict[str, Any]:
    initialize_report_store()
    with _connect() as connection:
        row = connection.execute(
            "SELECT payload_json, sha256 FROM reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()

    if row is None:
        raise KeyError(report_id)

    payload = json.loads(row["payload_json"])
    actual = hashlib.sha256(
        _canonical_json(payload).encode("utf-8")
    ).hexdigest()

    if not hmac.compare_digest(actual, row["sha256"]):
        raise ValueError("Stored report integrity verification failed.")

    payload["integrity"] = {
        "algorithm": "SHA-256",
        "verified": True,
        "digest": actual,
    }
    return payload


def list_reports(limit: int = 50) -> list[dict[str, Any]]:
    initialize_report_store()
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT report_id, repository, created_at, summary_json, sha256
            FROM reports
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        {
            "report_id": row["report_id"],
            "repository": row["repository"],
            "created_at": row["created_at"],
            "summary": json.loads(row["summary_json"]),
            "integrity_sha256": row["sha256"],
        }
        for row in rows
    ]
