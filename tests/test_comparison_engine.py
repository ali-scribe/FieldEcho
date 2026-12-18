"""
tests/test_comparison_engine.py
--------------------------------
Unit tests for the pure-Python comparison engine.

Run with:
    cd FieldEcho
    python -m pytest tests/ -v
"""

import sys
from pathlib import Path

# Allow imports from the project root without installing the package
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from comparison_engine import (
    ComparisonStatus,
    compare_all,
    compare_one,
    normalize,
)
from echo_extractor import ExtractionStatus, ExtractedItem
from evidence_verifier import VerificationStatus, VerifiedItem


# ---------------------------------------------------------------------------
# normalize() tests
# ---------------------------------------------------------------------------

class TestNormalize:
    def test_strips_whitespace(self):
        assert normalize("  hello  ") == "hello"

    def test_lowercases(self):
        assert normalize("YES") == "yes"

    def test_collapses_internal_spaces(self):
        assert normalize("hello   world") == "hello world"

    def test_strips_trailing_punctuation(self):
        assert normalize("yes.") == "yes"
        assert normalize("no!") == "no"
        assert normalize("okay,") == "okay"

    def test_single_number_word(self):
        assert normalize("six") == "6"
        assert normalize("ten") == "10"

    def test_compound_number_word_hyphen(self):
        assert normalize("thirty-five") == "35"
        assert normalize("twenty-one") == "21"

    def test_compound_number_word_space(self):
        assert normalize("forty two") == "42"

    def test_digit_unchanged(self):
        assert normalize("35") == "35"

    def test_mixed_phrase(self):
        assert normalize("I am thirty-five years old.") == "i am 35 years old"

    def test_none_coerced(self):
        assert normalize(None) == ""

    def test_integer_coerced(self):
        assert normalize(6) == "6"


# ---------------------------------------------------------------------------
# Helpers to build test fixtures
# ---------------------------------------------------------------------------

def _verified(
    field_id: str,
    candidate: str | None,
    ext: ExtractionStatus,
    ver: VerificationStatus,
    quote: str = "test quote",
) -> VerifiedItem:
    return VerifiedItem(
        field_id=field_id,
        extraction_status=ext,
        candidate_answer=candidate,
        evidence_quote=quote if candidate else None,
        verification_status=ver,
        verification_note="test note",
        extraction_explanation="test explanation",
    )


# ---------------------------------------------------------------------------
# compare_one() tests — demo scenarios
# ---------------------------------------------------------------------------

class TestCompareOne:

    # --- Demo scenario 1: POTENTIAL_MISMATCH ---
    def test_mismatch_age_53_vs_35(self):
        item = _verified(
            "age", "35",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "53")
        assert result.comparison_status == ComparisonStatus.POTENTIAL_MISMATCH
        assert result.candidate_answer == "35"
        assert result.submitted_answer == "53"

    # --- Demo scenario 2: MATCH ---
    def test_match_household_size_6(self):
        item = _verified(
            "household_size", "6",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "6")
        assert result.comparison_status == ComparisonStatus.MATCH

    def test_match_number_word_vs_digit(self):
        """'six' submitted, '6' extracted → MATCH after normalization."""
        item = _verified(
            "household_size", "6",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "six")
        assert result.comparison_status == ComparisonStatus.MATCH

    def test_match_thirty_five_vs_35(self):
        item = _verified(
            "age", "35",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "thirty-five")
        assert result.comparison_status == ComparisonStatus.MATCH

    # --- Demo scenario 3: NEEDS_REVIEW ---
    def test_needs_review_uncertain_extraction(self):
        item = _verified(
            "district", None,
            ExtractionStatus.UNCERTAIN,
            VerificationStatus.UNCERTAIN,
            quote=None,
        )
        result = compare_one(item, "Sector 4")
        assert result.comparison_status == ComparisonStatus.NEEDS_REVIEW

    def test_needs_review_missing(self):
        item = _verified(
            "income", None,
            ExtractionStatus.MISSING,
            VerificationStatus.UNSUPPORTED,
            quote=None,
        )
        result = compare_one(item, "1500")
        assert result.comparison_status == ComparisonStatus.NEEDS_REVIEW

    def test_needs_review_unsupported_evidence(self):
        """Extracted answer exists but evidence not verified → NEEDS_REVIEW."""
        item = _verified(
            "age", "30",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.UNSUPPORTED,
        )
        result = compare_one(item, "30")
        assert result.comparison_status == ComparisonStatus.NEEDS_REVIEW

    def test_needs_review_uncertain_evidence(self):
        item = _verified(
            "age", "30",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.UNCERTAIN,
        )
        result = compare_one(item, "30")
        assert result.comparison_status == ComparisonStatus.NEEDS_REVIEW

    def test_needs_review_ambiguous_extraction(self):
        item = _verified(
            "age", "30",
            ExtractionStatus.AMBIGUOUS,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "30")
        assert result.comparison_status == ComparisonStatus.NEEDS_REVIEW

    # --- Case-insensitive match ---
    def test_match_case_insensitive(self):
        item = _verified(
            "region", "North",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "NORTH")
        assert result.comparison_status == ComparisonStatus.MATCH

    # --- Yes/no ---
    def test_match_yes(self):
        item = _verified(
            "owns_land", "yes",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "Yes")
        assert result.comparison_status == ComparisonStatus.MATCH

    def test_mismatch_yes_no(self):
        item = _verified(
            "owns_land", "no",
            ExtractionStatus.EXTRACTED,
            VerificationStatus.SUPPORTED,
        )
        result = compare_one(item, "Yes")
        assert result.comparison_status == ComparisonStatus.POTENTIAL_MISMATCH


# ---------------------------------------------------------------------------
# compare_all() tests
# ---------------------------------------------------------------------------

class TestCompareAll:

    def test_returns_one_result_per_item(self):
        items = [
            _verified("age", "35", ExtractionStatus.EXTRACTED, VerificationStatus.SUPPORTED),
            _verified("size", "6", ExtractionStatus.EXTRACTED, VerificationStatus.SUPPORTED),
            _verified("dist", None, ExtractionStatus.MISSING, VerificationStatus.UNSUPPORTED, quote=None),
        ]
        submitted = {"age": "53", "size": "6", "dist": "Zone A"}
        results = compare_all(items, submitted)
        assert len(results) == 3

    def test_full_demo_scenario(self):
        """The three demo scenarios together."""
        items = [
            _verified("age", "35", ExtractionStatus.EXTRACTED, VerificationStatus.SUPPORTED),
            _verified("household_size", "6", ExtractionStatus.EXTRACTED, VerificationStatus.SUPPORTED),
            _verified("district", None, ExtractionStatus.UNCERTAIN, VerificationStatus.UNCERTAIN, quote=None),
        ]
        submitted = {"age": "53", "household_size": "6", "district": "Sector 4"}
        results = compare_all(items, submitted)

        by_id = {r.field_id: r for r in results}
        assert by_id["age"].comparison_status == ComparisonStatus.POTENTIAL_MISMATCH
        assert by_id["household_size"].comparison_status == ComparisonStatus.MATCH
        assert by_id["district"].comparison_status == ComparisonStatus.NEEDS_REVIEW

    def test_missing_submitted_answer_treated_as_empty(self):
        """Field with no submitted answer entry should not raise."""
        items = [
            _verified("age", "35", ExtractionStatus.EXTRACTED, VerificationStatus.SUPPORTED),
        ]
        results = compare_all(items, {})  # no submitted answers dict
        assert results[0].comparison_status == ComparisonStatus.POTENTIAL_MISMATCH
        assert results[0].submitted_answer == ""
