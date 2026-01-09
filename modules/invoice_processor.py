"""
Invoice Processor Module - Enhanced Version
Improved PDF parsing and data extraction
Capital Addition Tool - Harshwal Consulting Services
"""

import os
import re

# Configure Tesseract OCR path
try:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r'C:\Users\sanjana.thakur\Desktop\Reconciliation-Tool-\tesseract.exe'
except ImportError:
    pass


def normalize_date_to_standard(date_str, date_type='unknown'):
    """
    Convert various date formats to standard YYYY-MM-DD format.

    Args:
        date_str: The raw date string (e.g., '20251231', '02-08-25', '2025-01-15', 'January 15, 2025')
        date_type: The detected format type ('yyyymmdd', 'yyyy-mm-dd', 'mm-dd-yyyy', 'mm-dd-yy', 'in_parens')

    Returns:
        Formatted date string in YYYY-MM-DD format, or original if parsing fails
    """
    if not date_str:
        return ''

    # Month name mapping
    month_names = {
        'january': '01', 'jan': '01',
        'february': '02', 'feb': '02',
        'march': '03', 'mar': '03',
        'april': '04', 'apr': '04',
        'may': '05',
        'june': '06', 'jun': '06',
        'july': '07', 'jul': '07',
        'august': '08', 'aug': '08',
        'september': '09', 'sep': '09', 'sept': '09',
        'october': '10', 'oct': '10',
        'november': '11', 'nov': '11',
        'december': '12', 'dec': '12'
    }

    try:
        # Remove any parentheses
        clean_date = date_str.strip('()')

        # Handle 8-digit format: YYYYMMDD (e.g., 20251231)
        if date_type == 'yyyymmdd' or (len(clean_date) == 8 and clean_date.isdigit()):
            year = clean_date[:4]
            month = clean_date[4:6]
            day = clean_date[6:8]
            return f"{year}-{month}-{day}"

        # Handle text month formats: "January 15, 2025" or "Jan 15 2025"
        text_month_match = re.match(r'(\w+)\s+(\d{1,2}),?\s+(\d{4})', clean_date, re.IGNORECASE)
        if text_month_match:
            month_name = text_month_match.group(1).lower()
            day = text_month_match.group(2).zfill(2)
            year = text_month_match.group(3)
            if month_name in month_names:
                return f"{year}-{month_names[month_name]}-{day}"

        # Split by common separators
        parts = re.split(r'[-_/]', clean_date)

        if len(parts) == 3:
            # Determine format based on part lengths and values
            p0, p1, p2 = parts

            # YYYY-MM-DD format (e.g., 2025-01-15)
            if len(p0) == 4 and p0.isdigit():
                year, month, day = p0, p1.zfill(2), p2.zfill(2)
                return f"{year}-{month}-{day}"

            # MM-DD-YYYY format (e.g., 01-15-2025)
            if len(p2) == 4 and p2.isdigit():
                month, day, year = p0.zfill(2), p1.zfill(2), p2
                return f"{year}-{month}-{day}"

            # MM-DD-YY format (e.g., 01-15-25 or 02-08-25)
            if len(p2) == 2 and p2.isdigit():
                month, day, yy = p0.zfill(2), p1.zfill(2), p2
                # Convert 2-digit year to 4-digit (assume 20xx for years 00-99)
                year = f"20{yy}" if int(yy) <= 99 else f"19{yy}"
                return f"{year}-{month}-{day}"

        # If we can't parse it, return original
        return date_str

    except Exception:
        return date_str


