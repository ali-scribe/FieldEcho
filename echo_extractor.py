"""
echo_extractor.py
-----------------
EchoExtractor: first AI stage.

Sends audio + survey questions to DNotifier and extracts candidate answers
with supporting evidence quotes.

INTEGRITY RULE: submitted survey answers are NEVER passed to this module.
The only survey data accepted here are field IDs, questions, and answer types.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from dnotifier import DNotifier

from dnotifier_client import ai_options, build_ai_input, raise_if_ai_error


class ExtractionStatus(str, Enum):
    EXTRACTED = "EXTRACTED"       # clear answer found
    MISSING = "MISSING"           # topic not mentioned
    AMBIGUOUS = "AMBIGUOUS"       # conflicting signals in audio
    UNCERTAIN = "UNCERTAIN"       # mentioned but answer unclear


@dataclass
class SurveyField:
    """One survey field sent to EchoExtractor. No submitted answers here."""
    field_id: str
    question: str
    answer_type: str  # e.g. "integer", "text", "yes_no", "coded: 1-5"


@dataclass
class ExtractedItem:
    field_id: str
    status: ExtractionStatus
    candidate_answer: Optional[str]
    evidence_quote: Optional[str]
    explanation: str
    # Raw JSON from the LLM, kept for debugging
    raw: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are an independent survey auditor. You receive a recording
of an interview and a list of survey fields. Your sole task is to extract what
the RESPONDENT actually said for each field — based only on the audio transcript.

RULES:
- Do NOT guess or infer beyond what is explicitly stated in the audio.
- Do NOT include the interviewer's words as the respondent's answer unless
  the respondent confirmed them.
- Do NOT receive or use any pre-existing survey answers; they are intentionally
  withheld from you.
- For each field return one JSON object. Return ALL fields as a JSON array.

Each object must have exactly these keys:
  "field_id"         — the field identifier provided
  "status"           — one of: EXTRACTED, MISSING, AMBIGUOUS, UNCERTAIN
  "candidate_answer" — the extracted answer string, or null
  "evidence_quote"   — a short verbatim or near-verbatim quote from the audio,
                       or null if status is MISSING
  "explanation"      — one sentence explaining your decision

Return ONLY valid JSON — no markdown, no code fences, no commentary.
"""


def _build_extraction_prompt(fields: list[SurveyField]) -> str:
    lines = ["Extract respondent answers for the following survey fields:\n"]
    for f in fields:
        lines.append(
            f'  field_id="{f.field_id}"  '
            f'question="{f.question}"  '
            f'answer_type="{f.answer_type}"'
        )
    lines.append(
        "\nReturn a JSON array with one object per field, using the schema above."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Audio encoding
# ---------------------------------------------------------------------------

# MIME types by file extension. Add more if needed.
_MIME_BY_EXT: dict[str, str] = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
    ".mp4": "audio/mp4",
}


def _encode_audio(audio_bytes: bytes, filename: str) -> dict:
    """
    Build a FileContentPart dict as defined in dnotifier.types.FileContentPart.
    Uses base64 encoding — works with HTTP transport and avoids WebSocket
    chunking issues for large files.
    """
    ext = Path(filename).suffix.lower()
    mime = _MIME_BY_EXT.get(ext, "audio/mpeg")
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    return {
        "type": "file",
        "mimeType": mime,
        "filename": filename,
        "base64": b64,
    }


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _parse_llm_response(response: dict) -> list[dict]:
    """
    Extract the JSON array from whatever structure DNotifier returns.
    Tries multiple known response shapes gracefully.
    """
    # Shape 1: {"metadata": {...}, "data": {"output": "..."}}
    # Shape 2: {"data": {"text": "..."}}
    # Shape 3: {"output": "..."}
    # Shape 4: raw string in "data"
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

    # Strip markdown code fences if the model wrapped the JSON
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text.strip())

    parsed = json.loads(text)
    if isinstance(parsed, dict):
        # Model returned a single object instead of an array
        parsed = [parsed]
    if not isinstance(parsed, list) or not all(isinstance(x, dict) for x in parsed):
        raise ValueError("model did not return a JSON array of objects")
    return parsed


