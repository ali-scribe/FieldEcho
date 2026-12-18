"""
evidence_verifier.py
--------------------
EvidenceVerifier: second AI stage.

Takes the extracted items from EchoExtractor and independently verifies
whether each supporting quote is genuinely present in the audio and
actually supports the candidate answer.

INTEGRITY RULE: submitted survey answers are NEVER passed to this module.
Input is exclusively: audio bytes + extracted candidate answers + quotes.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from dnotifier import DNotifier

from dnotifier_client import ai_options, build_ai_input, raise_if_ai_error
from echo_extractor import ExtractionStatus, ExtractedItem, SurveyField, _encode_audio


class VerificationStatus(str, Enum):
    SUPPORTED = "SUPPORTED"       # quote is in audio and supports the answer
    UNSUPPORTED = "UNSUPPORTED"   # quote not found or contradicts the answer
    UNCERTAIN = "UNCERTAIN"       # cannot determine from audio alone


@dataclass
class VerifiedItem:
    field_id: str
    extraction_status: ExtractionStatus
    candidate_answer: Optional[str]
    evidence_quote: Optional[str]
    verification_status: VerificationStatus
    verification_note: str
    # Carry through explanation from extraction stage
    extraction_explanation: str = ""
    raw: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

_VERIFY_SYSTEM = """You are an independent evidence auditor for a survey quality check.

You receive a recording of an interview and a list of previously extracted
candidate answers with supporting quotes. Your task is to verify each one.

For each item, check:
1. Whether the stated quote (or its equivalent) actually appears in the audio.
2. Whether the RESPONDENT (not the interviewer) said it.
3. Whether the quote genuinely supports the candidate answer.

RULES:
- You have NOT been told the submitted survey answers. Do NOT guess or use them.
- Be conservative: mark UNCERTAIN if the audio is unclear.
- Do NOT fabricate quotes or answers.

Return a JSON array — one object per item — with exactly these keys:
  "field_id"            — the field identifier
  "verification_status" — one of: SUPPORTED, UNSUPPORTED, UNCERTAIN
  "verification_note"   — one sentence explaining the decision

