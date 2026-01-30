"""
FastAPI Application for COI Compliance Checker.

Simple web UI for uploading COI PDFs and checking compliance.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, UploadFile, Form, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.models import RequirementsProfile, CoverageRequirement, CoverageType, Verdict
from app.extractor import extract_coi
from app.compliance import check_compliance
from app.report import generate_report

# Initialize FastAPI app
app = FastAPI(
    title="COI Compliance Checker",
    description="Check vendor Certificates of Insurance against requirements",
    version="1.0.0"
)

# Setup templates
BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Config directory
CONFIG_DIR = BASE_DIR.parent / "config"

# Store for recent results (in-memory, for demo purposes)
# In production, use a proper cache or session storage
_recent_results = {}


def load_requirements_profile(profile_name: str = "default") -> RequirementsProfile:
    """Load a requirements profile from JSON file."""
    profile_path = CONFIG_DIR / f"{profile_name}_profile.json"

    if not profile_path.exists():
        # Return default profile
        return RequirementsProfile(
            profile_name="Default Profile",
            entity_name="Your Company LLC",
            entity_address="123 Main St, City, ST 12345",
            coverage_requirements=[
                CoverageRequirement(
                    coverage_type=CoverageType.GL,
                    per_occurrence_min=1_000_000,
                    aggregate_min=2_000_000,
                ),
                CoverageRequirement(
                    coverage_type=CoverageType.AUTO,
                    combined_single_limit_min=1_000_000,
                ),
                CoverageRequirement(
                    coverage_type=CoverageType.WC,
                    each_accident_min=500_000,
                    disease_policy_min=500_000,
                    disease_each_employee_min=500_000,
                ),
                CoverageRequirement(
                    coverage_type=CoverageType.UMBRELLA,
                    per_occurrence_min=5_000_000,
                    aggregate_min=5_000_000,
                ),
            ],
            require_additional_insured=True,
            require_primary_noncontributory=True,
            require_waiver_subrogation=True,
            check_policy_dates=True,
            certificate_holder_must_include="Your Company LLC",
        )

    with open(profile_path) as f:
        data = json.load(f)

    # Convert coverage_requirements from dict to proper objects
    coverage_reqs = []
    for req in data.get("coverage_requirements", []):
        coverage_reqs.append(CoverageRequirement(
            coverage_type=CoverageType(req["coverage_type"]),
            required=req.get("required", True),
            per_occurrence_min=req.get("per_occurrence_min"),
            aggregate_min=req.get("aggregate_min"),
            combined_single_limit_min=req.get("combined_single_limit_min"),
            each_accident_min=req.get("each_accident_min"),
            disease_policy_min=req.get("disease_policy_min"),
            disease_each_employee_min=req.get("disease_each_employee_min"),
        ))

    return RequirementsProfile(
        profile_name=data.get("profile_name", "Default"),
        entity_name=data["entity_name"],
        entity_address=data.get("entity_address"),
        coverage_requirements=coverage_reqs,
        require_additional_insured=data.get("require_additional_insured", True),
        require_primary_noncontributory=data.get("require_primary_noncontributory", True),
        require_waiver_subrogation=data.get("require_waiver_subrogation", True),
        check_policy_dates=data.get("check_policy_dates", True),
        min_carrier_rating=data.get("min_carrier_rating"),
        certificate_holder_must_include=data.get("certificate_holder_must_include"),
    )


def get_available_profiles() -> list[str]:
    """Get list of available profile names."""
    profiles = ["default"]
    if CONFIG_DIR.exists():
        for f in CONFIG_DIR.glob("*_profile.json"):
            name = f.stem.replace("_profile", "")
            if name not in profiles:
                profiles.append(name)
    return profiles


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Render the home page with upload form."""
    profiles = get_available_profiles()
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "profiles": profiles}
    )


@app.post("/check", response_class=HTMLResponse)
async def check_coi(
    request: Request,
    file: UploadFile = File(...),
    profile: str = Form("default")
):
    """
    Process uploaded COI PDF and return compliance results.

    The PDF is processed in memory and not stored permanently.
    """
    # Validate file type
    if not file.filename.lower().endswith(".pdf"):
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "error": "Please upload a PDF file."},
            status_code=400
        )

    try:
        # Read PDF bytes
        pdf_bytes = await file.read()

        # Extract data from PDF
        extracted = extract_coi(pdf_bytes)

        # Load requirements profile
        requirements = load_requirements_profile(profile)

        # Run compliance check
        result = check_compliance(extracted, requirements)

        # Store result for PDF download (with simple ID)
        result_id = str(hash(pdf_bytes))[:16]
        _recent_results[result_id] = result

        # Render results
        return templates.TemplateResponse(
            "results.html",
            {
                "request": request,
                "result": result,
                "result_id": result_id,
                "Verdict": Verdict,
            }
        )

    except Exception as e:
        return templates.TemplateResponse(
            "error.html",
            {"request": request, "error": f"Error processing PDF: {str(e)}"},
            status_code=500
        )


@app.get("/download/{result_id}")
async def download_report(result_id: str):
    """Download PDF report for a compliance check result."""
    if result_id not in _recent_results:
        raise HTTPException(status_code=404, detail="Result not found. Please run the check again.")

    result = _recent_results[result_id]
    pdf_bytes = generate_report(result)

    # Return as downloadable PDF
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=coi_compliance_report_{result_id}.pdf"
        }
    )


@app.get("/api/profiles")
async def list_profiles():
    """API endpoint to list available profiles."""
    return {"profiles": get_available_profiles()}


@app.get("/api/profile/{name}")
async def get_profile(name: str):
    """API endpoint to get a profile's details."""
    try:
        profile = load_requirements_profile(name)
        return profile.model_dump()
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


# Health check endpoint
@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "version": "1.0.0"}