def _item_from_dict(raw: dict) -> ExtractedItem:
    status_str = str(raw.get("status", "UNCERTAIN")).upper()
    try:
        status = ExtractionStatus(status_str)
    except ValueError:
        status = ExtractionStatus.UNCERTAIN

    candidate = raw.get("candidate_answer")
    quote = raw.get("evidence_quote")
    return ExtractedItem(
        field_id=str(raw.get("field_id", "")),
        status=status,
        # Models may return numbers (for example 0); keep them as text so they display and compare.
        candidate_answer=None if candidate is None else str(candidate),
        evidence_quote=None if quote is None else str(quote),
        explanation=str(raw.get("explanation", "")),
        raw=raw,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def run_echo_extractor(
    notifier: DNotifier,
    user_id: str,
    audio_bytes: bytes,
    audio_filename: str,
    fields: list[SurveyField],
    session_id: str | None = None,
) -> tuple[list[ExtractedItem], dict]:
    """
    Extract candidate answers from audio for the given survey fields.

    Returns
    -------
    items      : list of ExtractedItem, one per field
    meta       : execution metadata dict for observability display
    """
    if not fields:
        return [], {}

    audio_part = _encode_audio(audio_bytes, audio_filename)
    text_part = {
        "type": "text",
        "text": _SYSTEM_PROMPT + "\n\n" + _build_extraction_prompt(fields),
    }

    # Multipart input: audio file + text prompt, in DNotifier's documented messages shape
    response = await notifier.send_ai(
        sender_id=user_id,
        input=build_ai_input([audio_part, text_part]),
        save_history=False,
        session_id=session_id,
        **ai_options(),
    )
    raise_if_ai_error(response, "EchoExtractor")

    meta = {
        "stage": "EchoExtractor",
        "session_id": session_id,
        "model": getattr(notifier, "current_model", None),
        "field_count": len(fields),
        "response_keys": list(response.keys()) if isinstance(response, dict) else [],
    }

    try:
        raw_items = _parse_llm_response(response)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        # Return UNCERTAIN items so the pipeline can continue
        meta["parse_error"] = str(exc)
        meta["raw_response"] = str(response)[:500]
        items = [
            ExtractedItem(
                field_id=f.field_id,
                status=ExtractionStatus.UNCERTAIN,
                candidate_answer=None,
                evidence_quote=None,
                explanation=f"EchoExtractor failed to parse LLM response: {exc}",
                raw={},
            )
            for f in fields
        ]
        return items, meta

    # Build a lookup by field_id so we can fill in fields the model skipped
    by_id = {str(r.get("field_id", "")): r for r in raw_items}
    items = []
    for f in fields:
        raw = by_id.get(f.field_id)
        if raw:
            items.append(_item_from_dict(raw))
        else:
            items.append(
                ExtractedItem(
                    field_id=f.field_id,
                    status=ExtractionStatus.MISSING,
                    candidate_answer=None,
                    evidence_quote=None,
                    explanation="Model did not return a result for this field.",
                    raw={},
                )
            )

    return items, meta


# ---------------------------------------------------------------------------
# CLI smoke test: python echo_extractor.py <audio_file>
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from dnotifier_client import get_client

    async def _main() -> None:
        if len(sys.argv) < 2:
            print("Usage: python echo_extractor.py <audio_file>")
            return

        audio_path = Path(sys.argv[1])
        if not audio_path.exists():
            print(f"File not found: {audio_path}")
            return

        audio_bytes = audio_path.read_bytes()
        demo_fields = [
            SurveyField("age", "How old are you?", "integer"),
            SurveyField("household_size", "How many people live in your household?", "integer"),
            SurveyField("district", "Which district do you live in?", "text"),
        ]

        print("Connecting...")
        client, info = await get_client()
        print(info)

        if not info.ai_enabled:
            print("AI is not enabled — cannot run extraction.")
            return

        print(f"\nRunning EchoExtractor on {audio_path.name}...")
        items, meta = await run_echo_extractor(
            notifier=client,
            user_id=info.user_id,
            audio_bytes=audio_bytes,
            audio_filename=audio_path.name,
            fields=demo_fields,
        )

        print("\nMeta:", meta)
        print("\nExtracted items:")
        for item in items:
            print(f"  [{item.status.value}] {item.field_id}: {item.candidate_answer!r}")
            print(f"    quote      : {item.evidence_quote!r}")
            print(f"    explanation: {item.explanation}")

    asyncio.run(_main())
