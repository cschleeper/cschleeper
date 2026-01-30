"""
Pydantic models for COI Compliance Checker.

Tech Stack Choice: Python FastAPI + Jinja/HTMX + Tailwind
Rationale:
- Python has superior PDF extraction libraries (PyMuPDF, pdfplumber, pytesseract)
- FastAPI provides fast development with automatic OpenAPI docs
- Jinja + HTMX allows interactive UI without complex JS build tooling
- Tailwind via CDN means zero frontend build step
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from enum import Enum
from datetime import date


class Verdict(str, Enum):
    """Traffic light verdict for compliance check."""
    GREEN = "green"   # Fully compliant
    YELLOW = "yellow" # Minor issues / needs review
    RED = "red"       # Non-compliant / critical issues


class Confidence(str, Enum):
    """Confidence level for extracted/matched data."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CoverageType(str, Enum):
    """Types of insurance coverage."""
    GL = "general_liability"
    AUTO = "auto_liability"
    WC = "workers_compensation"
    UMBRELLA = "umbrella_excess"
    PROFESSIONAL = "professional_eo"


class EndorsementType(str, Enum):
    """Types of endorsements to check."""
    ADDITIONAL_INSURED = "additional_insured"
    PRIMARY_NONCONTRIBUTORY = "primary_noncontributory"
    WAIVER_SUBROGATION = "waiver_subrogation"


# --- Extracted Data Models ---

class ExtractedCoverage(BaseModel):
    """A single extracted coverage line from COI."""
    coverage_type: CoverageType
    policy_number: Optional[str] = None
    carrier: Optional[str] = None
    effective_date: Optional[date] = None
    expiration_date: Optional[date] = None
    # Limits - stored as integers (dollars)
    per_occurrence_limit: Optional[int] = None
    aggregate_limit: Optional[int] = None
    combined_single_limit: Optional[int] = None  # For auto
    each_accident_limit: Optional[int] = None  # For WC
    disease_policy_limit: Optional[int] = None  # For WC
    disease_each_employee: Optional[int] = None  # For WC
    confidence: Confidence = Confidence.MEDIUM


class ExtractedEndorsement(BaseModel):
    """An endorsement found in the COI."""
    endorsement_type: EndorsementType
    found: bool = False
    source_text: Optional[str] = None  # The text that indicated this
    confidence: Confidence = Confidence.LOW


class ExtractedData(BaseModel):
    """All data extracted from a COI PDF."""
    named_insured: Optional[str] = None
    producer_name: Optional[str] = None
    producer_phone: Optional[str] = None
    producer_email: Optional[str] = None
    coverages: List[ExtractedCoverage] = Field(default_factory=list)
    endorsements: List[ExtractedEndorsement] = Field(default_factory=list)
    description_of_operations: Optional[str] = None
    certificate_holder: Optional[str] = None
    certificate_number: Optional[str] = None
    certificate_date: Optional[date] = None
    raw_text: Optional[str] = None  # Full extracted text for debugging
    extraction_method: str = "text"  # "text" or "ocr"


# --- Requirements Profile Models ---

class CoverageRequirement(BaseModel):
    """Required coverage limits."""
    coverage_type: CoverageType
    required: bool = True
    per_occurrence_min: Optional[int] = None
    aggregate_min: Optional[int] = None
    combined_single_limit_min: Optional[int] = None
    each_accident_min: Optional[int] = None  # WC
    disease_policy_min: Optional[int] = None  # WC
    disease_each_employee_min: Optional[int] = None  # WC


class RequirementsProfile(BaseModel):
    """A complete requirements profile for compliance checking."""
    profile_name: str = "Default Profile"
    entity_name: str  # The named insured must match or include this
    entity_address: Optional[str] = None

    # Coverage requirements
    coverage_requirements: List[CoverageRequirement] = Field(default_factory=list)

    # Endorsement requirements
    require_additional_insured: bool = True
    require_primary_noncontributory: bool = True
    require_waiver_subrogation: bool = True

    # Other rules
    check_policy_dates: bool = True
    min_carrier_rating: Optional[str] = None  # e.g., "A-"
    certificate_holder_must_include: Optional[str] = None


# --- Compliance Result Models ---

class ComplianceIssue(BaseModel):
    """A single compliance issue found."""
    severity: Verdict  # RED = critical, YELLOW = warning
    category: str  # e.g., "coverage", "endorsement", "dates"
    message: str
    details: Optional[str] = None
    confidence: Confidence = Confidence.HIGH


class ComplianceResult(BaseModel):
    """Complete compliance check result."""
    verdict: Verdict
    issues: List[ComplianceIssue] = Field(default_factory=list)
    extracted_data: ExtractedData
    requirements_profile: RequirementsProfile
    fix_email: Optional[str] = None
    summary: str = ""
