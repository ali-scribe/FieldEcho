from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

from comparison_engine import ComparisonResult, compare_all
from echo_extractor import (
    ExtractionStatus,
    ExtractedItem,
    SurveyField,
    run_echo_extractor,
)
from evidence_verifier import (
    VerificationStatus,
    VerifiedItem,
    run_evidence_verifier,
)


DEMO_FIELDS = [
    {
        "field_id": "age",
        "question": "How old are you?",
        "answer_type": "integer",
        "submitted": "53",
    },
    {
        "field_id": "household_size",
        "question": "How many people live in your household?",
        "answer_type": "integer",
        "submitted": "6",
    },
    {
        "field_id": "district",
        "question": "Which district do you live in?",
        "answer_type": "text",
        "submitted": "Sector 4",
    },
]


@dataclass
class ValidatedFields:
    ai_fields: list[SurveyField]
    submitted_answers: dict[str, str]
    questions: dict[str, str]
    errors: list[str]


@dataclass
class AuditResult:
    findings: list[ComparisonResult]
    extractor_meta: dict
    verifier_meta: dict


class AuditStageError(RuntimeError):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage
        self.message = message


def validate_fields(raw_fields: list[dict]) -> ValidatedFields:
    ai_fields: list[SurveyField] = []
    submitted_answers: dict[str, str] = {}
    questions: dict[str, str] = {}
    errors: list[str] = []
    seen_ids: set[str] = set()

    for index, raw in enumerate(raw_fields, start=1):
        field_id = str(raw.get("field_id") or "").strip()
        question = str(raw.get("question") or "").strip()
        answer_type = str(raw.get("answer_type") or "").strip()
        submitted = str(raw.get("submitted") or "").strip()

        if not field_id:
            errors.append(f"Row {index}: Field ID is required.")
            continue
        if field_id in seen_ids:
            errors.append(f"Row {index}: Field ID '{field_id}' is duplicated.")
            continue
        if not question:
            errors.append(f"Row {index}: Question is required.")
            continue
        if not answer_type:
            errors.append(f"Row {index}: Answer type is required.")
            continue

        seen_ids.add(field_id)
        ai_fields.append(
            SurveyField(
                field_id=field_id,
                question=question,
                answer_type=answer_type,
            )
        )
        submitted_answers[field_id] = submitted
        questions[field_id] = question

    return ValidatedFields(
        ai_fields=ai_fields,
        submitted_answers=submitted_answers,
        questions=questions,
        errors=errors,
    )


def load_demo_results() -> list[ComparisonResult]:
    verified = [
        VerifiedItem(
            field_id="age",
            extraction_status=ExtractionStatus.EXTRACTED,
            candidate_answer="35",
            evidence_quote="I am thirty-five years old.",
            verification_status=VerificationStatus.SUPPORTED,
            verification_note="Quote confirmed in audio; respondent is the speaker.",
            extraction_explanation="Respondent explicitly stated their age.",
        ),
        VerifiedItem(
            field_id="household_size",
            extraction_status=ExtractionStatus.EXTRACTED,
            candidate_answer="6",
            evidence_quote="There are six of us living here.",
            verification_status=VerificationStatus.SUPPORTED,
            verification_note="Quote confirmed; count matches candidate answer.",
            extraction_explanation="Respondent gave an explicit household count.",
        ),
        VerifiedItem(
            field_id="district",
            extraction_status=ExtractionStatus.UNCERTAIN,
            candidate_answer=None,
            evidence_quote=None,
            verification_status=VerificationStatus.UNCERTAIN,
            verification_note="Respondent was vague and did not name a district.",
            extraction_explanation="No clear district mentioned.",
        ),
    ]
    submitted = {field["field_id"]: field["submitted"] for field in DEMO_FIELDS}
    return compare_all(verified, submitted)


async def execute_audit(
    notifier,
    user_id: str,
    audio_bytes: bytes,
    audio_filename: str,
    ai_fields: list[SurveyField],
    submitted_answers: dict[str, str],
    session_id: Optional[str] = None,
    on_phase: Optional[Callable[[str, dict], Awaitable[None]]] = None,
) -> AuditResult:
    if on_phase:
        await on_phase("echo_extractor", {"status": "running"})

    try:
        extracted_items, extractor_meta = await run_echo_extractor(
            notifier=notifier,
            user_id=user_id,
            audio_bytes=audio_bytes,
            audio_filename=audio_filename,
            fields=ai_fields,
            session_id=None if session_id is None else session_id + "-extract",
        )
    except Exception as exc:
        raise AuditStageError("echo_extractor", str(exc)) from exc

    if on_phase:
        await on_phase("echo_extractor", {"status": "complete", "metadata": extractor_meta})

    if on_phase:
        await on_phase("evidence_verifier", {"status": "running"})

    try:
        verified_items, verifier_meta = await run_evidence_verifier(
            notifier=notifier,
            user_id=user_id,
            audio_bytes=audio_bytes,
            audio_filename=audio_filename,
            extracted_items=extracted_items,
            session_id=None if session_id is None else session_id + "-verify",
        )
    except Exception as exc:
        raise AuditStageError("evidence_verifier", str(exc)) from exc

    if on_phase:
        await on_phase(
            "evidence_verifier",
            {"status": "complete", "metadata": verifier_meta},
        )

    if on_phase:
        await on_phase("comparison", {"status": "running"})

    findings = compare_all(verified_items, submitted_answers)

    if on_phase:
        await on_phase(
            "comparison",
            {"status": "complete", "field_count": len(findings)},
        )

    return AuditResult(
        findings=findings,
        extractor_meta=extractor_meta,
        verifier_meta=verifier_meta,
    )
