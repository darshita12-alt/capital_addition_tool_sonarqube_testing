# Capital Addition Tool

**Automated Capital Asset Detection & Validation System**

By **Harshwal Consulting Services**

---

## Overview

The Capital Addition Tool automates the identification and validation of capital assets from General Ledger transactions against supporting invoices. Built for government and non-profit clients requiring audit compliance with GAAP, GASB, and 2 CFR 200.313.

### Key Capabilities

- **GL File Parsing**: Auto-detects columns from Excel/CSV exports
- **Smart Filtering**: AI-suggested GL code selection based on capital keywords
- **Invoice Processing**: Extracts vendor, amount, date from PDFs (text + OCR)
- **Intelligent Matching**: Fuzzy vendor matching with learned aliases
- **Confidence Scoring**: 100-point validation system
- **Audit-Ready Export**: Excel reports with full documentation

---

## Features

| Feature | Description |
|---------|-------------|
| **96%+ Accuracy** | Intelligent matching with fuzzy logic and vendor aliases |
| **Fast Processing** | Validates hundreds of transactions in seconds |
| **Rule-Based** | Auditable, consistent, predictable results |
| **No External APIs** | All processing done locally - data never leaves your system |
| **Multi-Format Support** | Excel, CSV, PDF, PNG, JPG |
| **Compliance Ready** | GAAP, GASB, 2 CFR 200.313 ($5,000 threshold) |

---

## Quick Start

### Prerequisites

- Python 3.10+
- pip (Python package manager)

### Installation

```bash
# Clone the repository
git clone https://github.com/harshwaladvisory/Capital-Addition-Tool.git
cd Capital-Addition-Tool

# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py
```

### Access the Tool

Open your browser: **http://localhost:8588**

---

## Workflow

### Step 1: Upload GL File
Upload your General Ledger export (Excel or CSV). The system auto-detects columns.

### Step 2: Filter & Review
- Select GL codes for capital assets (5xxx range)
- Set minimum amount threshold ($5,000 default)
- Use AI-suggested GL codes or manual selection

### Step 3: Upload Invoices
Upload supporting invoice PDFs. Name files with vendor, date, and amount for best results:
```
Vendor Name (MM-DD-YY) $Amount.pdf
```

### Step 4: Validate Assets
System matches invoices to transactions and shows confidence scores:
- **VALIDATED** (55%+): Invoice matched successfully
- **UNVALIDATED**: Needs manual review or missing invoice

### Step 5: Export Reports
Download audit-ready Excel reports or ZIP bundle with all documentation.

---

## Validation Scoring

### Scoring Breakdown (100 points max)

| Component | Points | Description |
|-----------|--------|-------------|
| Amount Match | 40 | Dollar amount within 10% tolerance |
| Vendor Match | 25 | Fuzzy matching + learned aliases |
| Date Match | 20 | Within 45-day window |
| Description | 10 | Keyword matching |
| Invoice # | 5 | Reference number match |

### Status Thresholds

| Score | Status | Meaning |
|-------|--------|---------|
| 55-100 | VALIDATED | Invoice matched with confidence |
| 40-54 | PARTIAL | Needs review |
| 0-39 | UNVALIDATED | Missing or mismatched invoice |

---

## Configuration

### Capital Keywords
GL codes with these keywords are auto-suggested as capital assets:
- software, hardware, hvac, equipment, building
- construction, renovation, vehicle, computer
- [72 keywords total - customizable]

### Exclude Keywords
GL codes with these keywords are excluded:
- maintenance, repair, service, subscription
- rental, lease, utilities, salaries
- [46 keywords total - customizable]

### Vendor Aliases
System learns vendor name variations for better matching:
```
"randell richardson heating & ac" →
  ["richardson heating", "randell richardson hvac"]
```

---

## Project Structure

```
Capital-Addition-Tool/
├── app.py                      # Main Flask application
├── modules/
│   ├── gl_parser.py            # GL file parsing
│   ├── invoice_processor.py    # PDF data extraction
│   ├── validator.py            # Matching & scoring
│   ├── asset_detector.py       # Capital asset detection
│   └── export_handler.py       # Excel/ZIP export
├── data/
│   ├── gl_codes.json           # GL code definitions
│   ├── capital_keywords.json   # Detection keywords
│   └── learned_vendor_aliases.json
├── templates/                  # HTML templates
├── docs/                       # Documentation
│   ├── TECHNICAL_DOCUMENTATION.md
│   └── USER_GUIDE.md
└── uploads/                    # Session files
```

---

## Documentation

| Document | Description |
|----------|-------------|
| [User Guide](docs/USER_GUIDE.md) | Step-by-step usage instructions |
| [Technical Docs](docs/TECHNICAL_DOCUMENTATION.md) | Architecture & API reference |
| [Invoice Naming Guide](data/INVOICE_NAMING_GUIDE.md) | Best practices for invoice files |

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/gl-codes` | Get all GL codes |
| POST | `/api/gl-codes` | Create GL code |
| GET | `/api/capital-keywords` | Get keywords |
| POST | `/api/capital-keywords` | Add keyword |
| POST | `/api/link-invoice` | Manual invoice link |
| GET | `/export/all` | Download ZIP bundle |

---

## System Requirements

| Requirement | Minimum | Recommended |
|-------------|---------|-------------|
| Python | 3.10 | 3.13+ |
| RAM | 4 GB | 8 GB |
| Storage | 500 MB | 1 GB |

### Python Packages

```
flask>=2.0.0
pandas>=1.3.0
openpyxl>=3.0.0
pdfplumber>=0.7.0
fuzzywuzzy>=0.18.0
python-Levenshtein>=0.12.0
Pillow>=8.0.0
pytesseract>=0.3.0
```

---

## Troubleshooting

### Common Issues

**Invoice not matching?**
- Check vendor name matches GL
- Verify amount is within 10%
- Ensure date within 45 days
- Add vendor alias if needed

**GL file not parsing?**
- Check file is Excel (.xlsx) or CSV
- Ensure header row exists
- Verify column names

**Small transactions appearing?**
- Aggregation was grouping them
- Set `enable_aggregation = False` in app.py

---

## Security

- All processing done locally
- No data sent to external servers
- Session-based file isolation
- Audit logging for compliance

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 2.0.0 | Jan 2026 | Enhanced keywords, vendor aliases, documentation |
| 1.3.0 | Dec 2024 | Invoice date normalization, UI improvements |
| 1.2.0 | Dec 2024 | OCR support, multi-invoice matching |
| 1.0.0 | Dec 2024 | Initial release |

---

## Support

For support:
- **GitHub Issues**: [Create Issue](https://github.com/harshwaladvisory/Capital-Addition-Tool/issues)
- **Email**: support@harshwalconsulting.com

---

## License

Proprietary software owned by Harshwal Consulting Services.

---

<p align="center">
  <b>Built by Harshwal Consulting Services</b>
</p>
