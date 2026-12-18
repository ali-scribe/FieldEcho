"""
comparison_engine.py
--------------------
Pure Python comparison engine.

Compares verified extracted answers against submitted survey answers
deterministically. No AI, no fuzzy logic — only conservative normalization.

INTEGRITY RULE: submitted answers only enter the pipeline HERE, never earlier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from echo_extractor import ExtractionStatus
from evidence_verifier import VerificationStatus, VerifiedItem


class ComparisonStatus(str, Enum):
    MATCH = "MATCH"
    POTENTIAL_MISMATCH = "POTENTIAL_MISMATCH"
    NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class ComparisonResult:
    field_id: str
    submitted_answer: str
    candidate_answer: Optional[str]
    extraction_status: ExtractionStatus
    verification_status: VerificationStatus
    comparison_status: ComparisonStatus
    reason: str
    evidence_quote: Optional[str]
    extraction_explanation: str
    verification_note: str
    # Reviewer decision — set by the UI
    reviewer_decision: Optional[str] = None  # "accept" | "reject" | "flag"


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

_NUMBER_WORDS: dict[str, str] = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90", "hundred": "100",
}

# Compound number words like "thirty-five", "twenty one"
_COMPOUND_RE = re.compile(
    r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
    r"[\s\-]"
    r"(one|two|three|four|five|six|seven|eight|nine)\b",
    re.IGNORECASE,
)

_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_ONES = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9,
}


def _replace_compound(m: re.Match) -> str:
    tens = _TENS.get(m.group(1).lower(), 0)
    ones = _ONES.get(m.group(2).lower(), 0)
    return str(tens + ones)


def normalize(value: str) -> str:
    """
    Conservative normalization for comparison:
    - Strip surrounding whitespace.
    - Collapse internal whitespace to a single space.
    - Lowercase.
    - Replace compound number words ("thirty-five" → "35").
    - Replace single number words ("five" → "5").
    - Remove trailing punctuation.
    """
    if not isinstance(value, str):
        value = str(value) if value is not None else ""

    value = value.strip()
    value = re.sub(r"\s+", " ", value)
    value = value.lower()

    # Compound number words first
    value = _COMPOUND_RE.sub(_replace_compound, value)

    # Single number words
    for word, digit in sorted(_NUMBER_WORDS.items(), key=lambda x: -len(x[0])):
        value = re.sub(rf"\b{re.escape(word)}\b", digit, value)

    # Trailing punctuation
    value = value.rstrip(".,!?;:")

    return value.strip()


def _are_equivalent(a: str, b: str) -> bool:
    """
    Exact equality after normalization.
    Does NOT perform fuzzy or semantic matching — that is intentional.
    Uncertain semantic comparisons are routed to NEEDS_REVIEW instead.
    """
    return normalize(a) == normalize(b)


# ---------------------------------------------------------------------------
# Comparison logic
# ---------------------------------------------------------------------------

def compare_one(
    verified: VerifiedItem,
    submitted_answer: str,
) -> ComparisonResult:
    """
    Compare a single verified item against its submitted answer.

    Decision matrix:
    ┌────────────────────────┬──────────────────────────┬────────────────────┐
    │ Extraction status      │ Verification status      │ Comparison status  │
    ├────────────────────────┼──────────────────────────┼────────────────────┤
    │ EXTRACTED              │ SUPPORTED + equivalent   │ MATCH              │
    │ EXTRACTED              │ SUPPORTED + different    │ POTENTIAL_MISMATCH │
    │ EXTRACTED              │ UNSUPPORTED              │ NEEDS_REVIEW       │
    │ EXTRACTED              │ UNCERTAIN                │ NEEDS_REVIEW       │
    │ MISSING / AMBIGUOUS /  │ any                      │ NEEDS_REVIEW       │
    │ UNCERTAIN              │                          │                    │
    └────────────────────────┴──────────────────────────┴────────────────────┘
    """
    ext_status = verified.extraction_status
    ver_status = verified.verification_status
    candidate = verified.candidate_answer

    # Any non-extracted status → cannot make a comparison
    if ext_status != ExtractionStatus.EXTRACTED or candidate is None:
        return ComparisonResult(
            field_id=verified.field_id,
            submitted_answer=submitted_answer,
            candidate_answer=candidate,
            extraction_status=ext_status,
            verification_status=ver_status,
            comparison_status=ComparisonStatus.NEEDS_REVIEW,
            reason=(
                f"Extraction status is {ext_status.value}; "
                "cannot compare without a clear extracted answer."
            ),
            evidence_quote=verified.evidence_quote,
            extraction_explanation=verified.extraction_explanation,
            verification_note=verified.verification_note,
        )

    # Extracted but not verified → cannot trust the candidate
    if ver_status != VerificationStatus.SUPPORTED:
        return ComparisonResult(
            field_id=verified.field_id,
            submitted_answer=submitted_answer,
            candidate_answer=candidate,
            extraction_status=ext_status,
            verification_status=ver_status,
            comparison_status=ComparisonStatus.NEEDS_REVIEW,
            reason=(
                f"Evidence verification returned {ver_status.value}; "
                "the extracted answer requires human review."
            ),
            evidence_quote=verified.evidence_quote,
            extraction_explanation=verified.extraction_explanation,
            verification_note=verified.verification_note,
        )

    # Extracted + SUPPORTED → deterministic comparison
    equivalent = _are_equivalent(candidate, submitted_answer)

    if equivalent:
        return ComparisonResult(
            field_id=verified.field_id,
            submitted_answer=submitted_answer,
            candidate_answer=candidate,
            extraction_status=ext_status,
            verification_status=ver_status,
            comparison_status=ComparisonStatus.MATCH,
            reason="Verified extracted answer matches submitted answer after normalization.",
            evidence_quote=verified.evidence_quote,
            extraction_explanation=verified.extraction_explanation,
            verification_note=verified.verification_note,
        )
    else:
        return ComparisonResult(
            field_id=verified.field_id,
            submitted_answer=submitted_answer,
            candidate_answer=candidate,
            extraction_status=ext_status,
            verification_status=ver_status,
            comparison_status=ComparisonStatus.POTENTIAL_MISMATCH,
            reason=(
                f"Verified extracted answer '{normalize(candidate)}' "
                f"does not match submitted answer '{normalize(submitted_answer)}'."
            ),
            evidence_quote=verified.evidence_quote,
            extraction_explanation=verified.extraction_explanation,
            verification_note=verified.verification_note,
        )


def compare_all(
    verified_items: list[VerifiedItem],
    submitted_answers: dict[str, str],
) -> list[ComparisonResult]:
    """
    Run comparison for every verified item.

    Parameters
    ----------
    verified_items    : output of run_evidence_verifier
    submitted_answers : {field_id: submitted_answer_string}
                        These are provided ONLY here, never earlier in the pipeline.
    """
    results = []
    for item in verified_items:
        submitted = submitted_answers.get(item.field_id, "")
        results.append(compare_one(item, submitted))
    return results


# ---------------------------------------------------------------------------
# CLI smoke test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    from echo_extractor import ExtractionStatus, ExtractedItem
    from evidence_verifier import VerificationStatus, VerifiedItem

    test_cases = [
        # (description, VerifiedItem, submitted_answer)
        (
            "MATCH: household size 6 — respondent says 6",
            VerifiedItem(
                field_id="household_size",
                extraction_status=ExtractionStatus.EXTRACTED,
                candidate_answer="6",
                evidence_quote="There are six of us living here.",
                verification_status=VerificationStatus.SUPPORTED,
                verification_note="Quote confirmed in audio; respondent stated this.",
                extraction_explanation="Explicit count stated.",
            ),
            "6",
        ),
        (
            "POTENTIAL_MISMATCH: submitted age 53, respondent says 35",
            VerifiedItem(
                field_id="age",
                extraction_status=ExtractionStatus.EXTRACTED,
                candidate_answer="35",
                evidence_quote="I am thirty-five years old.",
                verification_status=VerificationStatus.SUPPORTED,
                verification_note="Quote confirmed; respondent is speaker.",
                extraction_explanation="Explicitly stated age.",
            ),
            "53",
        ),
        (
            "NEEDS_REVIEW: district uncertain",
            VerifiedItem(
                field_id="district",
                extraction_status=ExtractionStatus.UNCERTAIN,
                candidate_answer=None,
                evidence_quote=None,
                verification_status=VerificationStatus.UNCERTAIN,
                verification_note="Respondent was vague.",
                extraction_explanation="Respondent did not clearly name their district.",
            ),
            "Sector 4",
        ),
    ]

    print("Comparison engine smoke test\n" + "=" * 40)
    for desc, verified, submitted in test_cases:
        result = compare_one(verified, submitted)
        print(f"\n{desc}")
        print(f"  status   : {result.comparison_status.value}")
        print(f"  reason   : {result.reason}")
