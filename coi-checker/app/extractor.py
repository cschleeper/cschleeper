"""
PDF Extraction Module for COI documents.

Handles text extraction with OCR fallback for scanned/image PDFs.
Designed to handle ACORD 25 certificate layouts.
"""

import re
import io
from datetime import date, datetime
from typing import Optional, List, Tuple
from dateutil import parser as date_parser

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import pytesseract
    from PIL import Image
except ImportError:
    pytesseract = None
    Image = None

from app.models import (
    ExtractedData, ExtractedCoverage, ExtractedEndorsement,
    CoverageType, EndorsementType, Confidence
)


class COIExtractor:
    """Extract structured data from Certificate of Insurance PDFs."""

    # Patterns for limit parsing (handles various formats)
    LIMIT_PATTERNS = [
        r'\$?\s*([\d,]+(?:\.\d{2})?)\s*(?:K|M|000)?',
        r'([\d,]+)\s*(?:per|each|aggregate|limit)',
    ]

    # Common date formats in COIs
    DATE_PATTERNS = [
        r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})',
        r'([A-Za-z]+\s+\d{1,2},?\s+\d{4})',
    ]

    # Endorsement indicator phrases
    ENDORSEMENT_INDICATORS = {
        EndorsementType.ADDITIONAL_INSURED: [
            r'additional\s+insured',
            r'add[\'"]?l\s+ins[ud]',
            r'named\s+as\s+additional',
            r'included\s+as\s+additional',
            r'CG\s*20\s*10',
            r'CG\s*20\s*37',
            r'CG\s*20\s*26',
        ],
        EndorsementType.PRIMARY_NONCONTRIBUTORY: [
            r'primary\s+and\s+non-?contributory',
            r'primary\s*[&/]\s*non-?contrib',
            r'primary\s+non-?contributory',
            r'CG\s*20\s*01',
        ],
        EndorsementType.WAIVER_SUBROGATION: [
            r'waiver\s+of\s+subrogation',
            r'waiver\s+of\s+subroga',
            r'subrogation\s+waived',
            r'WOS',
            r'CG\s*24\s*04',
        ],
    }

    def __init__(self):
        self.extraction_method = "text"

    def extract(self, pdf_bytes: bytes) -> ExtractedData:
        """
        Extract data from PDF bytes.

        Strategy:
        1. Try text extraction first (faster, more accurate if available)
        2. Fall back to OCR if text extraction yields insufficient content
        """
        # Try text extraction first
        text = self._extract_text(pdf_bytes)

        # If text is too short or garbled, try OCR
        if not text or len(text.strip()) < 100:
            ocr_text = self._extract_ocr(pdf_bytes)
            if ocr_text and len(ocr_text.strip()) > len(text.strip() if text else ""):
                text = ocr_text
                self.extraction_method = "ocr"

        if not text:
            return ExtractedData(raw_text="", extraction_method="failed")

        # Normalize whitespace
        text = self._normalize_text(text)

        # Parse structured data
        return self._parse_coi_text(text)

    def _extract_text(self, pdf_bytes: bytes) -> Optional[str]:
        """Extract text using PyMuPDF or pdfplumber."""
        text_parts = []

        # Try PyMuPDF first (faster)
        if fitz:
            try:
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                for page in doc:
                    text_parts.append(page.get_text())
                doc.close()
                if text_parts:
                    return "\n".join(text_parts)
            except Exception:
                pass

        # Fallback to pdfplumber
        if pdfplumber:
            try:
                with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                    for page in pdf.pages:
                        page_text = page.extract_text()
                        if page_text:
                            text_parts.append(page_text)
                if text_parts:
                    return "\n".join(text_parts)
            except Exception:
                pass

        return None

    def _extract_ocr(self, pdf_bytes: bytes) -> Optional[str]:
        """Extract text using OCR (Tesseract)."""
        if not pytesseract or not fitz or not Image:
            return None

        text_parts = []
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            for page in doc:
                # Render page to image at 300 DPI
                mat = fitz.Matrix(300 / 72, 300 / 72)
                pix = page.get_pixmap(matrix=mat)
                img_bytes = pix.tobytes("png")

                # OCR the image
                img = Image.open(io.BytesIO(img_bytes))
                page_text = pytesseract.image_to_string(img)
                if page_text:
                    text_parts.append(page_text)

            doc.close()
            self.extraction_method = "ocr"
            return "\n".join(text_parts) if text_parts else None
        except Exception:
            return None

    def _normalize_text(self, text: str) -> str:
        """Normalize whitespace and clean up OCR artifacts."""
        # Replace multiple spaces/tabs with single space
        text = re.sub(r'[ \t]+', ' ', text)
        # Normalize line endings
        text = re.sub(r'\r\n?', '\n', text)
        # Remove excessive blank lines
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()

    def _parse_coi_text(self, text: str) -> ExtractedData:
        """Parse normalized COI text into structured data."""
        data = ExtractedData(
            raw_text=text,
            extraction_method=self.extraction_method
        )

        # Extract named insured
        data.named_insured = self._extract_named_insured(text)

        # Extract producer info
        data.producer_name, data.producer_phone, data.producer_email = \
            self._extract_producer(text)

        # Extract coverages
        data.coverages = self._extract_coverages(text)

        # Extract description of operations
        data.description_of_operations = self._extract_description(text)

        # Extract certificate holder
        data.certificate_holder = self._extract_certificate_holder(text)

        # Extract endorsements from description
        data.endorsements = self._extract_endorsements(text, data.description_of_operations)

        # Extract certificate number
        data.certificate_number = self._extract_certificate_number(text)

        return data

    def _extract_named_insured(self, text: str) -> Optional[str]:
        """Extract the named insured from COI text."""
        patterns = [
            r'(?:INSURED|NAMED\s+INSURED)[:\s]*\n?([A-Z][A-Za-z0-9\s,\.&\'-]+?)(?:\n|$)',
            r'(?:INSURED)[:\s]+([^\n]+)',
            r'THIS\s+IS\s+TO\s+CERTIFY.*?(?:named\s+)?insured[:\s]+([^\n]+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                insured = match.group(1).strip()
                # Clean up common artifacts
                insured = re.sub(r'\s+', ' ', insured)
                if len(insured) > 3:  # Sanity check
                    return insured
        return None

    def _extract_producer(self, text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Extract producer/agency name, phone, and email."""
        name = None
        phone = None
        email = None

        # Look for PRODUCER section
        producer_match = re.search(
            r'PRODUCER[:\s]*\n?([A-Za-z][A-Za-z0-9\s,\.&\'-]+?)(?:\n|$)',
            text, re.IGNORECASE
        )
        if producer_match:
            name = producer_match.group(1).strip()

        # Extract phone
        phone_match = re.search(
            r'(?:PHONE|TEL|FAX)?[:\s]*\(?(\d{3})\)?[-.\s]?(\d{3})[-.\s]?(\d{4})',
            text
        )
        if phone_match:
            phone = f"({phone_match.group(1)}) {phone_match.group(2)}-{phone_match.group(3)}"

        # Extract email
        email_match = re.search(
            r'[\w\.-]+@[\w\.-]+\.\w+',
            text
        )
        if email_match:
            email = email_match.group(0)

        return name, phone, email

    def _extract_coverages(self, text: str) -> List[ExtractedCoverage]:
        """Extract coverage information from COI text."""
        coverages = []

        # General Liability
        gl_coverage = self._extract_gl_coverage(text)
        if gl_coverage:
            coverages.append(gl_coverage)

        # Auto Liability
        auto_coverage = self._extract_auto_coverage(text)
        if auto_coverage:
            coverages.append(auto_coverage)

        # Workers Compensation
        wc_coverage = self._extract_wc_coverage(text)
        if wc_coverage:
            coverages.append(wc_coverage)

        # Umbrella/Excess
        umbrella_coverage = self._extract_umbrella_coverage(text)
        if umbrella_coverage:
            coverages.append(umbrella_coverage)

        return coverages

    def _extract_gl_coverage(self, text: str) -> Optional[ExtractedCoverage]:
        """Extract General Liability coverage details."""
        # Look for GL section
        gl_section = re.search(
            r'(?:COMMERCIAL\s+)?GENERAL\s+LIABILITY.*?(?=(?:AUTO|VEHICLE|UMBRELLA|EXCESS|WORKERS|$))',
            text, re.IGNORECASE | re.DOTALL
        )

        if not gl_section:
            return None

        section_text = gl_section.group(0)
        coverage = ExtractedCoverage(coverage_type=CoverageType.GL)

        # Extract limits
        # Per occurrence
        occ_match = re.search(
            r'(?:EACH\s+OCCURRENCE|PER\s+OCCURRENCE)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if occ_match:
            coverage.per_occurrence_limit = self._parse_limit(occ_match.group(1))

        # Aggregate
        agg_match = re.search(
            r'(?:GENERAL\s+AGGREGATE|GEN[\'.]?\s+AGG)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if agg_match:
            coverage.aggregate_limit = self._parse_limit(agg_match.group(1))

        # Extract dates
        coverage.effective_date, coverage.expiration_date = \
            self._extract_policy_dates(section_text)

        # Extract policy number
        coverage.policy_number = self._extract_policy_number(section_text)

        # Extract carrier
        coverage.carrier = self._extract_carrier(section_text, text)

        # Set confidence based on what we found
        if coverage.per_occurrence_limit and coverage.aggregate_limit:
            coverage.confidence = Confidence.HIGH
        elif coverage.per_occurrence_limit or coverage.aggregate_limit:
            coverage.confidence = Confidence.MEDIUM
        else:
            coverage.confidence = Confidence.LOW

        return coverage

    def _extract_auto_coverage(self, text: str) -> Optional[ExtractedCoverage]:
        """Extract Auto Liability coverage details."""
        auto_section = re.search(
            r'(?:AUTO(?:MOBILE)?\s+LIABILITY|VEHICLE\s+LIABILITY).*?(?=(?:UMBRELLA|EXCESS|WORKERS|GENERAL|$))',
            text, re.IGNORECASE | re.DOTALL
        )

        if not auto_section:
            return None

        section_text = auto_section.group(0)
        coverage = ExtractedCoverage(coverage_type=CoverageType.AUTO)

        # Combined single limit
        csl_match = re.search(
            r'(?:COMBINED\s+SINGLE\s+LIMIT|CSL|EACH\s+ACCIDENT)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if csl_match:
            coverage.combined_single_limit = self._parse_limit(csl_match.group(1))

        coverage.effective_date, coverage.expiration_date = \
            self._extract_policy_dates(section_text)
        coverage.policy_number = self._extract_policy_number(section_text)
        coverage.carrier = self._extract_carrier(section_text, text)

        if coverage.combined_single_limit:
            coverage.confidence = Confidence.HIGH
        else:
            coverage.confidence = Confidence.LOW

        return coverage

    def _extract_wc_coverage(self, text: str) -> Optional[ExtractedCoverage]:
        """Extract Workers Compensation coverage details."""
        wc_section = re.search(
            r'WORKERS\s+COMP(?:ENSATION)?.*?(?=(?:UMBRELLA|EXCESS|GENERAL|AUTO|$))',
            text, re.IGNORECASE | re.DOTALL
        )

        if not wc_section:
            return None

        section_text = wc_section.group(0)
        coverage = ExtractedCoverage(coverage_type=CoverageType.WC)

        # Each Accident
        ea_match = re.search(
            r'(?:E\.?L\.?\s+EACH\s+ACCIDENT|EACH\s+ACCIDENT)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if ea_match:
            coverage.each_accident_limit = self._parse_limit(ea_match.group(1))

        # Disease - Policy Limit
        dp_match = re.search(
            r'(?:E\.?L\.?\s+DISEASE\s*-?\s*POLICY|DISEASE.*POLICY)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if dp_match:
            coverage.disease_policy_limit = self._parse_limit(dp_match.group(1))

        # Disease - Each Employee
        de_match = re.search(
            r'(?:E\.?L\.?\s+DISEASE\s*-?\s*EA\.?\s*EMP|DISEASE.*EMPLOYEE)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if de_match:
            coverage.disease_each_employee = self._parse_limit(de_match.group(1))

        coverage.effective_date, coverage.expiration_date = \
            self._extract_policy_dates(section_text)
        coverage.policy_number = self._extract_policy_number(section_text)
        coverage.carrier = self._extract_carrier(section_text, text)

        if coverage.each_accident_limit:
            coverage.confidence = Confidence.HIGH
        else:
            coverage.confidence = Confidence.LOW

        return coverage

    def _extract_umbrella_coverage(self, text: str) -> Optional[ExtractedCoverage]:
        """Extract Umbrella/Excess coverage details."""
        umbrella_section = re.search(
            r'(?:UMBRELLA|EXCESS)\s+(?:LIAB(?:ILITY)?|LIABILITY).*?(?=(?:WORKERS|GENERAL|AUTO|$))',
            text, re.IGNORECASE | re.DOTALL
        )

        if not umbrella_section:
            return None

        section_text = umbrella_section.group(0)
        coverage = ExtractedCoverage(coverage_type=CoverageType.UMBRELLA)

        # Each Occurrence
        occ_match = re.search(
            r'(?:EACH\s+OCCURRENCE)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if occ_match:
            coverage.per_occurrence_limit = self._parse_limit(occ_match.group(1))

        # Aggregate
        agg_match = re.search(
            r'(?:AGGREGATE)[:\s$]*([0-9,]+)',
            section_text, re.IGNORECASE
        )
        if agg_match:
            coverage.aggregate_limit = self._parse_limit(agg_match.group(1))

        coverage.effective_date, coverage.expiration_date = \
            self._extract_policy_dates(section_text)
        coverage.policy_number = self._extract_policy_number(section_text)
        coverage.carrier = self._extract_carrier(section_text, text)

        if coverage.per_occurrence_limit:
            coverage.confidence = Confidence.HIGH
        else:
            coverage.confidence = Confidence.LOW

        return coverage

    def _extract_description(self, text: str) -> Optional[str]:
        """Extract the Description of Operations section."""
        patterns = [
            r'DESCRIPTION\s+OF\s+OPERATIONS.*?(?:CERTIFICATE\s+HOLDER|$)',
            r'OPERATIONS\s*/\s*LOCATIONS.*?(?:CERTIFICATE\s+HOLDER|$)',
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                desc = match.group(0).strip()
                # Clean up header
                desc = re.sub(
                    r'^DESCRIPTION\s+OF\s+OPERATIONS[:\s/A-Z]*',
                    '', desc, flags=re.IGNORECASE
                ).strip()
                if len(desc) > 10:
                    return desc
        return None

    def _extract_certificate_holder(self, text: str) -> Optional[str]:
        """Extract the Certificate Holder section."""
        match = re.search(
            r'CERTIFICATE\s+HOLDER[:\s]*\n?(.*?)(?:$|\n\n)',
            text, re.IGNORECASE | re.DOTALL
        )
        if match:
            holder = match.group(1).strip()
            # Clean up
            holder = re.sub(r'\s+', ' ', holder)
            if len(holder) > 5:
                return holder
        return None

    def _extract_endorsements(
        self, text: str, description: Optional[str]
    ) -> List[ExtractedEndorsement]:
        """Extract endorsement indicators from text."""
        endorsements = []
        search_text = text.lower()
        if description:
            search_text += "\n" + description.lower()

        for endo_type, patterns in self.ENDORSEMENT_INDICATORS.items():
            found = False
            source = None
            confidence = Confidence.LOW

            for pattern in patterns:
                match = re.search(pattern, search_text, re.IGNORECASE)
                if match:
                    found = True
                    source = match.group(0)
                    # Higher confidence if specific form number found
                    if re.search(r'CG\s*\d+\s*\d+', pattern):
                        confidence = Confidence.HIGH
                    else:
                        confidence = Confidence.MEDIUM
                    break

            endorsements.append(ExtractedEndorsement(
                endorsement_type=endo_type,
                found=found,
                source_text=source,
                confidence=confidence
            ))

        return endorsements

    def _extract_certificate_number(self, text: str) -> Optional[str]:
        """Extract certificate number."""
        match = re.search(
            r'CERTIFICATE\s+(?:NUMBER|NO\.?|#)[:\s]*([A-Z0-9-]+)',
            text, re.IGNORECASE
        )
        if match:
            return match.group(1).strip()
        return None

    def _parse_limit(self, value: str) -> Optional[int]:
        """Parse a limit value to integer dollars."""
        if not value:
            return None
        # Remove non-numeric characters except for potential multiplier
        clean = re.sub(r'[^\d.]', '', value)
        try:
            amount = float(clean)
            # Handle common formats
            if amount < 100:  # Likely in millions or thousands
                if 'M' in value.upper() or amount <= 10:
                    amount *= 1_000_000
                elif 'K' in value.upper():
                    amount *= 1_000
            return int(amount)
        except ValueError:
            return None

    def _extract_policy_dates(self, text: str) -> Tuple[Optional[date], Optional[date]]:
        """Extract effective and expiration dates from a section."""
        effective = None
        expiration = None

        # Look for date pairs (MM/DD/YYYY format common in COIs)
        date_pair_match = re.search(
            r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s*(?:TO|[-/])\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
            text
        )
        if date_pair_match:
            effective = self._parse_date(date_pair_match.group(1))
            expiration = self._parse_date(date_pair_match.group(2))

        return effective, expiration

    def _parse_date(self, date_str: str) -> Optional[date]:
        """Parse a date string to a date object."""
        if not date_str:
            return None
        try:
            parsed = date_parser.parse(date_str, fuzzy=True)
            return parsed.date()
        except Exception:
            return None

    def _extract_policy_number(self, text: str) -> Optional[str]:
        """Extract policy number from a section."""
        match = re.search(
            r'(?:POLICY\s+(?:NUMBER|NO\.?|#)|POL\s*#)[:\s]*([A-Z0-9-]+)',
            text, re.IGNORECASE
        )
        if match:
            return match.group(1).strip()

        # Try generic alphanumeric pattern
        match = re.search(r'([A-Z]{2,}\d{5,}[A-Z0-9-]*)', text)
        if match:
            return match.group(1)

        return None

    def _extract_carrier(self, section_text: str, full_text: str) -> Optional[str]:
        """Extract insurance carrier name."""
        # Look in INSURERS section
        insurers_match = re.search(
            r'INSURER[S]?\s*[A-Z]?[:\s]+([A-Za-z][A-Za-z\s&]+?)(?:\n|$)',
            full_text, re.IGNORECASE
        )
        if insurers_match:
            carrier = insurers_match.group(1).strip()
            if len(carrier) > 3:
                return carrier

        return None


def extract_coi(pdf_bytes: bytes) -> ExtractedData:
    """
    Convenience function to extract COI data from PDF bytes.

    Args:
        pdf_bytes: Raw bytes of the PDF file

    Returns:
        ExtractedData object with all parsed fields
    """
    extractor = COIExtractor()
    return extractor.extract(pdf_bytes)
