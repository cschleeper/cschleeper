"""
PDF Report Generator for COI compliance results.

Generates a downloadable PDF report with verdict, issues, and details.
"""

import io
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)

from app.models import ComplianceResult, Verdict, CoverageType


class ReportGenerator:
    """Generate PDF compliance reports."""

    # Colors for verdicts
    VERDICT_COLORS = {
        Verdict.GREEN: colors.HexColor("#059669"),  # Green
        Verdict.YELLOW: colors.HexColor("#D97706"),  # Amber
        Verdict.RED: colors.HexColor("#DC2626"),  # Red
    }

    def __init__(self, result: ComplianceResult):
        self.result = result
        self.styles = getSampleStyleSheet()
        self._setup_styles()

    def _setup_styles(self):
        """Set up custom paragraph styles."""
        self.styles.add(ParagraphStyle(
            name='VerdictGreen',
            parent=self.styles['Heading1'],
            textColor=self.VERDICT_COLORS[Verdict.GREEN],
            fontSize=24,
            spaceAfter=20,
        ))
        self.styles.add(ParagraphStyle(
            name='VerdictYellow',
            parent=self.styles['Heading1'],
            textColor=self.VERDICT_COLORS[Verdict.YELLOW],
            fontSize=24,
            spaceAfter=20,
        ))
        self.styles.add(ParagraphStyle(
            name='VerdictRed',
            parent=self.styles['Heading1'],
            textColor=self.VERDICT_COLORS[Verdict.RED],
            fontSize=24,
            spaceAfter=20,
        ))
        self.styles.add(ParagraphStyle(
            name='IssueRed',
            parent=self.styles['Normal'],
            textColor=self.VERDICT_COLORS[Verdict.RED],
            fontSize=10,
            leftIndent=20,
            spaceBefore=5,
        ))
        self.styles.add(ParagraphStyle(
            name='IssueYellow',
            parent=self.styles['Normal'],
            textColor=self.VERDICT_COLORS[Verdict.YELLOW],
            fontSize=10,
            leftIndent=20,
            spaceBefore=5,
        ))
        self.styles.add(ParagraphStyle(
            name='Detail',
            parent=self.styles['Normal'],
            textColor=colors.gray,
            fontSize=9,
            leftIndent=40,
        ))

    def generate(self) -> bytes:
        """Generate PDF report and return as bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
        )

        story = []

        # Header
        story.append(Paragraph(
            "Certificate of Insurance Compliance Report",
            self.styles['Title']
        ))
        story.append(Paragraph(
            f"Generated: {datetime.now().strftime('%B %d, %Y at %I:%M %p')}",
            self.styles['Normal']
        ))
        story.append(Spacer(1, 20))

        # Verdict
        verdict_text = self._verdict_text()
        verdict_style = f'Verdict{self.result.verdict.value.capitalize()}'
        story.append(Paragraph(verdict_text, self.styles[verdict_style]))
        story.append(Paragraph(self.result.summary, self.styles['Normal']))
        story.append(Spacer(1, 20))

        # Vendor Info
        story.append(Paragraph("Vendor Information", self.styles['Heading2']))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
        story.append(Spacer(1, 10))

        vendor_data = [
            ["Named Insured:", self.result.extracted_data.named_insured or "Not extracted"],
            ["Producer:", self.result.extracted_data.producer_name or "Not extracted"],
            ["Producer Phone:", self.result.extracted_data.producer_phone or "Not extracted"],
            ["Certificate #:", self.result.extracted_data.certificate_number or "Not extracted"],
        ]
        vendor_table = Table(vendor_data, colWidths=[2 * inch, 4.5 * inch])
        vendor_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (0, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        story.append(vendor_table)
        story.append(Spacer(1, 20))

        # Issues
        if self.result.issues:
            story.append(Paragraph("Compliance Issues", self.styles['Heading2']))
            story.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
            story.append(Spacer(1, 10))

            red_issues = [i for i in self.result.issues if i.severity == Verdict.RED]
            yellow_issues = [i for i in self.result.issues if i.severity == Verdict.YELLOW]

            if red_issues:
                story.append(Paragraph("Critical Issues:", self.styles['Heading3']))
                for issue in red_issues:
                    story.append(Paragraph(f"• {issue.message}", self.styles['IssueRed']))
                    if issue.details:
                        story.append(Paragraph(issue.details, self.styles['Detail']))
                story.append(Spacer(1, 10))

            if yellow_issues:
                story.append(Paragraph("Warnings:", self.styles['Heading3']))
                for issue in yellow_issues:
                    story.append(Paragraph(f"• {issue.message}", self.styles['IssueYellow']))
                    if issue.details:
                        story.append(Paragraph(issue.details, self.styles['Detail']))
                story.append(Spacer(1, 10))

        story.append(Spacer(1, 20))

        # Coverage Summary
        story.append(Paragraph("Coverage Summary", self.styles['Heading2']))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
        story.append(Spacer(1, 10))

        if self.result.extracted_data.coverages:
            coverage_data = [["Coverage Type", "Limits", "Policy Period"]]
            for cov in self.result.extracted_data.coverages:
                limits = self._format_limits(cov)
                dates = self._format_dates(cov)
                coverage_data.append([
                    self._coverage_name(cov.coverage_type),
                    limits,
                    dates,
                ])

            cov_table = Table(coverage_data, colWidths=[2 * inch, 2.5 * inch, 2 * inch])
            cov_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#F3F4F6")),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ]))
            story.append(cov_table)
        else:
            story.append(Paragraph(
                "No coverages could be extracted from the COI.",
                self.styles['Normal']
            ))

        story.append(Spacer(1, 20))

        # Endorsements
        story.append(Paragraph("Endorsements Indicated", self.styles['Heading2']))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
        story.append(Spacer(1, 10))

        if self.result.extracted_data.endorsements:
            for endo in self.result.extracted_data.endorsements:
                status = "Yes" if endo.found else "No"
                status_color = colors.green if endo.found else colors.red
                endo_name = self._endorsement_name(endo.endorsement_type)
                text = f"• {endo_name}: <font color='{status_color}'>{status}</font>"
                if endo.found and endo.source_text:
                    text += f" (found: \"{endo.source_text}\")"
                story.append(Paragraph(text, self.styles['Normal']))
        else:
            story.append(Paragraph(
                "No endorsement information extracted.",
                self.styles['Normal']
            ))

        story.append(Spacer(1, 20))

        # Requirements checked against
        story.append(Paragraph("Requirements Profile", self.styles['Heading2']))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
        story.append(Spacer(1, 10))
        story.append(Paragraph(
            f"Profile: {self.result.requirements_profile.profile_name}",
            self.styles['Normal']
        ))
        story.append(Paragraph(
            f"Entity: {self.result.requirements_profile.entity_name}",
            self.styles['Normal']
        ))

        # Footer note
        story.append(Spacer(1, 30))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.lightgrey))
        story.append(Spacer(1, 10))
        story.append(Paragraph(
            "<i>This report is generated automatically based on text extraction from the "
            "uploaded COI. Manual verification is recommended for all compliance decisions. "
            "Endorsement presence on the COI does not guarantee actual policy endorsement - "
            "request copies of endorsement forms for verification.</i>",
            ParagraphStyle(
                name='Footer',
                parent=self.styles['Normal'],
                fontSize=8,
                textColor=colors.gray,
            )
        ))

        doc.build(story)
        buffer.seek(0)
        return buffer.read()

    def _verdict_text(self) -> str:
        """Get display text for verdict."""
        texts = {
            Verdict.GREEN: "PASS - Compliant",
            Verdict.YELLOW: "REVIEW - Minor Issues",
            Verdict.RED: "FAIL - Non-Compliant",
        }
        return texts.get(self.result.verdict, "Unknown")

    def _coverage_name(self, coverage_type: CoverageType) -> str:
        """Get human-readable name for coverage type."""
        names = {
            CoverageType.GL: "General Liability",
            CoverageType.AUTO: "Auto Liability",
            CoverageType.WC: "Workers Compensation",
            CoverageType.UMBRELLA: "Umbrella/Excess",
            CoverageType.PROFESSIONAL: "Professional/E&O",
        }
        return names.get(coverage_type, str(coverage_type))

    def _endorsement_name(self, endo_type) -> str:
        """Get human-readable name for endorsement type."""
        from app.models import EndorsementType
        names = {
            EndorsementType.ADDITIONAL_INSURED: "Additional Insured",
            EndorsementType.PRIMARY_NONCONTRIBUTORY: "Primary & Noncontributory",
            EndorsementType.WAIVER_SUBROGATION: "Waiver of Subrogation",
        }
        return names.get(endo_type, str(endo_type))

    def _format_limits(self, coverage) -> str:
        """Format coverage limits for display."""
        parts = []
        if coverage.per_occurrence_limit:
            parts.append(f"Per Occ: ${coverage.per_occurrence_limit:,}")
        if coverage.aggregate_limit:
            parts.append(f"Agg: ${coverage.aggregate_limit:,}")
        if coverage.combined_single_limit:
            parts.append(f"CSL: ${coverage.combined_single_limit:,}")
        if coverage.each_accident_limit:
            parts.append(f"Each Acc: ${coverage.each_accident_limit:,}")
        if coverage.disease_policy_limit:
            parts.append(f"Disease: ${coverage.disease_policy_limit:,}")
        return "\n".join(parts) if parts else "Not extracted"

    def _format_dates(self, coverage) -> str:
        """Format coverage dates for display."""
        if coverage.effective_date and coverage.expiration_date:
            return f"{coverage.effective_date.strftime('%m/%d/%Y')} - {coverage.expiration_date.strftime('%m/%d/%Y')}"
        elif coverage.effective_date:
            return f"Eff: {coverage.effective_date.strftime('%m/%d/%Y')}"
        elif coverage.expiration_date:
            return f"Exp: {coverage.expiration_date.strftime('%m/%d/%Y')}"
        return "Not extracted"


def generate_report(result: ComplianceResult) -> bytes:
    """
    Generate a PDF compliance report.

    Args:
        result: The compliance check result

    Returns:
        PDF file as bytes
    """
    generator = ReportGenerator(result)
    return generator.generate()
