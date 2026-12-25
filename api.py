from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from audit_service import execute_audit, load_demo_results, validate_fields
from dnotifier_client import ClientInfo, get_client


MAX_UPLOAD_BYTES = 200 * 1024 * 1024
AUDIO_TYPES = {"mp3", "wav", "m4a", "ogg", "flac", "webm"}


@dataclass
class RunRecord:
    id: str
    status: str
    phase: str
    demo: bool
    recording: Optional[dict] = None
    field_count: int = 0
    findings: list[dict] = field(default_factory=list)
    extractor_meta: dict = field(default_factory=dict)
    verifier_meta: dict = field(default_factory=dict)
    error: Optional[dict] = None
    task: Optional[asyncio.Task] = None


_runs: dict[str, RunRecord] = {}
_notifier = None
_connection: Optional[ClientInfo] = None
_connection_error: Optional[str] = None

app = FastAPI(title="FieldEcho API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


def _enum_value(value) -> str:
    return value.value if hasattr(value, "value") else str(value)


def _finding_payload(result) -> dict:
    return {
        "field_id": result.field_id,
        "submitted_answer": result.submitted_answer,
        "candidate_answer": result.candidate_answer,
        "extraction_status": _enum_value(result.extraction_status),
        "verification_status": _enum_value(result.verification_status),
        "comparison_status": _enum_value(result.comparison_status),
        "reason": result.reason,
        "evidence_quote": result.evidence_quote,
        "extraction_explanation": result.extraction_explanation,
        "verification_note": result.verification_note,
    }


def _run_payload(run: RunRecord) -> dict:
    counts = {
        "MATCH": 0,
        "POTENTIAL_MISMATCH": 0,
        "NEEDS_REVIEW": 0,
    }
    for finding in run.findings:
        counts[finding["comparison_status"]] += 1

    return {
        "id": run.id,
        "status": run.status,
        "phase": run.phase,
        "demo": run.demo,
        "recording": run.recording,
        "field_count": run.field_count,
        "findings": run.findings,
        "counts": counts,
        "extractor_meta": run.extractor_meta,
        "verifier_meta": run.verifier_meta,
        "error": run.error,
    }


@app.post("/api/dnotifier/connect")
async def connect_dnotifier():
    global _notifier, _connection, _connection_error

    try:
        notifier, info = await get_client()
    except EnvironmentError as exc:
        _notifier = None
        _connection = None
        _connection_error = f"Configuration error: {exc}"
        raise HTTPException(status_code=503, detail=_connection_error)
    except Exception as exc:
        _notifier = None
        _connection = None
        _connection_error = f"Connection failed: {exc}"
        raise HTTPException(status_code=502, detail=_connection_error)

    _notifier = notifier
    _connection = info
    _connection_error = None

    return {
        "connected": True,
        "model": info.current_model,
        "ai_enabled": info.ai_enabled,
        "quota": {
            "max_ai_requests_per_month": info.max_ai_requests_per_month,
            "max_ai_words_per_month": info.max_ai_words_per_month,
        },
        "app_id_masked": (
            "••••"
            if len(info.app_id) <= 6
            else f"{info.app_id[:4]}…{info.app_id[-2:]}"
        ),
        "user_id": info.user_id,
    }


@app.post("/api/audits", status_code=202)
async def create_audit(
    recording: UploadFile = File(...),
    fields: str = Form(...),
):
    global _runs

    if _connection is None or _notifier is None:
        raise HTTPException(
            status_code=409,
            detail="DNotifier is not connected.",
        )
    if not _connection.ai_enabled:
        raise HTTPException(
            status_code=503,
            detail="AI is disabled for this DNotifier project.",
        )

    suffix = Path(recording.filename or "").suffix.lower().lstrip(".")
    if suffix not in AUDIO_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported recording type. Accepted types: {', '.join(sorted(AUDIO_TYPES))}.",
        )

    audio_bytes = await recording.read(MAX_UPLOAD_BYTES + 1)
    if len(audio_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Recording exceeds the 200 MB upload limit.",
        )

    try:
        raw_fields = json.loads(fields)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Fields must be valid JSON: {exc.msg}",
        )
    if not isinstance(raw_fields, list):
        raise HTTPException(
            status_code=422,
            detail="Fields must be a JSON array.",
        )

    validated = validate_fields(raw_fields)
    if validated.errors:
        raise HTTPException(
            status_code=422,
            detail={"message": "Field validation failed.", "errors": validated.errors},
        )

    run_id = str(uuid.uuid4())
    run = RunRecord(
        id=run_id,
        status="pending",
        phase="queued",
        demo=False,
        recording={
            "filename": recording.filename,
            "size_bytes": len(audio_bytes),
            "mime_type": recording.content_type,
        },
        field_count=len(validated.ai_fields),
    )
    _runs[run_id] = run

    async def execute() -> None:
        nonlocal audio_bytes
        run.status = "running"
        run.phase = "echo_extractor"

        async def on_phase(phase: str, update: dict) -> None:
            run.phase = phase
            if phase == "echo_extractor" and update["status"] == "complete":
                run.extractor_meta = update["metadata"]
            if phase == "evidence_verifier" and update["status"] == "complete":
                run.verifier_meta = update["metadata"]

        try:
            result = await execute_audit(
                notifier=_notifier,
                user_id=_connection.user_id,
                audio_bytes=audio_bytes,
                audio_filename=recording.filename or "recording",
                ai_fields=validated.ai_fields,
                submitted_answers=validated.submitted_answers,
                session_id=run_id,
                on_phase=on_phase,
            )
            run.findings = [_finding_payload(item) for item in result.findings]
            run.extractor_meta = result.extractor_meta
            run.verifier_meta = result.verifier_meta
            run.status = "complete"
            run.phase = "complete"
        except Exception as exc:
            stage = getattr(exc, "stage", "comparison")
            run.status = "failed"
            run.phase = stage
            run.error = {
                "code": "AUDIT_STAGE_FAILED",
                "message": str(exc),
                "stage": stage,
                "retryable": True,
            }
        finally:
            audio_bytes = None
            run.recording = None

    run.task = asyncio.create_task(execute())
    return {
        "id": run_id,
        "status": "pending",
    }


@app.get("/api/audits/{run_id}")
async def get_audit(run_id: str):
    run = _runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Audit run not found.")
    return _run_payload(run)


@app.delete("/api/audits/{run_id}")
async def delete_audit(run_id: str):
    run = _runs.pop(run_id, None)
    if run is None:
        raise HTTPException(status_code=404, detail="Audit run not found.")

    if run.task and not run.task.done():
        run.task.cancel()
        try:
            await run.task
        except asyncio.CancelledError:
            pass

    return {"deleted": True, "id": run_id}


@app.get("/api/demo-results")
async def get_demo_results():
    findings = [_finding_payload(item) for item in load_demo_results()]
    counts = {
        "MATCH": 0,
        "POTENTIAL_MISMATCH": 0,
        "NEEDS_REVIEW": 0,
    }
    for finding in findings:
        counts[finding["comparison_status"]] += 1
    return {
        "id": None,
        "status": "complete",
        "phase": "complete",
        "demo": True,
        "recording": None,
        "field_count": len(findings),
        "findings": findings,
        "counts": counts,
        "extractor_meta": {},
        "verifier_meta": {},
        "error": None,
        "decisions_enabled": False,
    }