Return ONLY valid JSON. No markdown, no code fences, no commentary.
"""


def _build_verify_prompt(items: list[ExtractedItem]) -> str:
    lines = ["Verify the following extracted items:\n"]
    for item in items:
        if item.status in (ExtractionStatus.MISSING,):
            # Nothing to verify — skip to keep prompt tight
            continue
        lines.append(
            f'  field_id="{item.field_id}"  '
            f'candidate_answer={json.dumps(item.candidate_answer)}  '
            f'evidence_quote={json.dumps(item.evidence_quote)}'
        )
    lines.append(
        "\nReturn a JSON array covering all field_ids in the input list above, "
        "including MISSING ones (mark them UNSUPPORTED)."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _parse_verify_response(response: dict) -> list[dict]:
    text = None
    if isinstance(response, dict):
        data = response.get("data") or {}
        if isinstance(data, dict):
            text = data.get("output") or data.get("text") or data.get("content")
        if text is None:
            text = response.get("output") or response.get("text") or response.get("content")
        if text is None and isinstance(data, str):
            text = data
    if text is None:
        text = str(response)

    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text.strip())

    parsed = json.loads(text)
    if isinstance(parsed, dict):
        parsed = [parsed]
    if not isinstance(parsed, list) or not all(isinstance(x, dict) for x in parsed):
        raise ValueError("model did not return a JSON array of objects")
    return parsed


def _merge(extracted: list[ExtractedItem], verify_rows: list[dict]) -> list[VerifiedItem]:
    by_id = {str(r.get("field_id", "")): r for r in verify_rows}
    result = []
    for item in extracted:
        vraw = by_id.get(item.field_id, {})
        status_str = str(vraw.get("verification_status", "UNCERTAIN")).upper()
        try:
            vstatus = VerificationStatus(status_str)
        except ValueError:
            vstatus = VerificationStatus.UNCERTAIN

        # Items that were never extracted cannot be SUPPORTED
        if item.status == ExtractionStatus.MISSING:
            vstatus = VerificationStatus.UNSUPPORTED

        result.append(
            VerifiedItem(
                field_id=item.field_id,
                extraction_status=item.status,
                candidate_answer=item.candidate_answer,
                evidence_quote=item.evidence_quote,
                verification_status=vstatus,
                verification_note=str(
                    vraw.get("verification_note", "No verification note returned.")
                ),
                extraction_explanation=item.explanation,
                raw=vraw,
            )
        )
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def run_evidence_verifier(
    notifier: DNotifier,
    user_id: str,
    audio_bytes: bytes,
    audio_filename: str,
    extracted_items: list[ExtractedItem],
    session_id: str | None = None,
) -> tuple[list[VerifiedItem], dict]:
    """
    Verify extracted items against the original audio.

    Returns
    -------
    items      : list of VerifiedItem, one per extracted item
    meta       : execution metadata dict for observability display
    """
    if not extracted_items:
        return [], {}

    audio_part = _encode_audio(audio_bytes, audio_filename)
    text_part = {
        "type": "text",
        "text": _VERIFY_SYSTEM + "\n\n" + _build_verify_prompt(extracted_items),
    }

    response = await notifier.send_ai(
        sender_id=user_id,
        input=build_ai_input([audio_part, text_part]),
        save_history=False,
        session_id=session_id,
        **ai_options(),
    )
    raise_if_ai_error(response, "EvidenceVerifier")

    meta = {
        "stage": "EvidenceVerifier",
        "session_id": session_id,
        "model": getattr(notifier, "current_model", None),
        "item_count": len(extracted_items),
        "response_keys": list(response.keys()) if isinstance(response, dict) else [],
    }

    try:
        verify_rows = _parse_verify_response(response)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        meta["parse_error"] = str(exc)
        meta["raw_response"] = str(response)[:500]
        # Degrade gracefully: mark everything UNCERTAIN
        items = [
            VerifiedItem(
                field_id=item.field_id,
                extraction_status=item.status,
                candidate_answer=item.candidate_answer,
                evidence_quote=item.evidence_quote,
                verification_status=VerificationStatus.UNCERTAIN,
                verification_note=f"Verifier failed to parse LLM response: {exc}",
                extraction_explanation=item.explanation,
            )
            for item in extracted_items
        ]
        return items, meta

    items = _merge(extracted_items, verify_rows)
    return items, meta


# ---------------------------------------------------------------------------
# CLI smoke test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from dnotifier_client import get_client

    async def _main() -> None:
        if len(sys.argv) < 2:
            print("Usage: python evidence_verifier.py <audio_file>")
            return

        audio_path = Path(sys.argv[1])
        if not audio_path.exists():
            print(f"File not found: {audio_path}")
            return

        audio_bytes = audio_path.read_bytes()
        # Minimal synthetic extracted items for smoke test
        from echo_extractor import ExtractionStatus, ExtractedItem
        fake_items = [
            ExtractedItem(
                field_id="age",
                status=ExtractionStatus.EXTRACTED,
                candidate_answer="35",
                evidence_quote="I am thirty-five years old.",
                explanation="Explicitly stated.",
            ),
        ]

        print("Connecting...")
        client, info = await get_client()
        print(info)

        if not info.ai_enabled:
            print("AI is not enabled.")
            return

        print("\nRunning EvidenceVerifier...")
        verified, meta = await run_evidence_verifier(
            notifier=client,
            user_id=info.user_id,
            audio_bytes=audio_bytes,
            audio_filename=audio_path.name,
            extracted_items=fake_items,
        )

        print("Meta:", meta)
        for v in verified:
            print(f"  [{v.verification_status.value}] {v.field_id}: {v.candidate_answer!r}")
            print(f"    note: {v.verification_note}")

    asyncio.run(_main())
