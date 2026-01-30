"""
Compliance Rules Engine for COI verification.

Compares extracted COI data against requirements profile and generates
detailed compliance report with issues and fix email.
"""

from datetime import date
from typing import List, Optional
import re

from app.models import (
    ExtractedData, ExtractedCoverage, RequirementsProfile, CoverageRequirement,
    ComplianceResult, ComplianceIssue, Verdict, Confidence,
    CoverageType, EndorsementType
)


class ComplianceEngine:
    """Engine for checking COI compliance against requirements."""

    def __init__(self, requirements: RequirementsProfile):
        self.requirements = requirements
        self.issues: List[ComplianceIssue] = []

    def check(self, extracted: ExtractedData) -> ComplianceResult:
        """
        Run all compliance checks and return result.

        Args:
            extracted: Extracted data from COI

        Returns:
            ComplianceResult with verdict, issues, and fix email
        """
        self.issues = []

        # Run all checks
        self._check_named_insured(extracted)
        self._check_coverages(extracted)
        self._check_endorsements(extracted)
        self._check_policy_dates(extracted)
        self._check_certificate_holder(extracted)

        # Calculate overall verdict
        verdict = self._calculate_verdict()

        # Generate summary and fix email
        summary = self._generate_summary(extracted)
        fix_email = self._generate_fix_email(extracted) if self.issues else None

        return ComplianceResult(
            verdict=verdict,
            issues=self.issues,
            extracted_data=extracted,
            requirements_profile=self.requirements,
            fix_email=fix_email,
            summary=summary
        )

    def _check_named_insured(self, extracted: ExtractedData) -> None:
        """Check that named insured is present."""
        if not extracted.named_insured:
            self.issues.append(ComplianceIssue(
                severity=Verdict.YELLOW,
                category="insured",
                message="Could not extract Named Insured from COI",
                details="Manual verification required",
                confidence=Confidence.HIGH
            ))

    def _check_coverages(self, extracted: ExtractedData) -> None:
        """Check all coverage requirements."""
        for req in self.requirements.coverage_requirements:
            if not req.required:
                continue

            # Find matching coverage in extracted data
            coverage = self._find_coverage(extracted.coverages, req.coverage_type)

            if not coverage:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"Missing {self._coverage_name(req.coverage_type)} coverage",
                    details="COI does not show this required coverage type",
                    confidence=Confidence.HIGH
                ))
                continue

            # Check limits based on coverage type
            self._check_coverage_limits(coverage, req)

    def _check_coverage_limits(
        self, coverage: ExtractedCoverage, req: CoverageRequirement
    ) -> None:
        """Check that coverage limits meet requirements."""
        coverage_name = self._coverage_name(req.coverage_type)

        # General Liability / Umbrella limits
        if req.per_occurrence_min is not None:
            if coverage.per_occurrence_limit is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="coverage",
                    message=f"{coverage_name}: Could not extract per occurrence limit",
                    details="Manual verification required",
                    confidence=Confidence.MEDIUM
                ))
            elif coverage.per_occurrence_limit < req.per_occurrence_min:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"{coverage_name}: Per occurrence limit insufficient",
                    details=f"Required: ${req.per_occurrence_min:,} | Found: ${coverage.per_occurrence_limit:,}",
                    confidence=Confidence.HIGH
                ))

        if req.aggregate_min is not None:
            if coverage.aggregate_limit is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="coverage",
                    message=f"{coverage_name}: Could not extract aggregate limit",
                    details="Manual verification required",
                    confidence=Confidence.MEDIUM
                ))
            elif coverage.aggregate_limit < req.aggregate_min:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"{coverage_name}: Aggregate limit insufficient",
                    details=f"Required: ${req.aggregate_min:,} | Found: ${coverage.aggregate_limit:,}",
                    confidence=Confidence.HIGH
                ))

        # Auto liability CSL
        if req.combined_single_limit_min is not None:
            if coverage.combined_single_limit is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="coverage",
                    message=f"{coverage_name}: Could not extract combined single limit",
                    details="Manual verification required",
                    confidence=Confidence.MEDIUM
                ))
            elif coverage.combined_single_limit < req.combined_single_limit_min:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"{coverage_name}: Combined single limit insufficient",
                    details=f"Required: ${req.combined_single_limit_min:,} | Found: ${coverage.combined_single_limit:,}",
                    confidence=Confidence.HIGH
                ))

        # Workers Comp limits
        if req.each_accident_min is not None:
            if coverage.each_accident_limit is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="coverage",
                    message=f"{coverage_name}: Could not extract each accident limit",
                    details="Manual verification required",
                    confidence=Confidence.MEDIUM
                ))
            elif coverage.each_accident_limit < req.each_accident_min:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"{coverage_name}: Each accident limit insufficient",
                    details=f"Required: ${req.each_accident_min:,} | Found: ${coverage.each_accident_limit:,}",
                    confidence=Confidence.HIGH
                ))

        if req.disease_policy_min is not None:
            if coverage.disease_policy_limit is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="coverage",
                    message=f"{coverage_name}: Could not extract disease policy limit",
                    details="Manual verification required",
                    confidence=Confidence.MEDIUM
                ))
            elif coverage.disease_policy_limit < req.disease_policy_min:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"{coverage_name}: Disease policy limit insufficient",
                    details=f"Required: ${req.disease_policy_min:,} | Found: ${coverage.disease_policy_limit:,}",
                    confidence=Confidence.HIGH
                ))

        if req.disease_each_employee_min is not None:
            if coverage.disease_each_employee is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="coverage",
                    message=f"{coverage_name}: Could not extract disease each employee limit",
                    details="Manual verification required",
                    confidence=Confidence.MEDIUM
                ))
            elif coverage.disease_each_employee < req.disease_each_employee_min:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="coverage",
                    message=f"{coverage_name}: Disease each employee limit insufficient",
                    details=f"Required: ${req.disease_each_employee_min:,} | Found: ${coverage.disease_each_employee:,}",
                    confidence=Confidence.HIGH
                ))

    def _check_endorsements(self, extracted: ExtractedData) -> None:
        """Check required endorsements are indicated on COI."""

        # Additional Insured
        if self.requirements.require_additional_insured:
            ai_found = any(
                e.endorsement_type == EndorsementType.ADDITIONAL_INSURED and e.found
                for e in extracted.endorsements
            )
            if not ai_found:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="endorsement",
                    message="Additional Insured endorsement not indicated",
                    details=(
                        "COI does not show Additional Insured status. "
                        "Request endorsement forms CG 20 10 + CG 20 37 (or equivalent) "
                        f"naming {self.requirements.entity_name} as additional insured."
                    ),
                    confidence=Confidence.MEDIUM
                ))

        # Primary & Noncontributory
        if self.requirements.require_primary_noncontributory:
            pnc_found = any(
                e.endorsement_type == EndorsementType.PRIMARY_NONCONTRIBUTORY and e.found
                for e in extracted.endorsements
            )
            if not pnc_found:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="endorsement",
                    message="Primary & Noncontributory endorsement not indicated",
                    details=(
                        "COI does not indicate Primary & Noncontributory coverage. "
                        "Request endorsement form CG 20 01 (or equivalent)."
                    ),
                    confidence=Confidence.MEDIUM
                ))

        # Waiver of Subrogation
        if self.requirements.require_waiver_subrogation:
            wos_found = any(
                e.endorsement_type == EndorsementType.WAIVER_SUBROGATION and e.found
                for e in extracted.endorsements
            )
            if not wos_found:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="endorsement",
                    message="Waiver of Subrogation endorsement not indicated",
                    details=(
                        "COI does not indicate Waiver of Subrogation. "
                        "Request endorsement form CG 24 04 (or equivalent)."
                    ),
                    confidence=Confidence.MEDIUM
                ))

    def _check_policy_dates(self, extracted: ExtractedData) -> None:
        """Check that policy dates are valid (not expired, not future-dated)."""
        if not self.requirements.check_policy_dates:
            return

        today = date.today()

        for coverage in extracted.coverages:
            coverage_name = self._coverage_name(coverage.coverage_type)

            if coverage.effective_date is None and coverage.expiration_date is None:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="dates",
                    message=f"{coverage_name}: Could not extract policy dates",
                    details="Manual verification of policy period required",
                    confidence=Confidence.MEDIUM
                ))
                continue

            # Check not expired
            if coverage.expiration_date and coverage.expiration_date < today:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.RED,
                    category="dates",
                    message=f"{coverage_name}: Policy is EXPIRED",
                    details=f"Policy expired on {coverage.expiration_date.strftime('%m/%d/%Y')}",
                    confidence=Confidence.HIGH
                ))

            # Check effective date is not in future
            if coverage.effective_date and coverage.effective_date > today:
                self.issues.append(ComplianceIssue(
                    severity=Verdict.YELLOW,
                    category="dates",
                    message=f"{coverage_name}: Policy not yet effective",
                    details=f"Policy becomes effective {coverage.effective_date.strftime('%m/%d/%Y')}",
                    confidence=Confidence.HIGH
                ))

    def _check_certificate_holder(self, extracted: ExtractedData) -> None:
        """Check certificate holder matches requirements."""
        if not self.requirements.certificate_holder_must_include:
            return

        if not extracted.certificate_holder:
            self.issues.append(ComplianceIssue(
                severity=Verdict.YELLOW,
                category="holder",
                message="Could not extract Certificate Holder",
                details="Manual verification required",
                confidence=Confidence.MEDIUM
            ))
            return

        # Fuzzy match - check if required entity name appears
        required_lower = self.requirements.certificate_holder_must_include.lower()
        holder_lower = extracted.certificate_holder.lower()

        # Extract key words from required name
        required_words = set(re.findall(r'\b\w{3,}\b', required_lower))
        holder_words = set(re.findall(r'\b\w{3,}\b', holder_lower))

        # Check overlap
        matches = required_words & holder_words
        match_ratio = len(matches) / len(required_words) if required_words else 0

        if match_ratio < 0.5:
            self.issues.append(ComplianceIssue(
                severity=Verdict.YELLOW,
                category="holder",
                message="Certificate Holder may not match required entity",
                details=f"Required: {self.requirements.certificate_holder_must_include}\nFound: {extracted.certificate_holder}",
                confidence=Confidence.MEDIUM
            ))

    def _find_coverage(
        self, coverages: List[ExtractedCoverage], coverage_type: CoverageType
    ) -> Optional[ExtractedCoverage]:
        """Find a coverage by type in the list."""
        for c in coverages:
            if c.coverage_type == coverage_type:
                return c
        return None

    def _coverage_name(self, coverage_type: CoverageType) -> str:
        """Get human-readable name for coverage type."""
        names = {
            CoverageType.GL: "General Liability",
            CoverageType.AUTO: "Auto Liability",
            CoverageType.WC: "Workers Compensation",
            CoverageType.UMBRELLA: "Umbrella/Excess",
            CoverageType.PROFESSIONAL: "Professional Liability/E&O",
        }
        return names.get(coverage_type, str(coverage_type))

    def _calculate_verdict(self) -> Verdict:
        """Calculate overall verdict based on issues."""
        if not self.issues:
            return Verdict.GREEN

        has_red = any(i.severity == Verdict.RED for i in self.issues)
        if has_red:
            return Verdict.RED

        return Verdict.YELLOW

    def _generate_summary(self, extracted: ExtractedData) -> str:
        """Generate a text summary of the compliance check."""
        red_count = sum(1 for i in self.issues if i.severity == Verdict.RED)
        yellow_count = sum(1 for i in self.issues if i.severity == Verdict.YELLOW)

        if red_count == 0 and yellow_count == 0:
            return "All requirements met. COI is compliant."

        parts = []
        if red_count > 0:
            parts.append(f"{red_count} critical issue(s)")
        if yellow_count > 0:
            parts.append(f"{yellow_count} warning(s)")

        return f"Found {' and '.join(parts)} requiring attention."

    def _generate_fix_email(self, extracted: ExtractedData) -> str:
        """Generate email requesting corrections from vendor/agent."""
        vendor_name = extracted.named_insured or "[Vendor Name]"
        producer = extracted.producer_name or "[Producer/Agent]"

        email_lines = [
            f"Subject: Certificate of Insurance - Corrections Required",
            "",
            f"Dear {producer},",
            "",
            f"We have reviewed the Certificate of Insurance provided for {vendor_name} "
            f"and found the following items that need to be addressed before we can "
            f"approve the vendor for work:",
            "",
        ]

        # Group issues by category
        coverage_issues = [i for i in self.issues if i.category == "coverage"]
        endorsement_issues = [i for i in self.issues if i.category == "endorsement"]
        date_issues = [i for i in self.issues if i.category == "dates"]
        other_issues = [i for i in self.issues if i.category not in ("coverage", "endorsement", "dates")]

        if coverage_issues:
            email_lines.append("**Coverage Issues:**")
            for issue in coverage_issues:
                email_lines.append(f"- {issue.message}")
                if issue.details:
                    email_lines.append(f"  {issue.details}")
            email_lines.append("")

        if endorsement_issues:
            email_lines.append("**Required Endorsements:**")
            for issue in endorsement_issues:
                email_lines.append(f"- {issue.message}")
                if issue.details:
                    email_lines.append(f"  {issue.details}")
            email_lines.append("")

        if date_issues:
            email_lines.append("**Date Issues:**")
            for issue in date_issues:
                email_lines.append(f"- {issue.message}")
                if issue.details:
                    email_lines.append(f"  {issue.details}")
            email_lines.append("")

        if other_issues:
            email_lines.append("**Other Issues:**")
            for issue in other_issues:
                email_lines.append(f"- {issue.message}")
                if issue.details:
                    email_lines.append(f"  {issue.details}")
            email_lines.append("")

        email_lines.extend([
            f"The certificate holder should be listed as:",
            f"  {self.requirements.entity_name}",
        ])

        if self.requirements.entity_address:
            email_lines.append(f"  {self.requirements.entity_address}")

        email_lines.extend([
            "",
            "Please provide an updated Certificate of Insurance with the above "
            "corrections at your earliest convenience.",
            "",
            "Thank you for your prompt attention to this matter.",
            "",
            "Best regards,",
            "[Your Name]",
            f"{self.requirements.entity_name}",
        ])

        return "\n".join(email_lines)


def check_compliance(
    extracted: ExtractedData, requirements: RequirementsProfile
) -> ComplianceResult:
    """
    Convenience function to check COI compliance.

    Args:
        extracted: Extracted data from COI
        requirements: Requirements profile to check against

    Returns:
        ComplianceResult with verdict, issues, and fix email
    """
    engine = ComplianceEngine(requirements)
    return engine.check(extracted)
