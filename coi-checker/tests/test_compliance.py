"""
Unit tests for COI Compliance Engine.

Tests compliance rules with 5+ synthetic extracted data fixtures.
"""

import json
import pytest
from datetime import date
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import (
    ExtractedData, ExtractedCoverage, ExtractedEndorsement,
    RequirementsProfile, CoverageRequirement,
    CoverageType, EndorsementType, Confidence, Verdict
)
from app.compliance import check_compliance, ComplianceEngine


# Load test fixtures
FIXTURES_PATH = Path(__file__).parent / "fixtures" / "sample_extracted.json"


def load_fixtures():
    """Load test fixtures from JSON file."""
    with open(FIXTURES_PATH) as f:
        return json.load(f)


def create_extracted_data(fixture_data: dict) -> ExtractedData:
    """Convert fixture dict to ExtractedData object."""
    coverages = []
    for cov_data in fixture_data.get("coverages", []):
        cov = ExtractedCoverage(
            coverage_type=CoverageType(cov_data["coverage_type"]),
            policy_number=cov_data.get("policy_number"),
            carrier=cov_data.get("carrier"),
            effective_date=date.fromisoformat(cov_data["effective_date"]) if cov_data.get("effective_date") else None,
            expiration_date=date.fromisoformat(cov_data["expiration_date"]) if cov_data.get("expiration_date") else None,
            per_occurrence_limit=cov_data.get("per_occurrence_limit"),
            aggregate_limit=cov_data.get("aggregate_limit"),
            combined_single_limit=cov_data.get("combined_single_limit"),
            each_accident_limit=cov_data.get("each_accident_limit"),
            disease_policy_limit=cov_data.get("disease_policy_limit"),
            disease_each_employee=cov_data.get("disease_each_employee"),
            confidence=Confidence(cov_data.get("confidence", "medium")),
        )
        coverages.append(cov)

    endorsements = []
    for endo_data in fixture_data.get("endorsements", []):
        endo = ExtractedEndorsement(
            endorsement_type=EndorsementType(endo_data["endorsement_type"]),
            found=endo_data.get("found", False),
            source_text=endo_data.get("source_text"),
            confidence=Confidence(endo_data.get("confidence", "low")),
        )
        endorsements.append(endo)

    return ExtractedData(
        named_insured=fixture_data.get("named_insured"),
        producer_name=fixture_data.get("producer_name"),
        producer_phone=fixture_data.get("producer_phone"),
        producer_email=fixture_data.get("producer_email"),
        coverages=coverages,
        endorsements=endorsements,
        description_of_operations=fixture_data.get("description_of_operations"),
        certificate_holder=fixture_data.get("certificate_holder"),
        certificate_number=fixture_data.get("certificate_number"),
        extraction_method=fixture_data.get("extraction_method", "text"),
    )


def create_default_requirements() -> RequirementsProfile:
    """Create a default requirements profile for testing."""
    return RequirementsProfile(
        profile_name="Test Profile",
        entity_name="Your Hotel LLC",
        entity_address="123 Main Street, City, ST 12345",
        coverage_requirements=[
            CoverageRequirement(
                coverage_type=CoverageType.GL,
                required=True,
                per_occurrence_min=1_000_000,
                aggregate_min=2_000_000,
            ),
            CoverageRequirement(
                coverage_type=CoverageType.AUTO,
                required=True,
                combined_single_limit_min=1_000_000,
            ),
            CoverageRequirement(
                coverage_type=CoverageType.WC,
                required=True,
                each_accident_min=500_000,
                disease_policy_min=500_000,
                disease_each_employee_min=500_000,
            ),
            CoverageRequirement(
                coverage_type=CoverageType.UMBRELLA,
                required=True,
                per_occurrence_min=5_000_000,
                aggregate_min=5_000_000,
            ),
        ],
        require_additional_insured=True,
        require_primary_noncontributory=True,
        require_waiver_subrogation=True,
        check_policy_dates=True,
        certificate_holder_must_include="Your Hotel LLC",
    )


class TestCompliantVendor:
    """Test fully compliant vendor COI."""

    def test_compliant_vendor_passes(self):
        """A fully compliant vendor should get GREEN verdict."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["compliant_vendor"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert result.verdict == Verdict.GREEN
        assert len(result.issues) == 0
        assert result.fix_email is None

    def test_compliant_vendor_has_all_coverages(self):
        """Compliant vendor should have all required coverages detected."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["compliant_vendor"])

        coverage_types = [c.coverage_type for c in extracted.coverages]
        assert CoverageType.GL in coverage_types
        assert CoverageType.AUTO in coverage_types
        assert CoverageType.WC in coverage_types
        assert CoverageType.UMBRELLA in coverage_types