class InvoiceProcessor:
    """Enhanced invoice processor - better PDF parsing and data extraction"""

    def __init__(self):
        self.supported_formats = ['.pdf', '.png', '.jpg', '.jpeg']

        # Common vendor patterns to help identify vendor names
        self.vendor_indicators = [
            'from:', 'bill from:', 'seller:', 'vendor:', 'company:',
            'sold by:', 'supplier:', 'merchant:', 'pay to:'
        ]

        # Amount label patterns (prioritized - total/grand total first)
        self.amount_labels = [
            r'grand\s*total',
            r'total\s*due',
            r'amount\s*due',
            r'balance\s*due',
            r'total\s*amount',
            r'invoice\s*total',
            r'net\s*total',
            r'total',
            r'subtotal',
            r'amount',
        ]

    def extract_data(self, filepath):
        """Extract data from invoice - Enhanced"""
        filename = os.path.basename(filepath)

        result = {
            'filename': filename,
            'filepath': filepath,
            'vendor': '',
            'amount': 0,
            'total': 0,
            'date': '',
            'invoice_date': '',
            'invoice_number': '',
            'number': '',
            'description': '',
            'narration': '',
            'line_items': [],
            'raw_text': '',
            'extraction_method': 'filename'
        }

        # Extract from filename first (INSTANT) - MOST RELIABLE for amount
        filename_data = self._extract_from_filename(filename)
        result.update(filename_data)

        # Store filename amount as reference (trusted source)
        filename_amount = filename_data.get('amount', 0)

        # Try PDF text extraction
        if filepath.lower().endswith('.pdf'):
            try:
                extraction_result = self._quick_pdf_extract(filepath)
                # Handle new return format (text, page_count, errors)
                if isinstance(extraction_result, tuple):
                    text, page_count, extraction_errors = extraction_result
                    result['page_count'] = page_count
                    if extraction_errors:
                        result['extraction_warnings'] = extraction_errors
                        result['has_warnings'] = True
                else:
                    text = extraction_result
                    page_count = 1

                if text:
                    result['raw_text'] = text

                    # Detect language - warn if non-English
                    detected_lang = self._detect_language(text)
                    result['detected_language'] = detected_lang
                    if detected_lang and detected_lang != 'en':
                        result['has_warnings'] = True
                        result['language_warning'] = f'Non-English invoice detected ({detected_lang}) - extraction may be less accurate'

                    parsed = self._parse_invoice_text(text)
                else:
                    # No text extracted - corrupted or empty PDF
                    result['extraction_error'] = 'Could not extract text from PDF - file may be corrupted or empty'
                    result['is_corrupted'] = True
                    return result

                # Update vendor only if we found better data AND filename didn't have a good vendor
                # Filename vendor is often more reliable (user-provided)
                filename_vendor = filename_data.get('vendor', '')
                ocr_vendor = parsed.get('vendor', '')

                # If filename has a good vendor (not table headers), keep it
                filename_vendor_valid = filename_vendor and len(filename_vendor) >= 3
                # Skip bad filename vendors (table headers that slipped through)
                bad_vendor_words = ['services', 'qty', 'unit', 'price', 'amount', 'total', 'description']
                if filename_vendor_valid:
                    filename_vendor_lower = filename_vendor.lower()
                    if any(w in filename_vendor_lower for w in bad_vendor_words):
                        filename_vendor_valid = False

                if ocr_vendor:
                    # Clean up OCR vendor - remove newlines and duplicate words
                    ocr_vendor = self._clean_vendor_name(ocr_vendor)
                    ocr_vendor_lower = ocr_vendor.lower()
                    # Skip bad OCR vendors
                    if any(w in ocr_vendor_lower for w in bad_vendor_words):
                        pass  # Don't use bad OCR vendor
                    # Skip garbled OCR text (contains too many unusual characters or patterns)
                    elif self._is_garbled_ocr(ocr_vendor):
                        pass  # Don't use garbled OCR vendor
                    elif not filename_vendor_valid:
                        # No good filename vendor, use OCR
                        result['vendor'] = ocr_vendor
                    elif len(ocr_vendor) > len(filename_vendor) + 10:
                        # OCR found significantly longer (probably more complete) vendor
                        result['vendor'] = ocr_vendor

                # AMOUNT: Prioritize filename amount over OCR (OCR can be unreliable)
                # Only use OCR amount if:
                # 1. No filename amount exists, OR
                # 2. OCR amount is within 20% of filename amount (validates OCR)
                if parsed.get('amount') and parsed['amount'] > 0:
                    ocr_amount = parsed['amount']
                    if filename_amount > 0:
                        # Check if OCR amount is reasonably close to filename amount
                        diff_percent = abs(ocr_amount - filename_amount) / filename_amount * 100
                        if diff_percent <= 20:
                            # OCR validates filename - use filename (more reliable)
                            result['amount'] = filename_amount
                            result['total'] = filename_amount
                            result['amount_source'] = 'filename_validated'
                        else:
                            # OCR differs significantly - trust filename
                            result['amount'] = filename_amount
                            result['total'] = filename_amount
                            result['amount_source'] = 'filename_priority'
                            result['ocr_amount_discrepancy'] = f"OCR: ${ocr_amount:,.2f} vs Filename: ${filename_amount:,.2f}"
                    else:
                        # No filename amount, use OCR
                        result['amount'] = ocr_amount
                        result['total'] = ocr_amount
                        result['amount_source'] = 'ocr'

                if parsed.get('date'):
                    result['date'] = parsed['date']
                    result['invoice_date'] = parsed['date']
                # Invoice number: Prefer filename-based if it looks like a valid invoice number
                # (numeric IDs from filename are usually more reliable than OCR)
                filename_inv = filename_data.get('invoice_number', '')
                ocr_inv = parsed.get('invoice_number', '')
                if ocr_inv:
                    # Use OCR invoice number only if filename didn't have a good one
                    # A "good" filename invoice number is numeric and 4+ digits
                    if not filename_inv or not re.match(r'^\d{4,}$', str(filename_inv)):
                        result['invoice_number'] = ocr_inv
                        result['number'] = ocr_inv
                if parsed.get('description'):
                    result['description'] = parsed['description']
                    result['narration'] = parsed['description']
                if parsed.get('line_items'):
                    result['line_items'] = parsed['line_items']
                result['extraction_method'] = 'pdf_text'
            except Exception as e:
                result['extraction_error'] = str(e)

        return result
    
    def _quick_pdf_extract(self, filepath):
        """Quick PDF text extraction - all pages, with OCR fallback"""
        text = ''
        extraction_errors = []
        page_count = 0

        # Try pdfplumber (fast for text PDFs) - ALL PAGES
        try:
            import pdfplumber
            with pdfplumber.open(filepath) as pdf:
                page_count = len(pdf.pages)
                all_text = []
                for i, page in enumerate(pdf.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text:
                            all_text.append(page_text)
                    except Exception as e:
                        extraction_errors.append(f"Page {i+1}: {str(e)}")
                if all_text and len(' '.join(all_text).strip()) > 50:
                    return ' '.join(all_text), page_count, extraction_errors
        except Exception as e:
            extraction_errors.append(f"pdfplumber error: {str(e)}")

        # Try PyPDF2 as backup - ALL PAGES
        try:
            import PyPDF2
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                page_count = len(reader.pages)
                all_text = []
                for i, page in enumerate(reader.pages):
                    try:
                        page_text = page.extract_text() or ''
                        if page_text:
                            all_text.append(page_text)
                    except Exception as e:
                        extraction_errors.append(f"Page {i+1}: {str(e)}")
                if all_text and len(' '.join(all_text).strip()) > 50:
                    return ' '.join(all_text), page_count, extraction_errors
        except Exception as e:
            extraction_errors.append(f"PyPDF2 error: {str(e)}")

        # If no text extracted, try OCR (for scanned PDFs) - ALL PAGES
        try:
            import pdfplumber
            import pytesseract
            from PIL import Image

            with pdfplumber.open(filepath) as pdf:
                page_count = len(pdf.pages)
                all_text = []
                for i, page in enumerate(pdf.pages):
                    try:
                        # Convert page to image
                        img = page.to_image(resolution=200)
                        pil_image = img.original
                        # Run OCR
                        page_text = pytesseract.image_to_string(pil_image)
                        if page_text:
                            all_text.append(page_text)
                    except Exception as e:
                        extraction_errors.append(f"OCR Page {i+1}: {str(e)}")
                if all_text:
                    return ' '.join(all_text), page_count, extraction_errors
        except Exception as e:
            extraction_errors.append(f"OCR error: {str(e)}")

        # Return what we have (possibly empty)
        return text, page_count, extraction_errors
    
    def _parse_invoice_text(self, text):
        """Parse invoice text - enhanced patterns"""
        result = {
            'vendor': '',
            'amount': 0,
            'date': '',
            'invoice_number': '',
            'description': '',
            'line_items': []
        }

        if not text:
            return result

        text_lower = text.lower()
        lines = text.split('\n')

        # ===== VENDOR EXTRACTION =====
        # Try multiple patterns

        # Pattern 1: After "INVOICE" header at START of document (common format)
        # Only match if INVOICE is in first 200 chars to avoid matching table headers
        first_section = text[:200]
        match = re.search(r'INVOICE\s*\n+([A-Za-z][A-Za-z0-9\s\.,&\-]+?)(?:\n|Invoice|Date|Bill)', first_section, re.IGNORECASE)
        if match:
            vendor_candidate = match.group(1).strip()[:60]
            # Validate it's not a table header
            bad_words = ['services', 'qty', 'quantity', 'unit', 'price', 'amount', 'description', 'item', 'total']
            if not any(w in vendor_candidate.lower() for w in bad_words):
                result['vendor'] = vendor_candidate

        # Pattern 2: "From:" or "Bill From:" label
        if not result['vendor']:
            for indicator in self.vendor_indicators:
                pattern = rf'{indicator}\s*([A-Za-z][A-Za-z0-9\s\.,&\-]+?)(?:\n|$)'
                match = re.search(pattern, text_lower)
                if match:
                    result['vendor'] = match.group(1).strip().title()[:60]
                    break

        # Pattern 2.5: "Vendor Information" section (common in POs)
        if not result['vendor']:
            match = re.search(r'Vendor\s*Information[:\s]*\n*([A-Za-z][A-Za-z0-9\s\.,&\-]+?)(?:\n|\s{3})', text, re.IGNORECASE)
            if match:
                vendor_candidate = match.group(1).strip()
                if len(vendor_candidate) >= 3 and len(vendor_candidate) <= 60:
                    result['vendor'] = vendor_candidate

        # Pattern 2.6: Extract vendor from first line before "JOB", "SERVICE", "ORDER" (e.g., "Spokane Comfort JOB #241355")
        if not result['vendor']:
            first_lines = '\n'.join(lines[:5])
            match = re.search(r'^([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)*)\s+(?:JOB|SERVICE|ORDER|PROJECT|INVOICE)\s*[#:]?\s*', first_lines, re.MULTILINE)
            if match:
                vendor_candidate = match.group(1).strip()
                if len(vendor_candidate) >= 3 and len(vendor_candidate) <= 50:
                    result['vendor'] = vendor_candidate

        # Pattern 3: First line that looks like a company name
        if not result['vendor']:
            # Skip words that indicate this is NOT a vendor name (table headers, invoice terms)
            skip_words = [
                'invoice', 'bill', 'receipt', 'statement', 'date', 'page', 'total',
                'amount', 'qty', 'quantity', 'unit', 'price', 'description', 'item',
                'subtotal', 'tax', 'payment', 'balance', 'due', 'services', 'service',
                'product', 'products', 'terms', 'notes', 'memo', 'remit', 'remittance',
                'ship to', 'bill to', 'sold to', 'address', 'phone', 'fax', 'email',
                'number', 'no.', 'ref', 'reference', 'po', 'order', 'customer', 'account'
            ]
            for line in lines[:15]:  # Check more lines
                line = line.strip()
                if len(line) >= 3 and len(line) <= 50:
                    line_lower = line.lower()
                    words = line_lower.split()

                    # Skip if line contains common table headers or invoice keywords
                    if any(skip in line_lower for skip in skip_words):
                        continue

                    # Skip if any individual word is a skip word (catches "Services qty unit...")
                    if any(w in skip_words for w in words):
                        continue

                    # Skip if too many words (table headers usually have many short words)
                    if len(words) > 5:
                        continue

                    # Check if it looks like a proper company name:
                    # Option A: Multiple capitalized words (e.g., "ABC Company Inc")
                    # Option B: Single word that's mostly uppercase (e.g., "ACME")
                    # Option C: Contains typical company suffixes
                    company_suffixes = ['inc', 'llc', 'ltd', 'corp', 'co', 'company', 'plc', 'pllc']

                    is_company = False
                    # Check for company suffix
                    if any(suf in line_lower for suf in company_suffixes):
                        is_company = True
                    # Check for Title Case (multiple capitalized words)
                    elif re.match(r'^([A-Z][a-z]*\s*)+$', line):
                        is_company = True
                    # Check for UPPERCASE company name
                    elif line.isupper() and len(line) >= 3:
                        is_company = True
                    # Check for mixed case proper noun style
                    elif re.match(r'^[A-Z][A-Za-z\s\.,&\-\']+$', line) and sum(1 for c in line if c.isupper()) >= 2:
                        is_company = True

                    if is_company:
                        result['vendor'] = line
                        break

        # ===== INVOICE NUMBER EXTRACTION =====
        # Enhanced patterns - case insensitive, allows mixed case and shorter numbers
        inv_patterns = [
            r'Invoice\s*(?:#|No\.?|Number|ID)\s*:?\s*([A-Za-z0-9\-_]+)',  # Invoice #123, Invoice No: ABC-123
            r'Inv\s*(?:#|No\.?)\s*:?\s*([A-Za-z0-9\-_]+)',  # Inv #123
            r'Invoice\s*:?\s*([A-Za-z0-9\-_]{3,})',  # Invoice: 123 (min 3 chars)
            r'#\s*([A-Za-z0-9\-_]{3,})',  # #123 (min 3 chars)
            r'Reference\s*:?\s*([A-Za-z0-9\-_]+)',  # Reference: ABC123
            r'PO\s*(?:#|No\.?)\s*:?\s*([A-Za-z0-9\-_]+)',  # PO #123
            r'Order\s*(?:#|No\.?)\s*:?\s*([A-Za-z0-9\-_]+)',  # Order #123
            r'Ref\s*(?:#|No\.?)?\s*:?\s*([A-Za-z0-9\-_]+)',  # Ref: 123
        ]
        # Common words to exclude from invoice number extraction
        inv_skip_words = ['date', 'services', 'service', 'total', 'amount', 'price', 'qty',
                          'unit', 'description', 'item', 'tax', 'subtotal', 'number', 'due']
        for pattern in inv_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                inv_num = match.group(1).strip()
                # Validate it's not just a date, common word, or too short
                if len(inv_num) >= 2:
                    if not re.match(r'^\d{1,2}[\/\-]\d{1,2}', inv_num):
                        if inv_num.lower() not in inv_skip_words:
                            result['invoice_number'] = inv_num
                            break

        # ===== DATE EXTRACTION =====
        # Enhanced date patterns - handles more formats including parenthesized dates
        date_patterns = [
            # Labeled dates first (most reliable)
            r'(?:Invoice\s*)?Date\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',  # Date: 1/8/25, Date: 01-08-2025
            r'(?:Invoice\s*)?Date\s*:?\s*(\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2})',   # Date: 2025-01-08
            r'(?:Invoice\s*)?Date\s*:?\s*(\w+\s+\d{1,2},?\s+\d{4})',           # Date: January 8, 2025
            r'(?:Invoice\s*)?Date\s*:?\s*(\d{1,2}\s+\w+\s+\d{4})',             # Date: 8 January 2025
            r'Dated?\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',              # Dated: 1/8/25
            # Dates in parentheses
            r'\((\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})\)',                         # (01/08/25)
            r'\((\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2})\)',                           # (2025-01-08)
            # Standalone dates (less reliable, try last)
            r'(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})',                               # 01/08/2025
            r'(\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2})',                               # 2025-01-08
            r'(\w{3,9}\s+\d{1,2},?\s+\d{4})',                                   # January 8, 2025
            r'(\d{1,2}\s+\w{3,9}\s+\d{4})',                                     # 8 January 2025
        ]
        for pattern in date_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                # Normalize extracted date to YYYY-MM-DD format
                result['date'] = normalize_date_to_standard(match.group(1).strip())
                break

        # ===== AMOUNT EXTRACTION (Prioritized) =====
        # Try labeled amounts first (Total, Grand Total, etc.)
        found_amount = 0
        for label in self.amount_labels:
            # Enhanced pattern - handles "Total$1234" (no space), "Total: $1,234.00", etc.
            pattern = rf'{label}\s*:?\s*\$?\s*([\d,]+\.?\d*)'
            match = re.search(pattern, text_lower)
            if match:
                try:
                    val = float(match.group(1).replace(',', ''))
                    if val >= 10:  # Minimum $10
                        found_amount = val
                        break
                except:
                    pass

        # If no labeled amount, find all dollar amounts and use logic
        if not found_amount:
            # Find all amounts with $ sign (more reliable)
            # Enhanced pattern - handles "$1234" (no space) and "$ 1,234.00"
            dollar_amounts = re.findall(r'\$\s*([\d,]+(?:\.\d{1,2})?)', text)
            valid_amounts = []
            for amt in dollar_amounts:
                try:
                    val = float(amt.replace(',', ''))
                    if val >= 50:  # Minimum $50 for unlabeled amounts
                        valid_amounts.append(val)
                except:
                    pass

            if valid_amounts:
                # Use the largest amount (usually the total)
                found_amount = max(valid_amounts)

        # If still no amount, try to find large numbers near "amount" or "total" keywords
        if not found_amount:
            # Look for amounts near keywords within 20 characters
            amount_context = re.findall(r'(?:total|amount|due|balance|sum)\D{0,20}([\d,]+(?:\.\d{2})?)', text_lower)
            for amt in amount_context:
                try:
                    val = float(amt.replace(',', ''))
                    if val >= 100 and val > found_amount:
                        found_amount = val
                except:
                    pass

        result['amount'] = found_amount

        # ===== DESCRIPTION/LINE ITEMS EXTRACTION =====
        # Look for line items (product descriptions with amounts)
        line_item_pattern = r'([A-Za-z][A-Za-z0-9\s\-\,\.]+?)\s+\$?\s*([\d,]+\.?\d{2})'
        items = re.findall(line_item_pattern, text)
        valid_items = []
        for desc, amt in items:
            desc = desc.strip()
            if len(desc) >= 5 and len(desc) <= 100:
                # Skip common non-item text
                if not any(skip in desc.lower() for skip in ['total', 'subtotal', 'tax', 'shipping', 'invoice', 'date', 'bill to', 'ship to']):
                    try:
                        amount = float(amt.replace(',', ''))
                        if amount >= 10:
                            valid_items.append({'description': desc, 'amount': amount})
                    except:
                        pass

        if valid_items:
            result['line_items'] = valid_items[:10]  # Limit to 10 items
            # Use first line item as description
            result['description'] = valid_items[0]['description']

        # If no line items, try to extract a general description
        if not result['description']:
            # Look for "Description:", "Item:", "For:" labels
            desc_patterns = [
                r'(?:Description|Item|For|Re|Regarding)\s*:?\s*([A-Za-z][A-Za-z0-9\s\-\,\.]+)',
                r'Memo\s*:?\s*([A-Za-z][A-Za-z0-9\s\-\,\.]+)',
            ]
            for pattern in desc_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    result['description'] = match.group(1).strip()[:100]
                    break

        return result
    
    def _extract_from_filename(self, filename):
        """Extract data from filename - Enhanced patterns with better date/amount separation"""
        result = {
            'vendor': '',
            'amount': 0,
            'date': '',
            'invoice_number': '',
            'description': ''
        }

        # Remove extension
        name = os.path.splitext(filename)[0]

        # ===== STEP 1: EXTRACT DATE FIRST (to exclude from amount detection) =====
        # Date patterns - extract these BEFORE looking for amounts
        found_date = ''
        found_date_type = 'unknown'  # Track the format type for normalization
        date_positions = []  # Track where dates are found to exclude from amount search

        date_patterns = [
            # Dates in parentheses: (02-08-25), (02/08/25), (2025-02-08)
            (r'\((\d{2}[-/]\d{2}[-/]\d{2,4})\)', 'in_parens'),
            (r'\((\d{4}[-/]\d{2}[-/]\d{2})\)', 'in_parens'),
            # Standard date formats
            (r'(\d{4}[-_/]\d{2}[-_/]\d{2})', 'yyyy-mm-dd'),  # 2024-01-15
            (r'(\d{2}[-_/]\d{2}[-_/]\d{4})', 'mm-dd-yyyy'),  # 01-15-2024
            (r'(\d{2}[-_/]\d{2}[-_/]\d{2})', 'mm-dd-yy'),    # 01-15-24
            # 8-digit dates without separators
            (r'(?<!\d)(\d{8})(?!\d)', 'yyyymmdd'),  # 20240115
        ]

        for pattern, date_type in date_patterns:
            date_match = re.search(pattern, name)
            if date_match:
                potential_date = date_match.group(1)

                # Validate it looks like a date (not an amount)
                is_valid_date = False

                if date_type == 'in_parens':
                    # Dates in parentheses are very likely dates
                    is_valid_date = True
                elif date_type == 'yyyymmdd':
                    # 8-digit: check if it looks like YYYYMMDD or MMDDYYYY
                    year_part = potential_date[:4]
                    if year_part.startswith('20') or year_part.startswith('19'):
                        month = int(potential_date[4:6])
                        day = int(potential_date[6:8])
                        if 1 <= month <= 12 and 1 <= day <= 31:
                            is_valid_date = True
                else:
                    # Check if parts look like valid date components
                    parts = re.split(r'[-_/]', potential_date)
                    if len(parts) == 3:
                        try:
                            nums = [int(p) for p in parts]
                            # Check for reasonable date values
                            if date_type == 'yyyy-mm-dd':
                                if 2000 <= nums[0] <= 2099 and 1 <= nums[1] <= 12 and 1 <= nums[2] <= 31:
                                    is_valid_date = True
                            elif date_type == 'mm-dd-yyyy':
                                if 1 <= nums[0] <= 12 and 1 <= nums[1] <= 31 and 2000 <= nums[2] <= 2099:
                                    is_valid_date = True
                            elif date_type == 'mm-dd-yy':
                                if 1 <= nums[0] <= 12 and 1 <= nums[1] <= 31 and 0 <= nums[2] <= 99:
                                    is_valid_date = True
                        except:
                            pass

                if is_valid_date:
                    found_date = potential_date
                    found_date_type = date_type  # Store the format type for normalization
                    # Store the position to exclude from amount search
                    date_positions.append((date_match.start(), date_match.end()))
                    break

        if found_date:
            # Normalize date to standard YYYY-MM-DD format
            result['date'] = normalize_date_to_standard(found_date, found_date_type)

        # ===== STEP 2: EXTRACT CHECK/REFERENCE NUMBERS (to exclude from amounts) =====
        # Check numbers are typically 4-6 digit numbers that appear after dates or vendor names
        check_number = ''
        check_patterns = [
            r'\)\s*(\d{4,6})\s+\$',      # After ) and before $: (02-08-25) 6034 $9200
            r'#\s*(\d{4,8})',             # After #: #123456
            r'Check\s*#?\s*(\d{4,8})',    # Check #123456
            r'Ref\s*#?\s*(\d{4,8})',      # Ref #123456
        ]
        check_positions = []
        for pattern in check_patterns:
            check_match = re.search(pattern, name, re.IGNORECASE)
            if check_match:
                check_number = check_match.group(1)
                check_positions.append((check_match.start(1), check_match.end(1)))
                break

        # ===== STEP 3: EXTRACT AMOUNT (excluding date and check number positions) =====
        # Create a version of the filename with dates and check numbers removed
        name_for_amount = name
        all_exclusions = date_positions + check_positions
        for start, end in sorted(all_exclusions, reverse=True):
            name_for_amount = name_for_amount[:start] + ' ' * (end - start) + name_for_amount[end:]

        # Amount patterns - prioritized (most specific first)
        found_amount = 0
        amount_with_dollar = 0
        amount_without_dollar = 0

        # First priority: Dollar sign amounts (most reliable)
        dollar_patterns = [
            r'\$\s*([\d,]+\.\d{2})',       # $47,880.00 with cents
            r'\$\s*([\d,]+)',              # $47880 without cents
        ]
        for pattern in dollar_patterns:
            matches = re.findall(pattern, name_for_amount)
            for match in matches:
                try:
                    val = float(match.replace(',', ''))
                    if val >= 50 and val < 10000000 and val > amount_with_dollar:
                        amount_with_dollar = val
                except:
                    pass

        # Second priority: Numbers with commas (formatted currency)
        if amount_with_dollar == 0:
            comma_patterns = [
                r'(\d{1,3}(?:,\d{3})+\.\d{2})',   # 47,880.00 format
                r'(\d{1,3}(?:,\d{3})+)',           # 47,880 format
            ]
            for pattern in comma_patterns:
                matches = re.findall(pattern, name_for_amount)
                for match in matches:
                    try:
                        val = float(match.replace(',', ''))
                        if val >= 100 and val < 10000000 and val > amount_without_dollar:
                            amount_without_dollar = val
                    except:
                        pass

        # Third priority: Large numbers at end (less reliable - might be check numbers)
        if amount_with_dollar == 0 and amount_without_dollar == 0:
            # Look for amounts after "Amount" keyword or at end of filename
            amount_keyword_pattern = r'(?:Amount|Total|Sum)[_\s]*(\d{4,}(?:\.\d{2})?)'
            match = re.search(amount_keyword_pattern, name_for_amount, re.IGNORECASE)
            if match:
                try:
                    val = float(match.group(1))
                    if val >= 100 and val < 10000000:
                        amount_without_dollar = val
                except:
                    pass

            # If still no amount, try decimal numbers at end
            if amount_without_dollar == 0:
                decimal_pattern = r'(\d{4,}\.\d{2})\s*(?:_|$)'
                matches = re.findall(decimal_pattern, name_for_amount)
                for match in matches:
                    try:
                        val = float(match)
                        if val >= 100 and val < 10000000:
                            amount_without_dollar = val
                    except:
                        pass

            # Pattern 4: Amount at end after hyphen (e.g., "VendorName-30000.pdf" -> 30000)
            if amount_without_dollar == 0:
                end_amount_pattern = r'[-_](\d{4,})(?:\.\w+)?$'
                match = re.search(end_amount_pattern, name_for_amount)
                if match:
                    try:
                        val = float(match.group(1))
                        if val >= 100 and val < 10000000:
                            amount_without_dollar = val
                    except:
                        pass

            # Pattern 5: Amount with decimal at end (e.g., "VendorName-140.39.pdf" -> 140.39)
            if amount_without_dollar == 0:
                decimal_end_pattern = r'[-_](\d+\.\d{2})(?:\.\w+)?$'
                match = re.search(decimal_end_pattern, name_for_amount)
                if match:
                    try:
                        val = float(match.group(1))
                        if val >= 10 and val < 10000000:
                            amount_without_dollar = val
                    except:
                        pass

        # Use dollar amount if found, otherwise use non-dollar amount
        found_amount = amount_with_dollar if amount_with_dollar > 0 else amount_without_dollar

        if found_amount > 0:
            result['amount'] = found_amount

        # Try to extract invoice number from filename
        # Pattern 1: INV or # prefix
        inv_match = re.search(r'(?:INV|#)[-_]?([A-Z0-9\-]+)', name, re.IGNORECASE)
        if inv_match:
            result['invoice_number'] = inv_match.group(1)

        # Pattern 2: Filename starts with numeric invoice number (e.g., "241355_20260108...")
        if not result['invoice_number']:
            # Match: "241355_..." or "INV-241355_..." at start
            inv_start_match = re.match(r'^(\d{4,8})(?:_|\s)', name)
            if inv_start_match:
                result['invoice_number'] = inv_start_match.group(1)

        # Pattern 3: Invoice number after vendor name (e.g., "Vendor_Name_INV123_...")
        if not result['invoice_number']:
            inv_mid_match = re.search(r'[_\s](\d{5,8})[_\s]', name)
            if inv_mid_match:
                result['invoice_number'] = inv_mid_match.group(1)

        # Vendor extraction - get everything before the date/amount pattern
        # Examples:
        # "Awe Home Repair & Construction (02-08-25) $47880" -> "Awe Home Repair & Construction"
        # "BRK Management LLC (03-24-25) $9435.00_Paper Checks" -> "BRK Management LLC"
        # "Randell Richardson Heating & AC (02-24-25) 6034 $9,200.00" -> "Randell Richardson Heating & AC"
        # "PNC_Grainger_$12500.00" -> "PNC Grainger"

        # Try to extract vendor name (everything before date pattern or dollar amount)
        # Enhanced patterns for common invoice naming conventions
        vendor_patterns = [
            # Pattern 1: Before parentheses containing date: "Vendor Name (02-08-25)"
            r'^([A-Za-z][A-Za-z0-9\s&\'\-\.,]+?)(?:\s*\()',
            # Pattern 2: Before standalone dollar sign: "Vendor Name $1234"
            r'^([A-Za-z][A-Za-z0-9\s&\'\-\.,]+?)(?:\s+\$)',
            # Pattern 3: Before YYYY-MM-DD date: "Vendor Name 2024-01-15"
            r'^([A-Za-z][A-Za-z0-9\s&\'\-\.,]+?)\s+\d{4}[-_/]\d{2}[-_/]\d{2}',
            # Pattern 4: Before MM-DD-YY date: "Vendor Name 01-15-24"
            r'^([A-Za-z][A-Za-z0-9\s&\'\-\.,]+?)\s+\d{2}[-_/]\d{2}[-_/]\d{2,4}',
            # Pattern 5: Underscore-separated with $: "PNC_Grainger_$12500"
            r'^([A-Za-z][A-Za-z0-9_&\'\-\.,]+?)_\$',
            # Pattern 6: Before common suffixes: "Vendor_Paper Checks"
            r'^([A-Za-z][A-Za-z0-9\s&\'\-\.,]+?)_(?=Paper|Check|Invoice|Scan|Total|Amount)',
            # Pattern 7: Underscore-separated vendor names (convert _ to space): "ABC_Company_123"
            r'^([A-Za-z][A-Za-z0-9_]+?)(?:_\d|_\(|\s*\$)',
            # Pattern 8: Space separated before numeric sequence: "ABC Company 123456"
            r'^([A-Za-z][A-Za-z\s&\'\-\.,]+?)(?:\s+\d{5,})',
            # Pattern 9: Before INV or # prefix: "Vendor Name INV-123"
            r'^([A-Za-z][A-Za-z0-9\s&\'\-\.,]+?)(?:\s+(?:INV|#))',
            # Pattern 10: Greedy match - everything before first digit sequence of 4+ chars
            r'^([A-Za-z][A-Za-z\s&\'\-\.,]+?)(?:\s+\d{4})',
            # Pattern 11: Vendor with company suffix before amount: "Architects West, INC 32316.64"
            r'^([A-Za-z][A-Za-z\s&\'\-\.,]+\s+(?:INC|LLC|LTD|CORP|CO))\s+\d',
        ]

        for pattern in vendor_patterns:
            vendor_match = re.search(pattern, name)
            if vendor_match:
                vendor = vendor_match.group(1).strip()
                # Clean up vendor name - replace underscores with spaces
                vendor = vendor.replace('_', ' ')
                vendor = re.sub(r'[-]+$', '', vendor).strip()
                # Remove any trailing dates that might have been captured
                vendor = re.sub(r'\s+\d{4}[-_/]\d{2}[-_/]\d{2}\s*$', '', vendor).strip()
                vendor = re.sub(r'\s+\d{2}[-_/]\d{2}[-_/]\d{2,4}\s*$', '', vendor).strip()
                vendor = re.sub(r'\s+INV[-_]?\d+\s*$', '', vendor, flags=re.IGNORECASE).strip()
                # Remove trailing numbers (check numbers, etc.)
                vendor = re.sub(r'\s+\d{4,8}\s*$', '', vendor).strip()
                if len(vendor) >= 3:
                    result['vendor'] = vendor
                    break

        # Fallback: traditional word-based extraction
        if not result['vendor']:
            # Remove numbers, dates, common words
            clean_name = re.sub(r'\d+', ' ', name)
            parts = clean_name.replace('_', ' ').replace('-', ' ').split()

            # Skip words that are not vendor names
            skip_words = [
                'invoice', 'inv', 'receipt', 'bill', 'payment', 'scan', 'doc',
                'pdf', 'copy', 'final', 'paid', 'original', 'document', 'paper', 'checks',
                'jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
                'january', 'february', 'march', 'april', 'june', 'july', 'august',
                'september', 'october', 'november', 'december'
            ]

            vendor_parts = []
            for part in parts:
                part = part.strip()
                if len(part) < 2:
                    continue
                if part.lower() in skip_words:
                    continue
                if re.match(r'^[A-Za-z]', part):
                    vendor_parts.append(part)
                    # Stop at common end markers
                    if len(vendor_parts) >= 4:
                        break

            if vendor_parts:
                result['vendor'] = ' '.join(vendor_parts).title()

        # Extract description from remaining text
        if result['vendor']:
            # Description is anything after vendor name
            desc_start = name.find(result['vendor']) + len(result['vendor'])
            remaining = name[desc_start:].strip()
            # Clean up
            remaining = re.sub(r'^[\s\-_\(\)]+', '', remaining)
            remaining = re.sub(r'\$[\d,\.]+', '', remaining)
            remaining = re.sub(r'\d{2}[-/]\d{2}[-/]\d{2,4}', '', remaining)
            remaining = re.sub(r'_Paper\s*Checks?', '', remaining, flags=re.IGNORECASE)
            remaining = remaining.strip(' -_()')
            if len(remaining) >= 3:
                result['description'] = remaining

        return result

    def _clean_vendor_name(self, vendor):
        """Clean up vendor name - remove duplicates, newlines, and OCR artifacts"""
        if not vendor:
            return ''

        # Replace newlines with spaces
        vendor = vendor.replace('\n', ' ').replace('\r', ' ')

        # Split into words and remove consecutive duplicates
        words = vendor.split()
        cleaned_words = []
        prev_word = None
        for word in words:
            # Skip if same as previous word (case-insensitive)
            if prev_word and word.lower() == prev_word.lower():
                continue
            cleaned_words.append(word)
            prev_word = word

        vendor = ' '.join(cleaned_words)

        # Remove extra spaces
        vendor = re.sub(r'\s+', ' ', vendor).strip()

        return vendor

    def _detect_language(self, text):
        """Detect language of text - returns ISO code (en, es, fr, de, etc.) or None"""
        if not text or len(text) < 50:
            return None

        # Sample first 1000 chars for speed
        sample = text[:1000].lower()

        # Common English words (high frequency)
        english_words = ['the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 'her',
                        'was', 'one', 'our', 'out', 'has', 'his', 'how', 'its', 'may', 'new', 'now',
                        'than', 'this', 'that', 'with', 'have', 'from', 'they', 'will', 'been', 'each',
                        'invoice', 'total', 'amount', 'date', 'due', 'payment', 'balance', 'bill',
                        'subtotal', 'tax', 'price', 'quantity', 'description', 'item', 'service']

        # Common Spanish words
        spanish_words = ['el', 'la', 'de', 'que', 'en', 'los', 'del', 'las', 'por', 'con', 'una',
                        'para', 'como', 'mas', 'pero', 'sus', 'sin', 'sobre', 'este', 'factura',
                        'total', 'fecha', 'pago', 'cantidad', 'precio', 'impuesto']

        # Common French words
        french_words = ['le', 'la', 'de', 'et', 'en', 'un', 'une', 'que', 'est', 'pour', 'dans',
                       'ce', 'il', 'qui', 'ne', 'sur', 'se', 'pas', 'plus', 'par', 'facture',
                       'total', 'date', 'montant', 'prix', 'quantite', 'paiement']

        # Common German words
        german_words = ['der', 'die', 'und', 'in', 'den', 'von', 'zu', 'das', 'mit', 'sich',
                       'des', 'auf', 'fur', 'ist', 'im', 'dem', 'nicht', 'ein', 'eine', 'als',
                       'rechnung', 'betrag', 'datum', 'preis', 'menge', 'zahlung']

        # Count word matches
        words = re.findall(r'\b[a-z]{2,}\b', sample)
        word_set = set(words)

        en_count = len(word_set & set(english_words))
        es_count = len(word_set & set(spanish_words))
        fr_count = len(word_set & set(french_words))
        de_count = len(word_set & set(german_words))

        # Determine language based on highest count
        counts = {'en': en_count, 'es': es_count, 'fr': fr_count, 'de': de_count}
        max_lang = max(counts, key=counts.get)
        max_count = counts[max_lang]

        # Need at least 3 matches to be confident
        if max_count >= 3:
            return max_lang

        return 'en'  # Default to English if uncertain

    def _is_garbled_ocr(self, text):
        """Check if text appears to be garbled OCR output"""
        if not text or len(text) < 3:
            return True

        # Check for excessive uppercase characters in unusual patterns
        # Normal company names: "ABC Company", "ACME Inc" - not "HtATINC CONOITtOIMMC"
        words = text.split()

        garbled_count = 0
        for word in words:
            if len(word) < 2:
                continue

            # Check for alternating case patterns (sign of bad OCR)
            # E.g., "HtATINC" has unusual case alternation
            upper_lower_switches = 0
            for i in range(1, len(word)):
                if word[i-1].isupper() != word[i].isupper() and word[i].isalpha() and word[i-1].isalpha():
                    upper_lower_switches += 1

            # More than 3 switches in a word is suspicious
            if upper_lower_switches > 3 and len(word) < 12:
                garbled_count += 1

            # Check for unusual character sequences that suggest OCR errors
            # E.g., "tOI", "tIO", "IIM", double consonants that don't occur in English
            unusual_patterns = ['tOI', 'tIO', 'IIM', 'MMC', 'OIt', 'ItO', 'tIt', 'ION', 'NOI']
            for pattern in unusual_patterns:
                if pattern in word:
                    garbled_count += 1
                    break

        # If more than half the words look garbled, reject
        if len(words) > 0 and garbled_count / len(words) >= 0.5:
            return True

        # Check overall character distribution - too many uppercase in odd places
        letters = [c for c in text if c.isalpha()]
        if len(letters) > 5:
            uppercase_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
            # Normal text has about 10-20% uppercase (first letters), garbled OCR often has 40%+
            if uppercase_ratio > 0.6:
                return True

        return False

    def process_multiple(self, filepaths):
        """Process multiple files"""
        return [self.extract_data(fp) for fp in filepaths]

    def get_summary(self, invoice_data_list):
        """Get summary"""
        return {
            'total_invoices': len(invoice_data_list),
            'with_vendor': sum(1 for i in invoice_data_list if i.get('vendor')),
            'with_amount': sum(1 for i in invoice_data_list if i.get('amount'))
        }