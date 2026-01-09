# Capital Addition Tool - User Guide

## Overview

The Capital Addition Tool helps validate capital asset transactions by matching General Ledger (GL) entries with supporting invoices. This guide will walk you through each step of the process.

---

## Table of Contents

1. [Getting Started](#getting-started)
2. [Step 1: Upload GL File](#step-1-upload-gl-file)
3. [Step 2: Assign GL Codes](#step-2-assign-gl-codes)
4. [Step 3: Filter & Review Transactions](#step-3-filter--review-transactions)
5. [Step 4: Upload Invoices](#step-4-upload-invoices)
6. [Step 5: Validate Assets](#step-5-validate-assets)
7. [Step 6: Final Output](#step-6-final-output)
8. [Understanding Validation Results](#understanding-validation-results)
9. [Troubleshooting](#troubleshooting)

---

## Getting Started

### Accessing the Tool

1. Open your web browser
2. Navigate to: `http://127.0.0.1:8588`
3. You will see the Dashboard/Home page

### Workflow Overview

```
Upload GL File → Filter Transactions → Upload Invoices → Validate → Export Results
```

---

## Step 1: Upload GL File

### Purpose
Upload your General Ledger file containing all transactions to be analyzed.

### Supported File Formats
- Excel (.xlsx, .xls)
- CSV (.csv)

### How to Upload

1. Click **"Upload GL"** in the left sidebar
2. Click **"Choose File"** or drag and drop your GL file
3. Click **"Upload"**
4. Wait for the file to be processed

### What Happens After Upload

The system automatically:
- Detects column headers (Date, Vendor, Amount, GL Code, etc.)
- Extracts all transactions from the file
- Shows you a summary of transactions found

### Tips

- Ensure your GL file has clear column headers
- The system can detect columns named: Date, Vendor, Name, Amount, Debit, Credit, GL Code, Description, etc.
- If columns are not detected correctly, you'll be directed to manual column mapping

---

## Step 2: Assign GL Codes

### Purpose
Review and assign GL codes to transactions that may be missing them.

### When This Step Appears

This step appears only if some transactions are missing GL codes.

### How to Assign GL Codes

1. Review transactions without GL codes
2. Select appropriate GL code from the dropdown
3. The system may suggest GL codes based on transaction description
4. Click **"Save & Continue"**

---

## Step 3: Filter & Review Transactions

### Purpose
Filter transactions to focus only on potential capital assets. This is a **critical step** that determines which transactions will be validated.

### Filter Options

| Filter | Description | Example |
|--------|-------------|---------|
| **Minimum Amount** | Only include transactions above this amount | $5,000 |
| **GL Code Range** | Filter by specific GL codes | 5000-5999 |
| **Date Range** | Filter by transaction date | 01/01/2024 - 12/31/2024 |
| **Vendor** | Search by vendor name | "Spokane" |

### Important: Understanding GL Codes

GL codes determine which transactions are included for validation:

| GL Code Range | Typical Category |
|---------------|------------------|
| 1000-1999 | Cash/Bank Accounts |
| 2000-2999 | Accounts Payable |
| 5000-5999 | Capital Assets |
| 6000-6999 | Equipment |

**Note:** If your invoices match transactions with GL codes that are filtered out, they will NOT appear in validation results.

### How to Filter

1. Set your **Minimum Amount** (e.g., $5,000 for capital assets)
2. Select **GL Codes** to include:
   - Enter GL code range (e.g., 5000-5999)
   - Or select specific GL codes from the list
3. Click **"Preview"** to see filtered results
4. Review the count of filtered transactions
5. Click **"Apply Filter"** when satisfied

### Example

If you have invoices for:
- Spokane Comfort Systems: $7,577.50 (GL Code: 1002)
- Architects West: $32,316.64 (GL Code: 6008)

Your filter must include GL codes **1002** and **6008** to validate these invoices.

---

## Step 4: Upload Invoices

### Purpose
Upload invoice documents that will be matched against GL transactions.

### Supported File Formats
- PDF (.pdf)
- Images (.jpg, .png)

### How to Upload

1. Click **"Upload Invoices"** in the sidebar
2. Click **"Choose Files"** or drag and drop invoice files
3. Select multiple files at once if needed
4. Click **"Upload"**

### What the System Extracts

From each invoice, the system attempts to extract:
- **Vendor Name**
- **Invoice Amount**
- **Invoice Date**
- **Invoice Number**

### Tips for Best Results

- Use clear, high-quality PDF files
- Ensure invoice amount is clearly visible
- Include vendor name on the invoice
- Name files descriptively (e.g., "Architects_West_32316.64.pdf")

---

## Step 5: Validate Assets

### Purpose
Match uploaded invoices with filtered GL transactions to validate capital assets.

### How Validation Works

The system compares each invoice against filtered transactions using:

1. **Vendor Name Match** - Does the vendor name match?
2. **Amount Match** - Does the invoice amount match the transaction amount?
3. **Date Proximity** - Is the invoice date close to the transaction date?

### Validation Statuses

| Status | Meaning | Color |
|--------|---------|-------|
| **VALIDATED** | Invoice matched to transaction | Green |
| **PARTIAL** | Partial match found | Yellow |
| **UNVALIDATED** | No matching invoice found | Red |

### Understanding the Results Screen

```
+------------------+------------------+------------------+------------------+
|  310             |  2               |  0               |  308             |
|  Total           |  Validated       |  Partial         |  Unvalidated     |
|  Transactions    |                  |  Match           |                  |
+------------------+------------------+------------------+------------------+
```

- **Total Transactions**: Number of filtered transactions being validated
- **Validated**: Transactions with matching invoices
- **Partial Match**: Transactions with partial evidence
- **Unvalidated**: Transactions without matching invoices

### Manual Actions

You can manually:
- **Approve** a transaction
- **Reject** a transaction
- **Link an invoice** to a transaction manually
- **Add reviewer comments**

### Filtering Results

Use the filter buttons to view:
- All transactions
- Only Validated
- Only Unvalidated

---

## Step 6: Final Output

### Purpose
Review validated capital assets and export results.

### Available Exports

| Export Type | Description |
|-------------|-------------|
| **Review Excel** | All validation results for review |
| **Capital Assets Excel** | Only validated/approved assets |
| **Summary Report** | Executive summary of validation |

### How to Export

1. Review the capital assets list
2. Click the export button for your desired format
3. File will download automatically

---

## Understanding Validation Results

### Why Some Invoices Don't Match

| Reason | Solution |
|--------|----------|
| Transaction filtered out by GL code | Go back to Step 3 and include the GL code |
| Transaction filtered out by amount | Lower the minimum amount filter |
| Vendor name doesn't match | System uses fuzzy matching, but very different names may not match |
| Amount doesn't match | Invoice amount must be close to transaction amount |

### Match Confidence Score

The system calculates a confidence score (0-100):

| Score | Meaning |
|-------|---------|
| 80-100 | High confidence match |
| 50-79 | Moderate confidence |
| Below 50 | Low confidence |

### Example Scenario

**Scenario**: You upload 5 invoices but only 2 show as validated.

**Possible Reasons**:
1. The other 3 invoices match transactions with GL codes not in your filter
2. The transaction amounts don't match invoice amounts
3. The vendor names are too different

**Solution**:
1. Check which GL codes your unmatched invoices should match
2. Go back to Step 3 and adjust your filter to include those GL codes
3. Re-run validation

---

## Troubleshooting

### Common Issues

#### "No transactions found in file"
- Check if your GL file has data
- Ensure column headers are in the first row
- Try the manual column mapping option

#### "Only X validated when expecting more"
- Check your filter settings in Step 3
- Verify the GL codes for your expected matches
- Ensure invoice amounts match transaction amounts

#### "Invoice not matching expected transaction"
- Verify vendor name spelling matches
- Check if amounts match exactly
- Ensure the transaction is in your filtered list

### Getting Help

If you encounter issues:
1. Check the filter settings in Step 3
2. Verify your GL codes are included
3. Ensure invoice amounts match transaction amounts
4. Contact IT support if issues persist

---

## Quick Reference Card

### Workflow Checklist

- [ ] Upload GL file (Excel/CSV)
- [ ] Review/assign GL codes if needed
- [ ] Set filters (Amount, GL Codes, Date)
- [ ] **Verify filter includes relevant GL codes**
- [ ] Upload invoice PDFs
- [ ] Review validation results
- [ ] Approve/reject transactions
- [ ] Export final report

### Key Points to Remember

1. **Filtering is Critical**: Only filtered transactions are validated
2. **GL Codes Matter**: Include all relevant GL codes in your filter
3. **Amount Matching**: Invoice amounts should closely match transaction amounts
4. **Vendor Names**: System uses fuzzy matching but names should be similar

---

## Contact & Support

For technical support or questions:
- Email: [IT Support Email]
- Phone: [Support Phone Number]

---

*Capital Addition Tool - Harshwal Consulting Services*
