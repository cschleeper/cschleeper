# COI Compliance Checker

A web-based tool that checks vendor Certificates of Insurance (COIs) against configurable requirements profiles and outputs clear PASS/FAIL reports with fix request emails.

## Features

- **PDF Upload & Extraction**: Upload COI PDFs and automatically extract key fields
- **Text + OCR Support**: Uses text extraction first, falls back to OCR (Tesseract) for scanned documents
- **Compliance Rules Engine**: Configurable checks for:
  - Coverage limits (GL, Auto, WC, Umbrella, Professional/E&O)
  - Required endorsements (Additional Insured, Primary & Noncontributory, Waiver of Subrogation)
  - Policy effective/expiration dates
  - Certificate holder verification
- **Traffic Light Verdict**: Clear GREEN/YELLOW/RED compliance status
- **Fix Email Generation**: Pre-written email requesting corrections from vendor/agent
- **PDF Report Download**: Downloadable compliance report
- **No External Paid APIs**: Works entirely offline with open source libraries

## Tech Stack

- **Backend**: Python FastAPI
- **Frontend**: Jinja2 templates + HTMX + Tailwind CSS (via CDN)
- **PDF Extraction**: PyMuPDF (fitz), pdfplumber, pytesseract (OCR)
- **PDF Generation**: ReportLab

## Quick Start

### Prerequisites

- Python 3.10+
- Tesseract OCR (optional, for scanned PDFs)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd coi-checker

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# (Optional) Install Tesseract for OCR support
# macOS: brew install tesseract
# Ubuntu: sudo apt-get install tesseract-ocr
# Windows: Download from https://github.com/UB-Mannheim/tesseract/wiki
```

### Running the Application

```bash
# Start the development server
python run.py

# Or with auto-reload for development
python run.py --reload

# Access at http://127.0.0.1:8000
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=app
```

## Configuration

### Requirements Profile

Edit `config/default_profile.json` to customize your requirements:

```json
{
  "profile_name": "My Company Requirements",
  "entity_name": "YOUR COMPANY NAME LLC",
  "entity_address": "123 Main Street, City, ST 12345",

  "coverage_requirements": [
    {
      "coverage_type": "general_liability",
      "required": true,
      "per_occurrence_min": 1000000,
      "aggregate_min": 2000000
    },
    {
      "coverage_type": "auto_liability",
      "required": true,
      "combined_single_limit_min": 1000000
    },
    {
      "coverage_type": "workers_compensation",
      "required": true,
      "each_accident_min": 500000,
      "disease_policy_min": 500000,
      "disease_each_employee_min": 500000
    },
    {
      "coverage_type": "umbrella_excess",
      "required": true,
      "per_occurrence_min": 5000000,
      "aggregate_min": 5000000
    }
  ],

  "require_additional_insured": true,
  "require_primary_noncontributory": true,
  "require_waiver_subrogation": true,
  "check_policy_dates": true,
  "certificate_holder_must_include": "YOUR COMPANY NAME LLC"
}
```

### Coverage Types

- `general_liability` - Commercial General Liability
- `auto_liability` - Automobile Liability
- `workers_compensation` - Workers Compensation
- `umbrella_excess` - Umbrella/Excess Liability
- `professional_eo` - Professional Liability / E&O (optional)

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Home page with upload form |
| `/check` | POST | Upload COI and get compliance results |
| `/download/{id}` | GET | Download PDF compliance report |
| `/api/profiles` | GET | List available profiles |
| `/api/profile/{name}` | GET | Get profile details |
| `/health` | GET | Health check |

## Project Structure

```
coi-checker/
├── app/
│   ├── __init__.py
│   ├── main.py           # FastAPI application
│   ├── models.py         # Pydantic data models
│   ├── extractor.py      # PDF text extraction
│   ├── compliance.py     # Compliance rules engine
│   ├── report.py         # PDF report generation
│   └── templates/        # Jinja2 HTML templates
├── config/
│   └── default_profile.json  # Requirements profile
├── tests/
│   ├── test_compliance.py    # Compliance engine tests
│   ├── test_extractor.py     # Extractor tests
│   └── fixtures/             # Test data
├── requirements.txt
├── run.py                # Application entry point
└── README.md
```

## Known Limitations

1. **Endorsement Verification**: The tool detects endorsement *indicators* in the COI text (e.g., "Additional Insured", "CG 20 10") but cannot verify actual policy endorsements. Always request copies of endorsement forms.

2. **OCR Quality**: OCR extraction depends on scan quality. Low-resolution or skewed scans may produce unreliable results.

3. **ACORD Form Variations**: While designed for ACORD 25 certificates, variations in layout may affect extraction accuracy.

4. **No Authentication**: This MVP does not include user authentication. Suitable for single-tenant/internal use.

## Future Improvements (v2)

- [ ] Multi-tenant support with user authentication
- [ ] Email ingestion (auto-process COIs from inbox)
- [ ] Vendor portal for self-submission
- [ ] Integration with insurance verification services
- [ ] Carrier rating verification (A.M. Best API)
- [ ] Batch processing for multiple COIs
- [ ] Audit trail and compliance history
- [ ] Custom endorsement form templates
- [ ] API webhooks for automation

## Privacy

- PDFs are processed in memory and are not stored after processing
- No external API calls are made (all processing is local)
- Results are stored temporarily in-memory for report download

## License

MIT License - See LICENSE file for details.
