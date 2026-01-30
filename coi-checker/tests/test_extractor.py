"""
Unit tests for COI Extractor module.

Tests text parsing and data extraction logic.
"""

import pytest
from datetime import date
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.extractor import COIExtractor
from app.models import CoverageType, EndorsementType


class TestLimitParsing:
    """Test limit value parsing."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_parse_simple_limit(self):
        """Parse simple numeric limit."""
        assert self.extractor._parse_limit("1000000") == 1000000

    def test_parse_limit_with_commas(self):
        """Parse limit with thousand separators."""
        assert self.extractor._parse_limit("1,000,000") == 1000000

    def test_parse_limit_with_dollar_sign(self):
        """Parse limit with $ prefix."""
        assert self.extractor._parse_limit("$1,000,000") == 1000000

    def test_parse_limit_with_spaces(self):
        """Parse limit with spaces."""
        assert self.extractor._parse_limit("1 000 000") == 1000000

    def test_parse_none_returns_none(self):
        """Parse None input returns None."""
        assert self.extractor._parse_limit(None) is None

    def test_parse_empty_returns_none(self):
        """Parse empty string returns None."""
        assert self.extractor._parse_limit("") is None


class TestDateParsing:
    """Test date parsing functionality."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_parse_mm_dd_yyyy(self):
        """Parse MM/DD/YYYY format."""
        result = self.extractor._parse_date("01/15/2025")
        assert result == date(2025, 1, 15)

    def test_parse_mm_dd_yy(self):
        """Parse MM/DD/YY format."""
        result = self.extractor._parse_date("01/15/25")
        assert result is not None
        assert result.month == 1
        assert result.day == 15

    def test_parse_with_dashes(self):
        """Parse date with dashes."""
        result = self.extractor._parse_date("01-15-2025")
        assert result == date(2025, 1, 15)

    def test_parse_invalid_returns_none(self):
        """Invalid date returns None."""
        result = self.extractor._parse_date("not a date")
        assert result is None


class TestTextNormalization:
    """Test text normalization."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_normalize_multiple_spaces(self):
        """Multiple spaces normalized to single space."""
        result = self.extractor._normalize_text("hello    world")
        assert result == "hello world"

    def test_normalize_tabs(self):
        """Tabs normalized to spaces."""
        result = self.extractor._normalize_text("hello\t\tworld")
        assert result == "hello world"

    def test_normalize_excessive_newlines(self):
        """Excessive newlines reduced."""
        result = self.extractor._normalize_text("hello\n\n\n\n\nworld")
        assert result == "hello\n\nworld"


class TestEndorsementDetection:
    """Test endorsement indicator detection."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_detect_additional_insured(self):
        """Detect Additional Insured phrase."""
        text = "The named insured is additional insured on this policy"
        endorsements = self.extractor._extract_endorsements(text, text)

        ai_endo = next(e for e in endorsements if e.endorsement_type == EndorsementType.ADDITIONAL_INSURED)
        assert ai_endo.found is True

    def test_detect_cg_form_numbers(self):
        """Detect CG form numbers."""
        text = "Endorsements include CG 20 10 and CG 20 37"
        endorsements = self.extractor._extract_endorsements(text, text)

        ai_endo = next(e for e in endorsements if e.endorsement_type == EndorsementType.ADDITIONAL_INSURED)
        assert ai_endo.found is True

    def test_detect_primary_noncontributory(self):
        """Detect Primary & Noncontributory phrase."""
        text = "Coverage is primary and noncontributory"
        endorsements = self.extractor._extract_endorsements(text, text)

        pnc_endo = next(e for e in endorsements if e.endorsement_type == EndorsementType.PRIMARY_NONCONTRIBUTORY)
        assert pnc_endo.found is True

    def test_detect_waiver_subrogation(self):
        """Detect Waiver of Subrogation phrase."""
        text = "Waiver of subrogation applies"
        endorsements = self.extractor._extract_endorsements(text, text)

        wos_endo = next(e for e in endorsements if e.endorsement_type == EndorsementType.WAIVER_SUBROGATION)
        assert wos_endo.found is True

    def test_no_false_positive(self):
        """No endorsements found in unrelated text."""
        text = "This is just a regular certificate with no special terms"
        endorsements = self.extractor._extract_endorsements(text, text)

        assert not any(e.found for e in endorsements)


class TestNamedInsuredExtraction:
    """Test named insured extraction."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_extract_named_insured_basic(self):
        """Extract named insured from basic format."""
        text = "INSURED: ABC Company LLC\nSome other text"
        result = self.extractor._extract_named_insured(text)
        assert result is not None
        assert "ABC Company" in result

    def test_extract_named_insured_multiline(self):
        """Extract named insured with newline."""
        text = "NAMED INSURED:\nXYZ Services Inc\n123 Main St"
        result = self.extractor._extract_named_insured(text)
        assert result is not None
        assert "XYZ" in result


class TestCoverageExtraction:
    """Test coverage section extraction."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_extract_gl_limits(self):
        """Extract GL coverage limits."""
        text = """
        COMMERCIAL GENERAL LIABILITY
        EACH OCCURRENCE $1,000,000
        GENERAL AGGREGATE $2,000,000
        01/01/2025 TO 01/01/2026
        AUTOMOBILE LIABILITY
        """
        coverage = self.extractor._extract_gl_coverage(text)

        assert coverage is not None
        assert coverage.coverage_type == CoverageType.GL
        assert coverage.per_occurrence_limit == 1000000
        assert coverage.aggregate_limit == 2000000

    def test_extract_auto_csl(self):
        """Extract Auto liability CSL."""
        text = """
        AUTOMOBILE LIABILITY
        COMBINED SINGLE LIMIT $1,000,000
        01/01/2025 TO 01/01/2026
        WORKERS COMPENSATION
        """
        coverage = self.extractor._extract_auto_coverage(text)

        assert coverage is not None
        assert coverage.coverage_type == CoverageType.AUTO
        assert coverage.combined_single_limit == 1000000


class TestPolicyDateExtraction:
    """Test policy date extraction."""

    def setup_method(self):
        self.extractor = COIExtractor()

    def test_extract_date_pair(self):
        """Extract effective and expiration dates."""
        text = "Policy Period: 01/01/2025 TO 01/01/2026"
        eff, exp = self.extractor._extract_policy_dates(text)

        assert eff == date(2025, 1, 1)
        assert exp == date(2026, 1, 1)

    def test_extract_date_pair_with_dash(self):
        """Extract dates separated by dash."""
        text = "Coverage: 01/01/2025 - 01/01/2026"
        eff, exp = self.extractor._extract_policy_dates(text)

        assert eff == date(2025, 1, 1)
        assert exp == date(2026, 1, 1)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