class TestInsufficientLimits:
    """Test vendor with insufficient coverage limits."""

    def test_insufficient_limits_fails(self):
        """Vendor with low limits should get RED verdict."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert result.verdict == Verdict.RED
        assert len(result.issues) > 0

    def test_insufficient_limits_identifies_specific_issues(self):
        """Should identify specific limit deficiencies."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        # Should have issues for GL limits, Auto limits, missing WC, missing Umbrella
        coverage_issues = [i for i in result.issues if i.category == "coverage"]
        assert len(coverage_issues) >= 2

    def test_insufficient_limits_generates_fix_email(self):
        """Should generate fix email for non-compliant vendor."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert result.fix_email is not None
        assert "Coverage Issues" in result.fix_email or "Required" in result.fix_email


class TestExpiredPolicy:
    """Test vendor with expired policy."""

    def test_expired_policy_fails(self):
        """Vendor with expired policy should get RED verdict."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["expired_policy"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert result.verdict == Verdict.RED

    def test_expired_policy_identifies_date_issue(self):
        """Should identify the policy is expired."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["expired_policy"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        date_issues = [i for i in result.issues if i.category == "dates"]
        assert len(date_issues) >= 1
        assert any("EXPIRED" in i.message or "expired" in i.message.lower() for i in date_issues)


class TestMissingCoverages:
    """Test vendor with missing coverage types."""

    def test_missing_coverages_fails(self):
        """Vendor missing required coverages should get RED verdict."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["missing_coverages"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert result.verdict == Verdict.RED

    def test_missing_coverages_identifies_missing_types(self):
        """Should identify which coverages are missing."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["missing_coverages"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        coverage_issues = [i for i in result.issues if i.category == "coverage"]
        missing_messages = [i.message for i in coverage_issues if "Missing" in i.message]

        # Should be missing Auto, WC, and Umbrella
        assert len(missing_messages) >= 3


class TestPartialExtraction:
    """Test vendor with partial/unclear extraction."""

    def test_partial_extraction_warns(self):
        """Partial extraction should result in warnings (YELLOW)."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["partial_extraction"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        # Should have warnings for missing data
        yellow_issues = [i for i in result.issues if i.severity == Verdict.YELLOW]
        assert len(yellow_issues) > 0


class TestEndorsementChecks:
    """Test endorsement requirement checks."""

    def test_missing_endorsements_flagged(self):
        """Missing endorsements should be flagged as issues."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        endo_issues = [i for i in result.issues if i.category == "endorsement"]
        assert len(endo_issues) >= 3  # AI, PNC, WOS

    def test_endorsement_issues_suggest_forms(self):
        """Endorsement issues should suggest specific forms."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        endo_issues = [i for i in result.issues if i.category == "endorsement"]
        details_text = " ".join(i.details or "" for i in endo_issues)

        # Should mention CG form numbers
        assert "CG" in details_text


class TestRequirementsProfileCustomization:
    """Test custom requirements profile behavior."""

    def test_optional_coverage_not_required(self):
        """Optional coverages should not fail if missing."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["compliant_vendor"])

        # Create profile with optional professional liability
        requirements = RequirementsProfile(
            profile_name="Test",
            entity_name="Test Entity",
            coverage_requirements=[
                CoverageRequirement(
                    coverage_type=CoverageType.GL,
                    required=True,
                    per_occurrence_min=1_000_000,
                ),
                CoverageRequirement(
                    coverage_type=CoverageType.PROFESSIONAL,
                    required=False,  # Optional
                    per_occurrence_min=1_000_000,
                ),
            ],
            require_additional_insured=False,
            require_primary_noncontributory=False,
            require_waiver_subrogation=False,
            check_policy_dates=False,
        )

        result = check_compliance(extracted, requirements)

        # Should pass since professional is optional
        assert result.verdict == Verdict.GREEN

    def test_disabled_date_check(self):
        """Disabling date check should not flag expired policies."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["expired_policy"])

        requirements = RequirementsProfile(
            profile_name="No Date Check",
            entity_name="Test Entity",
            coverage_requirements=[],
            require_additional_insured=False,
            require_primary_noncontributory=False,
            require_waiver_subrogation=False,
            check_policy_dates=False,  # Disabled
        )

        result = check_compliance(extracted, requirements)

        date_issues = [i for i in result.issues if i.category == "dates"]
        assert len(date_issues) == 0


class TestSummaryAndEmail:
    """Test summary and email generation."""

    def test_compliant_summary(self):
        """Compliant vendor should have positive summary."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["compliant_vendor"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert "compliant" in result.summary.lower() or "met" in result.summary.lower()

    def test_fix_email_includes_vendor_name(self):
        """Fix email should include vendor name."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert extracted.named_insured in result.fix_email

    def test_fix_email_includes_entity_name(self):
        """Fix email should include the certificate holder entity name."""
        fixtures = load_fixtures()
        extracted = create_extracted_data(fixtures["insufficient_limits"])
        requirements = create_default_requirements()

        result = check_compliance(extracted, requirements)

        assert requirements.entity_name in result.fix_email


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
