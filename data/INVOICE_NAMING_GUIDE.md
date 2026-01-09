# Invoice Filename Convention Guide

## Best Practices for Naming Invoice Files

For optimal automatic extraction, follow this naming convention:

```
[Vendor Name] ([Date]) [Invoice#] $[Amount].pdf
```

---

## Recommended Format Examples

### Format 1: Standard (Best)
```
Randell Richardson Heating & AC (02-24-25) 6034 $9,200.00.pdf
Taylor's HVAC Inc. (02-21-25) 04605 $6,500.00.pdf
Awe Home Repair & Construction (02-08-25) $47,880.00.pdf
```

### Format 2: With Description
```
BRK Management LLC (03-24-25) $9,435.00_Paper Checks.pdf
Randell Richardson Heating & AC (05-01-25) 6110-220 Tomahawk Meadows Road $9,750.00.pdf
```

### Format 3: Simple
```
Belson Outdoors LLC (01-28-25) $62,287.12.pdf
Infranet Technologies Group, Inc. (04-07-25) $7,934.24.pdf
```

---

## Component Breakdown

| Component | Format | Example | Required? |
|-----------|--------|---------|-----------|
| **Vendor Name** | Full name | `Randell Richardson Heating & AC` | YES |
| **Date** | (MM-DD-YY) or (MM-DD-YYYY) | `(02-24-25)` or `(02-24-2025)` | YES |
| **Invoice Number** | Any format | `6034`, `INV-123`, `04605` | Optional |
| **Amount** | $XX,XXX.XX | `$9,200.00` or `$9200` | YES |
| **Suffix** | Description | `_Paper Checks`, `_Scan` | Optional |
| **Extension** | .pdf | `.pdf` | YES |

---

## Date Format Options (All Supported)

| Format | Example | Notes |
|--------|---------|-------|
| MM-DD-YY | `(02-24-25)` | Preferred - Short |
| MM-DD-YYYY | `(02-24-2025)` | Clear year |
| YYYY-MM-DD | `(2025-02-24)` | ISO format |
| MM/DD/YY | `(02/24/25)` | Slash separator |

---

## Amount Format Options (All Supported)

| Format | Example | Notes |
|--------|---------|-------|
| $XX,XXX.XX | `$9,200.00` | Best - Full format |
| $XXXXX.XX | `$9200.00` | No comma |
| $XXXXX | `$9200` | No decimals |

---

## What to AVOID

| Bad Practice | Why | Good Alternative |
|--------------|-----|------------------|
| `Invoice123.pdf` | No vendor/amount | `Vendor Name (01-01-25) $1000.pdf` |
| `scan001.pdf` | No information | Include all details |
| `IMG_20250124.pdf` | Phone camera name | Rename with details |
| `document.pdf` | Generic name | Use vendor + amount |
| Special characters: `< > : " / \ | ? *` | File system issues | Use `&` `-` `_` only |

---

## Extraction Priority

The system extracts data in this order:

1. **Filename** (Most Reliable) - Vendor, Amount, Date from filename
2. **PDF Text** (Backup) - OCR extraction from document content

**Tip**: A well-named file ensures 100% accurate extraction even if PDF content is unclear.

---

## Quick Checklist

Before uploading, verify your invoice filename has:

- [ ] Vendor name (full legal name preferred)
- [ ] Date in parentheses: `(MM-DD-YY)`
- [ ] Amount with dollar sign: `$X,XXX.XX`
- [ ] `.pdf` extension
- [ ] No special characters except `& - _ ( ) $ , .`

---

## Examples from Your System

Based on your uploaded invoices, these formats work well:

```
Awe Home Repair & Construction (02-08-25) $47880.pdf
BRK Management LLC (03-24-25) $9435.00_Paper Checks.pdf
Infranet Technologies Group, Inc (12-17-2024) 43658 $5,147.20.pdf
Randell Richardson Heating & AC (02-24-25) 6034 $9,200.00_Paper Checks.pdf
Roofs R US Construction (02-04-25) 107-Anthony Silver $6641.90.pdf
Taylor's HVAC Inc. (02-21-25) 04605 $ 6,500.00_Paper Checks.pdf
```

---

## Vendor Name Tips

| Scenario | Recommendation |
|----------|----------------|
| LLC/Inc suffix | Include it: `BRK Management LLC` |
| Apostrophes | Keep them: `Taylor's HVAC` |
| Ampersand | Use `&`: `Heating & AC` |
| Long names | Abbreviate carefully: `Infranet Tech` still works |

---

*Last Updated: January 2026*
*Capital Addition Tool - Harshwal Consulting Services*
