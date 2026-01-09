"""
Validator Module - FULL EDGE CASE HANDLING
Handles: OCR errors, Multiple invoices, Foreign currency, Vendor aliases
Capital Addition Tool - Harshwal Consulting Services

SCORING WEIGHTS (Total: 105 points max):
- Amount Match: 40 points (primary matching criteria)
- Vendor Match: 25 points (identity verification)
- Date Match: 20 points (fiscal period accuracy - CRITICAL for compliance)
- Description Match: 10 points (content verification)
- Invoice Number: 5 points (reference matching)
- Transaction Type: 3 points (capital eligibility)
- Asset Category: 2 points (classification bonus)

PENALTIES:
- Date outside 45-day window: -5 points (stricter cutoff compliance per 2 CFR 200)
- Fiscal year mismatch: -3 points
- Pending/unbilled invoice: -10 points

VALIDATION THRESHOLDS (SOP Compliant - Invoice-only validation):
- VALIDATED: Invoice matched with confidence >= 55 points
- UNVALIDATED: No invoice match or confidence < 55 points
"""

from fuzzywuzzy import fuzz
import re
import json
import os
from datetime import datetime


class Validator:
    """Enhanced validator with full edge case handling and compliance-focused scoring"""

    # Matching thresholds (SOP compliant - invoice-only validation)
    THRESHOLD_VALIDATED = 75      # High confidence - auto-approve
    THRESHOLD_PARTIAL = 55        # Minimum confidence for VALIDATED status
    THRESHOLD_MINIMUM = 50        # Minimum score to consider a match

    # Amount tolerance levels
    AMOUNT_TOLERANCE_EXACT = 0.01     # 1% - rounding differences
    AMOUNT_TOLERANCE_TAX = 0.08       # 8% - tax variations
    AMOUNT_TOLERANCE_MAX = 0.10       # 10% - maximum allowed variance

    # Path for learned vendor aliases persistence
    LEARNED_ALIASES_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'learned_vendor_aliases.json')

    # Minimum confidence score to learn from a match
    LEARNING_CONFIDENCE_THRESHOLD = 80

    # Pre-compiled regex patterns for performance
    _SUFFIX_PATTERN = re.compile(r'\s*(inc\.?|incorporated|llc|l\.l\.c\.?|ltd\.?|limited|corp\.?|corporation|co\.?|company|& co\.?|& company|plc|p\.l\.c\.?|gmbh|ag|sa|nv|\.com|\.net|\.org)\s*$', re.IGNORECASE)
    _SPECIAL_CHARS_PATTERN = re.compile(r'[^\w\s]')
    _MULTI_SPACE_PATTERN = re.compile(r'\s+')

    def __init__(self, use_ai=False):
        # Caches for performance optimization
        self._vendor_normalize_cache = {}
        self._fuzzy_match_cache = {}
        self._ocr_fix_cache = {}
        self.ai_validator = None

        # Base vendor aliases (same company, different names)
        self._base_vendor_aliases = {
            'microsoft': ['msft', 'ms', 'microsoft corp', 'microsoft corporation', 'microsoft inc'],
            'dell': ['dell inc', 'dell technologies', 'dell computer', 'dell corp'],
            'apple': ['apple inc', 'apple computer', 'apple corp'],
            'google': ['alphabet', 'alphabet inc', 'google llc', 'google inc'],
            'amazon': ['amazon.com', 'amazon inc', 'aws', 'amazon web services'],
            'ibm': ['international business machines', 'ibm corp', 'ibm corporation'],
            'hp': ['hewlett packard', 'hewlett-packard', 'hp inc', 'hpe'],
            'ford': ['ford motor', 'ford motors', 'ford motor company', 'ford motor co'],
            'caterpillar': ['cat', 'caterpillar inc', 'cat inc'],
            'at&t': ['att', 'at and t', 'at&t inc', 'att inc'],
            'fedex': ['federal express', 'fedex corp', 'fedex corporation'],
            'ups': ['united parcel service', 'ups inc', 'ups corporation'],
            # Additional common vendors
            'home depot': ['the home depot', 'home depot inc', 'hd supply'],
            'lowes': ["lowe's", 'lowes home improvement', 'lowes companies'],
            'grainger': ['w.w. grainger', 'grainger inc', 'grainger industrial'],
            'staples': ['staples inc', 'staples office', 'staples business'],
            'office depot': ['office depot inc', 'officedepot', 'office max'],
        }

        # Load learned aliases and merge with base
        self._learned_aliases = self._load_learned_aliases()
        self.vendor_aliases = self._merge_aliases()

        # OCR character substitutions (common OCR errors)
        # Extended list based on common invoice OCR issues
        self.ocr_substitutions = {
            # Number-Letter confusions
            '0': ['O', 'o', 'Q', 'D'],
            '1': ['l', 'I', 'i', '|', '!', 'L'],
            '2': ['Z', 'z', '?'],
            '3': ['B', 'E', '8'],
            '4': ['A', 'H'],
            '5': ['S', 's', '$'],
            '6': ['G', 'b', '&'],
            '7': ['T', 'F', '/'],
            '8': ['B', '3', '&'],
            '9': ['g', 'q', 'P'],
            # Letter-Number confusions
            'O': ['0', 'Q', 'D'],
            'o': ['0', 'c'],
            'l': ['1', 'I', '|', 'i'],
            'I': ['1', 'l', '|', '!'],
            'i': ['1', 'l', '!'],
            'S': ['5', '$', '8'],
            's': ['5', '$'],
            'B': ['8', '3', 'R'],
            'G': ['6', 'C'],
            'g': ['9', 'q'],
            'Z': ['2', '7'],
            'z': ['2'],
            'T': ['7', 'Y'],
            'D': ['0', 'O'],
            # Special character confusions
            '$': ['S', '5', 's'],
            '.': [','],
            ',': ['.'],
            '-': ['_'],
            # Merged/split character issues
            'rn': ['m'],
            'm': ['rn', 'nn'],
            'cl': ['d'],
            'vv': ['w'],
            'li': ['h'],
        }

        # Common OCR word corrections for invoice fields
        self.ocr_word_corrections = {
            # Common vendor name OCR errors
            'lnc': 'Inc',
            'inc.': 'Inc',
            'lnc.': 'Inc',
            'llc': 'LLC',
            'l.l.c': 'LLC',
            'corp.': 'Corp',
            'c0rp': 'Corp',
            # Common invoice term OCR errors
            'inv0ice': 'invoice',
            'invo1ce': 'invoice',
            'lnvoice': 'Invoice',
            't0tal': 'total',
            'tota1': 'total',
            'arnount': 'amount',
            'am0unt': 'amount',
            'quant1ty': 'quantity',
            'quantlty': 'quantity',
            'descr1ption': 'description',
            'descrlption': 'description',
            'pr1ce': 'price',
            'prlce': 'price',
            'un1t': 'unit',
            # Date OCR errors
            'jan': 'Jan', 'feb': 'Feb', 'rnar': 'Mar', 'apr': 'Apr',
            'rnay': 'May', 'jun': 'Jun', 'ju1': 'Jul', 'aug': 'Aug',
            'sep': 'Sep', '0ct': 'Oct', 'oct': 'Oct', 'n0v': 'Nov',
            'nov': 'Nov', 'dec': 'Dec',
        }

        # Exchange rates (USD base) - Default rates, should be updated dynamically
        # Last updated: 2024-01 (placeholder - implement API for production)
        self.exchange_rates = {
            'USD': 1.0,
            'EUR': 1.08,
            'GBP': 1.27,
            'CAD': 0.74,
            'AUD': 0.65,
            'JPY': 0.0067,
            'INR': 0.012,
            'CNY': 0.14,
            'MXN': 0.058,
        }

        # Track exchange rate age for warnings
        self.exchange_rate_date = '2024-01-01'
    
    def validate_transactions(self, transactions, invoice_data, bank_statements):
        """Validate all transactions with full edge case handling

        Uses a two-pass approach to ensure high-quality matches get priority:
        1. First pass: Score all transaction-invoice pairs
        2. Second pass: Assign invoices to transactions, prioritizing highest scores
        """
        results = []

        # Detect duplicate transactions
        duplicate_groups = self._detect_duplicate_transactions(transactions)

        # Group invoices by vendor for multi-invoice matching
        invoice_groups = self._group_invoices_by_vendor(invoice_data)

        # Pre-index invoices by normalized vendor for fast lookup
        vendor_invoice_index = self._build_vendor_invoice_index(invoice_data)

        # ===== TWO-PASS MATCHING ALGORITHM =====
        # Pass 1: Calculate all potential matches with scores
        all_potential_matches = []  # List of (score, trans_idx, invoice_filename, details)

        for idx, trans in enumerate(transactions):
            trans_amt = float(trans.get('amount', 0) or 0)
            trans_vendor = trans.get('vendor', 'N/A')
            trans_vendor_normalized = self._normalize_vendor(trans_vendor)

            # Get candidate invoices using vendor pre-filtering
            if vendor_invoice_index:
                candidate_invoices, is_full_scan = self._get_candidate_invoices(
                    trans_vendor_normalized, vendor_invoice_index, invoice_data
                )
            else:
                candidate_invoices = invoice_data
                is_full_scan = True

            # Score against all candidate invoices
            for invoice in candidate_invoices:
                score, details = self._match_score_enhanced(trans, invoice)
                if score >= self.THRESHOLD_MINIMUM:
                    all_potential_matches.append((score, idx, invoice.get('filename', ''), details, invoice))

            # If no good match found with vendor pre-filtering, try full scan
            if not any(m[1] == idx for m in all_potential_matches if m[0] >= self.THRESHOLD_MINIMUM):
                if not is_full_scan and vendor_invoice_index:
                    for invoice in invoice_data:
                        if invoice in candidate_invoices:
                            continue
                        score, details = self._match_score_enhanced(trans, invoice)
                        if score >= self.THRESHOLD_MINIMUM:
                            all_potential_matches.append((score, idx, invoice.get('filename', ''), details, invoice))

        # Pass 2: Assign invoices to transactions, prioritizing highest scores
        # Sort by score descending (highest scores get assigned first)
        all_potential_matches.sort(key=lambda x: x[0], reverse=True)

        used_invoices = set()
        assigned_transactions = set()
        transaction_assignments = {}  # trans_idx -> (invoice, score, details)

        for score, trans_idx, inv_filename, details, invoice in all_potential_matches:
            # Skip if this invoice is already used
            if inv_filename in used_invoices:
                continue
            # Skip if this transaction already has a match
            if trans_idx in assigned_transactions:
                continue

            # Assign this match
            used_invoices.add(inv_filename)
            assigned_transactions.add(trans_idx)
            transaction_assignments[trans_idx] = (invoice, score, details)

        # ===== BUILD RESULTS =====
        match_count = 0
        for idx, trans in enumerate(transactions):
            # Check if this transaction is a duplicate
            is_duplicate = False
            duplicate_of = None
            for group_key, indices in duplicate_groups.items():
                if idx in indices and idx != indices[0]:
                    is_duplicate = True
                    duplicate_of = indices[0]
                    break

            trans['_is_duplicate'] = is_duplicate
            trans['_duplicate_of'] = duplicate_of

            # Build result using pre-computed assignment
            if idx in transaction_assignments:
                invoice, score, details = transaction_assignments[idx]
                result = self._build_validated_result(trans, invoice, score, details, bank_statements, idx)
            else:
                result = self._build_unvalidated_result(trans, invoice_data, bank_statements, invoice_groups, vendor_invoice_index, idx)

            # Add duplicate detection info to result
            if is_duplicate:
                result['is_duplicate'] = True
                result['duplicate_of_index'] = duplicate_of
                result['requires_review'] = True
                result['review_reason'] = result.get('review_reason', '') + ' Potential duplicate transaction.'
                result['match_details'].append(f'WARNING: Potential duplicate of transaction #{duplicate_of + 1}')

            if result.get('invoice_match'):
                match_count += 1
            results.append(result)

        return results

    def _build_validated_result(self, transaction, invoice, score, details, bank_statements, idx):
        """Build a validated result for a transaction with an assigned invoice"""
        result = {
            'trans_no': transaction.get('trans_no', ''),
            'date': transaction.get('date', ''),
            'vendor': transaction.get('vendor', ''),
            'description': transaction.get('description', ''),
            'account': transaction.get('account', ''),
            'gl_code': transaction.get('gl_code', '') or transaction.get('assigned_gl_code', ''),
            'amount': transaction.get('amount', 0),
            'class': transaction.get('class', ''),
            'memo': transaction.get('memo', ''),
            'type': transaction.get('type', ''),
            'num': transaction.get('num', ''),
            'invoice_match': True,
            'invoice_file': invoice.get('filename', ''),
            'invoice_confidence': min(score, 100),
            'invoice_date': invoice.get('date', '') or invoice.get('invoice_date', '') or '',
            'invoice_vendor': invoice.get('vendor', '') or '',
            'invoice_amount': invoice.get('amount', 0) or invoice.get('total', 0) or 0,
            'invoice_narration': invoice.get('narration', '') or invoice.get('description', '') or '',
            'invoice_number': invoice.get('invoice_number', '') or '',
            'bank_match': bool(bank_statements),
            'bank_file': bank_statements[0].get('filename', '') if bank_statements else '',
            'status': 'VALIDATED' if score >= self.THRESHOLD_PARTIAL else 'UNVALIDATED',
            'match_details': details,
            'match_type': 'single',
            'date_match': False,
            'trans_type_match': False,
            'category_match': False,
            'gl_code_capital': False,
            'invoice_status_ok': None,
            'ai_used': False,
            'is_deletion': transaction.get('is_deletion', False),
            'deletion_type': transaction.get('deletion_type', ''),
            'requires_depreciation_review': transaction.get('requires_depreciation_review', False),
            'is_aggregated': transaction.get('is_aggregated', False),
            'aggregation_group': transaction.get('aggregation_group', ''),
            'aggregation_total': transaction.get('aggregation_total', 0),
            'aggregation_count': transaction.get('aggregation_count', 0),
            'asset_category': transaction.get('asset_category', ''),
        }

        # Set additional flags based on match_details
        for detail in details:
            detail_lower = detail.lower()
            if 'date:' in detail_lower and ('match' in detail_lower or 'close' in detail_lower):
                result['date_match'] = True
            if 'trans type:' in detail_lower:
                result['trans_type_match'] = True
            if 'asset category:' in detail_lower or 'gl code: capital' in detail_lower:
                result['category_match'] = True
            if 'gl code: capital' in detail_lower:
                result['gl_code_capital'] = True
            if 'invoice status:' in detail_lower:
                if '(recorded)' in detail_lower:
                    result['invoice_status_ok'] = True
                elif '(pending' in detail_lower:
                    result['invoice_status_ok'] = False

        # Check GL code for capital asset
        trans_gl_code = str(transaction.get('gl_code', '') or transaction.get('account', '')).lower()
        capital_gl_prefixes = ['15', '16', '17', '56', '57', '58']
        if any(trans_gl_code.startswith(prefix) for prefix in capital_gl_prefixes):
            result['gl_code_capital'] = True

        # Self-learning from high-confidence matches
        if score >= self.LEARNING_CONFIDENCE_THRESHOLD:
            trans_vendor = transaction.get('vendor', '')
            inv_vendor = invoice.get('vendor', '')
            self.learn_vendor_alias(trans_vendor, inv_vendor, score)

        return result

    def _build_unvalidated_result(self, transaction, invoices, bank_statements, invoice_groups, vendor_invoice_index, idx):
        """Build an unvalidated result for a transaction without a matched invoice"""
        result = {
            'trans_no': transaction.get('trans_no', ''),
            'date': transaction.get('date', ''),
            'vendor': transaction.get('vendor', ''),
            'description': transaction.get('description', ''),
            'account': transaction.get('account', ''),
            'gl_code': transaction.get('gl_code', '') or transaction.get('assigned_gl_code', ''),
            'amount': transaction.get('amount', 0),
            'class': transaction.get('class', ''),
            'memo': transaction.get('memo', ''),
            'type': transaction.get('type', ''),
            'num': transaction.get('num', ''),
            'invoice_match': False,
            'invoice_file': '',
            'invoice_confidence': 0,
            'invoice_date': '',
            'invoice_vendor': '',
            'invoice_amount': 0,
            'invoice_narration': '',
            'invoice_number': '',
            'bank_match': bool(bank_statements),
            'bank_file': bank_statements[0].get('filename', '') if bank_statements else '',
            'status': 'UNVALIDATED',
            'match_details': [],
            'match_type': 'none',
            'date_match': False,
            'trans_type_match': False,
            'category_match': False,
            'gl_code_capital': False,
            'invoice_status_ok': None,
            'ai_used': False,
            'is_deletion': transaction.get('is_deletion', False),
            'deletion_type': transaction.get('deletion_type', ''),
            'requires_depreciation_review': transaction.get('requires_depreciation_review', False),
            'is_aggregated': transaction.get('is_aggregated', False),
            'aggregation_group': transaction.get('aggregation_group', ''),
            'aggregation_total': transaction.get('aggregation_total', 0),
            'aggregation_count': transaction.get('aggregation_count', 0),
            'asset_category': transaction.get('asset_category', ''),
        }

        # Flag zero or negative amounts
        trans_amt = float(transaction.get('amount', 0) or 0)
        if trans_amt == 0:
            result['requires_review'] = True
            result['review_reason'] = 'Zero amount - requires manual review'
            result['match_details'].append('WARNING: Transaction has zero amount')
        elif trans_amt < 0:
            result['requires_review'] = True
            result['review_reason'] = 'Negative amount - may be a reversal or credit'
            result['match_details'].append(f'WARNING: Negative amount (${trans_amt:,.2f})')

        # Check GL code for capital asset
        trans_gl_code = str(transaction.get('gl_code', '') or transaction.get('account', '')).lower()
        capital_gl_prefixes = ['15', '16', '17', '56', '57', '58']
        if any(trans_gl_code.startswith(prefix) for prefix in capital_gl_prefixes):
            result['gl_code_capital'] = True

        return result

    def _detect_duplicate_transactions(self, transactions):
        """Detect potential duplicate transactions based on amount, vendor, and date

        Returns dict of {key: [indices]} where key is (amount, vendor_normalized, date)
        and indices are all transaction indices that match that key.
        Only returns groups with more than one transaction (actual duplicates).
        """
        groups = {}

        for idx, trans in enumerate(transactions):
            amount = float(trans.get('amount', 0) or 0)
            vendor = self._normalize_vendor(trans.get('vendor', ''))
            date = str(trans.get('date', ''))[:10]  # Just the date part

            # Create key - transactions with same amount, vendor, and date are potential duplicates
            key = (round(amount, 2), vendor, date)

            if key not in groups:
                groups[key] = []
            groups[key].append(idx)

        # Filter to only groups with actual duplicates (more than 1 transaction)
        duplicates = {k: v for k, v in groups.items() if len(v) > 1}

        return duplicates

    def _build_vendor_invoice_index(self, invoice_data):
        """Build an index of invoices by normalized vendor name for fast lookup"""
        index = {}
        for inv in invoice_data:
            vendor = self._normalize_vendor(inv.get('vendor', ''))
            if vendor:
                if vendor not in index:
                    index[vendor] = []
                index[vendor].append(inv)
        return index

    def _get_candidate_invoices(self, trans_vendor_normalized, vendor_invoice_index, all_invoices):
        """Get candidate invoices for matching - prioritize by vendor similarity"""
        candidates = []

        # First priority: exact vendor match
        if trans_vendor_normalized in vendor_invoice_index:
            candidates.extend(vendor_invoice_index[trans_vendor_normalized])

        # Second priority: alias matches
        for main_vendor, aliases in self.vendor_aliases.items():
            if trans_vendor_normalized in [main_vendor] + aliases:
                for vendor_key in vendor_invoice_index:
                    if vendor_key in [main_vendor] + aliases and vendor_key != trans_vendor_normalized:
                        candidates.extend(vendor_invoice_index[vendor_key])

        # If we found candidates, return them; otherwise return all invoices for full scan
        if candidates:
            return candidates, False  # False means don't need full scan
        return all_invoices, True  # True means this is a full scan
    
    def _validate_single(self, transaction, invoices, bank_statements, invoice_groups, vendor_invoice_index=None, used_invoices=None):
        """Validate single transaction with all edge cases

        Args:
            used_invoices: Set of invoice filenames already matched to other transactions.
                          Each invoice can only validate ONE transaction.
        """
        if used_invoices is None:
            used_invoices = set()

        result = {
            'trans_no': transaction.get('trans_no', ''),
            'date': transaction.get('date', ''),
            'vendor': transaction.get('vendor', ''),
            'description': transaction.get('description', ''),
            'account': transaction.get('account', ''),
            'gl_code': transaction.get('gl_code', '') or transaction.get('assigned_gl_code', ''),
            'amount': transaction.get('amount', 0),
            'class': transaction.get('class', ''),
            'memo': transaction.get('memo', ''),
            'type': transaction.get('type', ''),  # Transaction type
            'num': transaction.get('num', ''),    # Check/Reference number
            'invoice_match': False,
            'invoice_file': '',
            'invoice_confidence': 0,
            'invoice_date': '',
            'invoice_vendor': '',
            'invoice_amount': 0,
            'invoice_narration': '',
            'invoice_number': '',
            'bank_match': False,
            'bank_file': '',
            'status': 'UNVALIDATED',
            'match_details': [],
            'match_type': 'none',
            'date_match': False,          # Date matching
            'trans_type_match': False,    # Transaction type verification
            'category_match': False,      # Asset category matching
            'gl_code_capital': False,     # GL code is capital asset
            'invoice_status_ok': None,    # Invoice status check (True=recorded, False=pending, None=unknown)
            'ai_used': False,
            # Propagate deletion detection flags from transaction
            'is_deletion': transaction.get('is_deletion', False),
            'deletion_type': transaction.get('deletion_type', ''),
            'requires_depreciation_review': transaction.get('requires_depreciation_review', False),
            # Propagate aggregation flags
            'is_aggregated': transaction.get('is_aggregated', False),
            'aggregation_group': transaction.get('aggregation_group', ''),
            'aggregation_total': transaction.get('aggregation_total', 0),
            'aggregation_count': transaction.get('aggregation_count', 0),
            # Propagate asset category if detected
            'asset_category': transaction.get('asset_category', ''),
        }

        best_invoice = None
        best_score = 0
        best_details = []
        best_match_type = 'single'

        # Try 1: Single invoice match
        trans_amt = float(transaction.get('amount', 0) or 0)
        trans_vendor = transaction.get('vendor', 'N/A')

        # Flag zero or negative amounts for manual review
        if trans_amt == 0:
            result['requires_review'] = True
            result['review_reason'] = 'Zero amount - requires manual review'
            result['match_details'].append('WARNING: Transaction has zero amount')
        elif trans_amt < 0:
            result['requires_review'] = True
            result['review_reason'] = 'Negative amount - may be a reversal or credit'
            result['match_details'].append(f'WARNING: Negative amount (${trans_amt:,.2f})')

        # Use vendor pre-filtering for faster matching if index available
        if vendor_invoice_index:
            trans_vendor_normalized = self._normalize_vendor(trans_vendor)
            candidate_invoices, is_full_scan = self._get_candidate_invoices(
                trans_vendor_normalized, vendor_invoice_index, invoices
            )
        else:
            candidate_invoices = invoices
            is_full_scan = True

        for invoice in candidate_invoices:
            # Skip invoices already used by other transactions (one invoice = one transaction)
            if invoice.get('filename') in used_invoices:
                continue
            score, details = self._match_score_enhanced(transaction, invoice)
            if score > best_score:
                best_score = score
                best_invoice = invoice
                best_details = details
                best_match_type = 'single'

        # If no good match found with vendor pre-filtering, try full scan
        if best_score < self.THRESHOLD_MINIMUM and not is_full_scan and vendor_invoice_index:
            for invoice in invoices:
                # Skip invoices already used by other transactions
                if invoice.get('filename') in used_invoices:
                    continue
                if invoice in candidate_invoices:
                    continue  # Skip already checked
                score, details = self._match_score_enhanced(transaction, invoice)
                if score > best_score:
                    best_score = score
                    best_invoice = invoice
                    best_details = details
                    best_match_type = 'single'

        # Debug: Show best match attempt for transactions with no match
        if best_score < 40 and best_invoice:
            print(f"  [NO MATCH] Trans: ${trans_amt:.2f} '{trans_vendor[:20]}' -> Best score: {best_score} (need 40)")
            if best_invoice:
                print(f"             Best invoice: ${best_invoice.get('amount', 0)} '{best_invoice.get('vendor', 'N/A')[:20]}'")
                for d in best_details[:3]:
                    print(f"             - {d}")

        # Try 2: Multiple invoices match (if single match is weak)
        if best_score < 70:
            multi_score, multi_invoices, multi_details = self._match_multiple_invoices(
                transaction, invoice_groups
            )
            if multi_score > best_score:
                best_score = multi_score
                best_invoice = {
                    'filename': ', '.join([inv.get('filename', '') for inv in multi_invoices]),
                    'vendor': multi_invoices[0].get('vendor', '') if multi_invoices else '',
                    'amount': sum(float(inv.get('amount', 0) or 0) for inv in multi_invoices),
                    'invoice_number': ', '.join([inv.get('invoice_number', '') for inv in multi_invoices if inv.get('invoice_number')]),
                }
                best_details = multi_details
                best_match_type = 'multiple'
        
        # Apply best match using class threshold constants
        if best_score >= self.THRESHOLD_MINIMUM and best_invoice:
            result['invoice_match'] = True
            result['invoice_file'] = best_invoice.get('filename', '')
            result['invoice_confidence'] = min(best_score, 100)
            result['invoice_date'] = best_invoice.get('date', '') or best_invoice.get('invoice_date', '') or ''
            result['invoice_vendor'] = best_invoice.get('vendor', '') or ''
            result['invoice_amount'] = best_invoice.get('amount', 0) or best_invoice.get('total', 0) or 0
            result['invoice_number'] = best_invoice.get('invoice_number', '') or ''
            result['invoice_narration'] = best_invoice.get('narration', '') or best_invoice.get('description', '') or ''
            result['match_details'] = best_details
            result['match_type'] = best_match_type

            # SELF-LEARNING: Learn vendor alias from high-confidence matches
            if best_score >= self.LEARNING_CONFIDENCE_THRESHOLD:
                trans_vendor = transaction.get('vendor', '')
                inv_vendor = best_invoice.get('vendor', '')
                self.learn_vendor_alias(trans_vendor, inv_vendor, best_score)

            # Set additional matching flags based on match_details
            for detail in best_details:
                detail_lower = detail.lower()
                if 'date:' in detail_lower and ('match' in detail_lower or 'close' in detail_lower):
                    result['date_match'] = True
                if 'trans type:' in detail_lower:
                    result['trans_type_match'] = True
                if 'asset category:' in detail_lower or 'gl code: capital' in detail_lower:
                    result['category_match'] = True
                if 'gl code: capital' in detail_lower:
                    result['gl_code_capital'] = True
                if 'invoice status:' in detail_lower:
                    if '(recorded)' in detail_lower:
                        result['invoice_status_ok'] = True
                    elif '(pending' in detail_lower:
                        result['invoice_status_ok'] = False

        # Check GL code for capital asset even without invoice match
        trans_gl_code = str(transaction.get('gl_code', '') or transaction.get('account', '')).lower()
        capital_gl_prefixes = ['15', '16', '17', '56', '57', '58']
        if any(trans_gl_code.startswith(prefix) for prefix in capital_gl_prefixes):
            result['gl_code_capital'] = True

        # Bank statement
        if bank_statements:
            result['bank_match'] = True
            result['bank_file'] = bank_statements[0].get('filename', '') if bank_statements else ''

        # Status
        result['status'] = self._get_status(result)

        return result
    
    def _match_score_enhanced(self, transaction, invoice):
        """Enhanced matching with compliance-focused scoring

        SCORING WEIGHTS (Total: 100 points):
        - Amount Match: 40 points (primary matching criteria)
        - Vendor Match: 25 points (identity verification)
        - Date Match: 15 points (fiscal period accuracy - CRITICAL for compliance)
        - Description Match: 10 points (content verification)
        - Invoice Number: 5 points (reference matching)
        - Transaction Type: 3 points (capital eligibility)
        - Asset Category: 2 points (classification bonus)
        """
        score = 0
        details = []

        # ===== AMOUNT MATCHING (40 points) =====
        trans_amt = float(transaction.get('amount', 0) or 0)
        inv_amt = float(invoice.get('amount', 0) or invoice.get('total', 0) or 0)

        # Try currency conversion if needed
        inv_currency = invoice.get('currency', 'USD')
        if inv_currency != 'USD' and inv_currency in self.exchange_rates:
            inv_amt_usd = inv_amt * self.exchange_rates[inv_currency]
            # Warn if exchange rates are stale
            details.append(f"Currency: Converted {inv_currency} {inv_amt:,.2f} → USD {inv_amt_usd:,.2f} (rate as of {self.exchange_rate_date})")
            inv_amt = inv_amt_usd

        if trans_amt > 0 and inv_amt > 0:
            diff = abs(trans_amt - inv_amt)
            diff_percent = (diff / trans_amt) * 100

            if diff <= 1:
                score += 40
                details.append("Amount: Exact match (+40)")
            elif diff_percent <= self.AMOUNT_TOLERANCE_EXACT * 100:  # 1%
                score += 38
                details.append(f"Amount: Within 1% ({diff_percent:.1f}%) - rounding (+38)")
            elif diff_percent <= 3:
                score += 35
                details.append(f"Amount: Within 3% ({diff_percent:.1f}%) - minor variance (+35)")
            elif diff_percent <= 5:
                score += 32
                details.append(f"Amount: Within 5% ({diff_percent:.1f}%) - possible shipping (+32)")
            elif diff_percent <= self.AMOUNT_TOLERANCE_TAX * 100:  # 8%
                score += 28
                details.append(f"Amount: Within 8% ({diff_percent:.1f}%) - possible tax (+28)")
            elif diff_percent <= self.AMOUNT_TOLERANCE_MAX * 100:  # 10%
                score += 20
                details.append(f"Amount: Within 10% ({diff_percent:.1f}%) - needs review (+20)")
            else:
                details.append(f"Amount: Difference too large ({diff_percent:.1f}%) - EXCEEDS 10% TOLERANCE (+0)")

        # ===== VENDOR MATCHING (25 points) =====
        trans_vendor = self._normalize_vendor(transaction.get('vendor', ''))
        inv_vendor = self._normalize_vendor(invoice.get('vendor', ''))

        # Fix OCR errors in vendor names
        trans_vendor_fixed = self._fix_ocr_errors(trans_vendor)
        inv_vendor_fixed = self._fix_ocr_errors(inv_vendor)

        if trans_vendor and inv_vendor:
            # Check vendor aliases first
            if self._are_vendor_aliases(trans_vendor_fixed, inv_vendor_fixed):
                score += 25
                details.append("Vendor: Known alias match (+25)")
            elif trans_vendor_fixed == inv_vendor_fixed:
                score += 25
                details.append("Vendor: Exact match (+25)")
            else:
                # Fuzzy matching with OCR-fixed names (using cached method)
                best_fuzzy = self._get_fuzzy_score(trans_vendor_fixed, inv_vendor_fixed)

                if best_fuzzy >= 90:
                    score += 25
                    details.append(f"Vendor: Very close match ({best_fuzzy}%) (+25)")
                elif best_fuzzy >= 80:
                    score += 22
                    details.append(f"Vendor: Close match ({best_fuzzy}%) (+22)")
                elif best_fuzzy >= 70:
                    score += 18
                    details.append(f"Vendor: Partial match ({best_fuzzy}%) (+18)")
                elif best_fuzzy >= 60:
                    score += 12
                    details.append(f"Vendor: Possible match ({best_fuzzy}%) (+12)")
                elif best_fuzzy >= 50:
                    score += 6
                    details.append(f"Vendor: Weak match ({best_fuzzy}%) (+6)")
                else:
                    # Try OCR similarity as last resort
                    ocr_similarity = self._ocr_similarity(trans_vendor, inv_vendor)
                    if ocr_similarity >= 80:
                        score += 15
                        details.append(f"Vendor: OCR-corrected match ({ocr_similarity}%) (+15)")
                    else:
                        details.append(f"Vendor: No match ({best_fuzzy}%) (+0)")

        # ===== DESCRIPTION MATCHING (10 points) =====
        trans_desc = str(transaction.get('description', '') or transaction.get('memo', '')).lower()
        inv_desc = str(invoice.get('description', '') or invoice.get('narration', '')).lower()
        inv_line_items = invoice.get('line_items', [])

        if trans_desc and (inv_desc or inv_line_items):
            desc_matched = False

            # Check against invoice description
            if inv_desc:
                desc_ratio = fuzz.partial_ratio(trans_desc, inv_desc)
                if desc_ratio >= 70:
                    score += 10
                    details.append(f"Description: Match ({desc_ratio}%) (+10)")
                    desc_matched = True
                elif desc_ratio >= 50:
                    score += 6
                    details.append(f"Description: Partial match ({desc_ratio}%) (+6)")
                    desc_matched = True

            # Check against line items
            if not desc_matched and inv_line_items:
                for item in inv_line_items:
                    item_desc = str(item.get('description', '')).lower()
                    if item_desc:
                        item_ratio = fuzz.partial_ratio(trans_desc, item_desc)
                        if item_ratio >= 70:
                            score += 10
                            details.append(f"Description: Matches line item ({item_ratio}%) (+10)")
                            desc_matched = True
                            break
                        elif item_ratio >= 50:
                            score += 6
                            details.append(f"Description: Partial line item match ({item_ratio}%) (+6)")
                            desc_matched = True
                            break

            # Check for capital asset keywords in both
            if not desc_matched:
                capital_keywords = ['equipment', 'computer', 'vehicle', 'furniture', 'hvac', 'server', 'laptop',
                                   'building', 'renovation', 'construction', 'machinery', 'generator']
                for keyword in capital_keywords:
                    if keyword in trans_desc and (keyword in inv_desc or any(keyword in str(item.get('description', '')).lower() for item in inv_line_items)):
                        score += 7
                        details.append(f"Description: Common capital keyword '{keyword}' (+7)")
                        break

        # ===== INVOICE NUMBER (5 points) =====
        inv_num = str(invoice.get('invoice_number', '') or invoice.get('number', '')).lower().strip()
        trans_memo = str(transaction.get('memo', '')).lower()
        trans_desc_str = str(transaction.get('description', '')).lower()
        trans_num = str(transaction.get('num', '')).lower().strip()

        if inv_num and len(inv_num) >= 3:
            inv_num_clean = re.sub(r'[^a-z0-9]', '', inv_num)
            memo_clean = re.sub(r'[^a-z0-9]', '', trans_memo)
            desc_clean = re.sub(r'[^a-z0-9]', '', trans_desc_str)
            trans_num_clean = re.sub(r'[^a-z0-9]', '', trans_num)

            if inv_num in trans_memo or inv_num in trans_desc_str or inv_num in trans_num:
                score += 5
                details.append(f"Invoice #: Found in memo/description (+5)")
            elif inv_num_clean in memo_clean or inv_num_clean in desc_clean or inv_num_clean in trans_num_clean:
                score += 4
                details.append(f"Invoice #: Partial match found (+4)")
            else:
                # Try OCR-corrected invoice number
                inv_num_ocr = self._fix_ocr_errors(inv_num)
                if inv_num_ocr in memo_clean or inv_num_ocr in desc_clean:
                    score += 3
                    details.append(f"Invoice #: OCR-corrected match (+3)")

        # ===== DATE MATCHING (20 points) - CRITICAL FOR COMPLIANCE =====
        # Date matching is crucial for fiscal period accuracy and audit compliance
        # INCREASED from 15 to 20 points per SOP requirement
        trans_date = transaction.get('date', '')
        inv_date = invoice.get('date', '') or invoice.get('invoice_date', '')

        if trans_date and inv_date:
            date_match_score = self._match_dates(trans_date, inv_date)
            if date_match_score >= 5:  # Exact match
                score += 20
                details.append(f"Date: Exact match (+20)")
            elif date_match_score >= 4:  # Within 3 days
                score += 18
                details.append(f"Date: Within 3 days (+18)")
            elif date_match_score >= 3:  # Within a week
                score += 14
                details.append(f"Date: Within 1 week (+14)")
            elif date_match_score >= 2:  # Within a month
                score += 10
                details.append(f"Date: Within 1 month (+10)")
            elif date_match_score >= 1:  # Within 45 days
                score += 5
                details.append(f"Date: Within 45 days - verify fiscal period (+5)")
            else:
                # Penalty for dates outside 45-day window (stricter cutoff compliance)
                score -= 5
                details.append(f"Date: Outside 45-day window - CUTOFF COMPLIANCE ISSUE (-5)")

            # ===== FISCAL YEAR BOUNDARY CHECK =====
            # Flag transactions near fiscal year end (June 30 or September 30)
            try:
                from datetime import datetime
                def parse_date_simple(d):
                    if isinstance(d, datetime):
                        return d
                    d_str = str(d).strip()[:10]
                    for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y']:
                        try:
                            return datetime.strptime(d_str, fmt)
                        except:
                            continue
                    return None

                trans_dt = parse_date_simple(trans_date)
                inv_dt = parse_date_simple(inv_date)

                if trans_dt and inv_dt:
                    # Check if dates cross fiscal year boundary
                    # Common fiscal year ends: June 30 (7/1 new year) or September 30 (10/1 new year)
                    fiscal_boundaries = [
                        (6, 30),   # June 30 fiscal year end
                        (9, 30),   # September 30 fiscal year end
                        (12, 31),  # Calendar year end
                    ]

                    for month, day in fiscal_boundaries:
                        # Check if transaction and invoice are in different fiscal years
                        trans_fy = trans_dt.year if trans_dt.month > month or (trans_dt.month == month and trans_dt.day > day) else trans_dt.year - 1
                        inv_fy = inv_dt.year if inv_dt.month > month or (inv_dt.month == month and inv_dt.day > day) else inv_dt.year - 1

                        if trans_fy != inv_fy:
                            score -= 3
                            details.append(f"FISCAL YEAR WARNING: Transaction and invoice may be in different fiscal years (-3)")
                            break

                    # Additional warning for year-end transactions (last 15 days of fiscal year)
                    for month, day in fiscal_boundaries:
                        if trans_dt.month == month and trans_dt.day > day - 15:
                            details.append(f"NOTE: Transaction near fiscal year-end ({trans_dt.strftime('%m/%d')}) - extra scrutiny recommended")
                            break
            except Exception as e:
                pass  # Skip fiscal year check if date parsing fails
        else:
            details.append(f"Date: Missing date data - cannot verify fiscal period (+0)")

        # ===== TRANSACTION TYPE VERIFICATION (3 points) =====
        trans_type = str(transaction.get('type', '')).lower()

        # Capital asset transaction types
        capital_trans_types = ['bill', 'check', 'bill pmt', 'purchase', 'expense', 'journal',
                               'bill pmt -check', 'bill payment', 'vendor payment']

        if trans_type:
            for cap_type in capital_trans_types:
                if cap_type in trans_type:
                    score += 3
                    details.append(f"Trans Type: {trans_type} (capital eligible) (+3)")
                    break

        # ===== ASSET CATEGORY MATCHING (2 points) =====
        trans_gl_code = str(transaction.get('gl_code', '') or transaction.get('account', '')).lower()
        inv_category = str(invoice.get('category', '')).lower()

        # Check if GL code indicates capital asset
        capital_gl_prefixes = ['15', '16', '17', '50', '51', '52', '53', '54', '55', '56', '57', '58', '80']
        is_capital_gl = any(trans_gl_code.startswith(prefix) for prefix in capital_gl_prefixes)

        if is_capital_gl:
            score += 2
            details.append(f"GL Code: Capital asset account ({trans_gl_code[:4]}) (+2)")

        # Check for asset category keywords
        asset_categories = ['equipment', 'vehicle', 'building', 'furniture', 'computer',
                           'machinery', 'land', 'improvement', 'construction', 'fixture']

        combined_text = f"{trans_desc} {inv_desc} {trans_gl_code}"
        for cat in asset_categories:
            if cat in combined_text:
                # Only add if not already counted for GL code
                if not is_capital_gl:
                    score += 2
                    details.append(f"Asset Category: {cat.title()} detected (+2)")
                break

        # ===== INVOICE STATUS CHECK (bonus/penalty) =====
        inv_status = str(invoice.get('status', '') or invoice.get('invoice_status', '')).lower().strip()

        # Status values that indicate asset is NOT properly recorded
        pending_statuses = ['pending', 'unbilled', 'draft', 'unpaid', 'open', 'outstanding',
                          'awaiting', 'not paid', 'due', 'overdue']

        # Status values that indicate asset IS properly recorded
        recorded_statuses = ['paid', 'billed', 'complete', 'completed', 'closed', 'processed',
                            'settled', 'cleared', 'reconciled', 'posted']

        if inv_status:
            is_pending = any(status in inv_status for status in pending_statuses)
            is_recorded = any(status in inv_status for status in recorded_statuses)

            if is_recorded and not is_pending:
                # No bonus - recorded status is expected
                details.append(f"Invoice Status: {inv_status.title()} (recorded)")
            elif is_pending:
                score -= 10  # Penalty for pending/unbilled invoices - significant concern
                details.append(f"Invoice Status: {inv_status.title()} (PENDING - needs review) (-10)")
            else:
                # Unknown status, no bonus or penalty
                details.append(f"Invoice Status: {inv_status.title()} (unknown)")

        return score, details

    def _match_dates(self, date1, date2):
        """Match two dates and return score (0-5)"""
        try:
            # Parse dates in various formats
            def parse_date(d):
                if not d:
                    return None
                if isinstance(d, datetime):
                    return d
                d_str = str(d).strip()
                formats = ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%m-%d-%Y',
                          '%Y/%m/%d', '%d-%m-%Y', '%m/%d/%y', '%d/%m/%y']
                for fmt in formats:
                    try:
                        return datetime.strptime(d_str[:10], fmt)
                    except:
                        continue
                return None

            d1 = parse_date(date1)
            d2 = parse_date(date2)

            if not d1 or not d2:
                return 0

            diff_days = abs((d1 - d2).days)

            if diff_days == 0:
                return 5  # Exact match
            elif diff_days <= 3:
                return 4  # Within 3 days
            elif diff_days <= 7:
                return 3  # Within a week
            elif diff_days <= 30:
                return 2  # Within a month
            elif diff_days <= 45:
                return 1  # Within 45 days (stricter cutoff compliance)
            else:
                return 0
        except:
            return 0
    
    def _match_multiple_invoices(self, transaction, invoice_groups):
        """Match transaction against multiple invoices that sum to the amount"""
        trans_amt = float(transaction.get('amount', 0) or 0)
        trans_vendor = self._normalize_vendor(transaction.get('vendor', ''))
        
        best_score = 0
        best_invoices = []
        best_details = []
        
        for vendor_key, invoices in invoice_groups.items():
            # Check if vendor matches
            if not self._vendors_match(trans_vendor, vendor_key):
                continue
            
            # Try to find combination that sums to transaction amount
            matching_combo = self._find_invoice_combination(invoices, trans_amt)
            
            if matching_combo:
                total = sum(float(inv.get('amount', 0) or 0) for inv in matching_combo)
                diff_percent = abs(trans_amt - total) / trans_amt * 100 if trans_amt > 0 else 100
                
                if diff_percent <= 5:
                    score = 85
                    details = [
                        f"Multiple Invoices: {len(matching_combo)} invoices found",
                        f"Combined Amount: ${total:,.2f} (diff: {diff_percent:.1f}%)",
                        f"Vendor: Match"
                    ]
                    
                    if score > best_score:
                        best_score = score
                        best_invoices = matching_combo
                        best_details = details
        
        return best_score, best_invoices, best_details
    
    def _find_invoice_combination(self, invoices, target_amount, tolerance=0.05):
        """Find combination of invoices that sum to target amount"""
        if not invoices or target_amount <= 0:
            return None
        
        amounts = [(inv, float(inv.get('amount', 0) or 0)) for inv in invoices]
        
        # Try combinations of 2-4 invoices
        for size in range(2, min(5, len(amounts) + 1)):
            combo = self._find_combo_of_size(amounts, target_amount, size, tolerance)
            if combo:
                return combo
        
        return None
    
    def _find_combo_of_size(self, amounts, target, size, tolerance):
        """Find combination of specific size"""
        from itertools import combinations
        
        for combo in combinations(amounts, size):
            total = sum(amt for _, amt in combo)
            if abs(total - target) <= target * tolerance:
                return [inv for inv, _ in combo]
        
        return None
    
    def _group_invoices_by_vendor(self, invoices):
        """Group invoices by normalized vendor name"""
        groups = {}
        for inv in invoices:
            vendor = self._normalize_vendor(inv.get('vendor', ''))
            if vendor:
                if vendor not in groups:
                    groups[vendor] = []
                groups[vendor].append(inv)
        return groups
    
    def _vendors_match(self, vendor1, vendor2):
        """Check if two vendors match (including aliases)"""
        if not vendor1 or not vendor2:
            return False

        v1 = self._normalize_vendor(vendor1)
        v2 = self._normalize_vendor(vendor2)

        if v1 == v2:
            return True

        if self._are_vendor_aliases(v1, v2):
            return True

        # Fuzzy match (using cached method)
        best_fuzzy = self._get_fuzzy_score(v1, v2)

        return best_fuzzy >= 70
    
    def _are_vendor_aliases(self, vendor1, vendor2):
        """Check if two vendors are known aliases"""
        v1 = vendor1.lower().strip()
        v2 = vendor2.lower().strip()

        for main_vendor, aliases in self.vendor_aliases.items():
            all_names = [main_vendor] + aliases
            v1_match = any(v1 in name or name in v1 for name in all_names)
            v2_match = any(v2 in name or name in v2 for name in all_names)

            if v1_match and v2_match:
                return True

        return False

    def _get_fuzzy_score(self, text1, text2):
        """Get best fuzzy match score with caching"""
        if not text1 or not text2:
            return 0

        # Create sorted cache key (order independent)
        cache_key = tuple(sorted([text1, text2]))
        if cache_key in self._fuzzy_match_cache:
            return self._fuzzy_match_cache[cache_key]

        # Calculate all fuzzy scores
        best_fuzzy = max(
            fuzz.ratio(text1, text2),
            fuzz.partial_ratio(text1, text2),
            fuzz.token_set_ratio(text1, text2)
        )

        # Cache result (limit cache size)
        if len(self._fuzzy_match_cache) < 50000:
            self._fuzzy_match_cache[cache_key] = best_fuzzy

        return best_fuzzy

    def _fix_ocr_errors(self, text):
        """Fix common OCR errors in text (with caching)

        Enhanced OCR correction with multiple strategies:
        1. Character-level substitutions
        2. Word-level corrections
        3. Pattern-based fixes
        """
        if not text:
            return ''

        # Check cache first
        cache_key = str(text)
        if cache_key in self._ocr_fix_cache:
            return self._ocr_fix_cache[cache_key]

        fixed = text

        # Step 1: Apply word-level corrections first (more specific)
        for wrong, right in self.ocr_word_corrections.items():
            # Case-insensitive replacement
            pattern = re.compile(re.escape(wrong), re.IGNORECASE)
            fixed = pattern.sub(right, fixed)

        # Step 2: Fix common character confusions in context
        # Only apply to lowercase version for comparison
        fixed_lower = fixed.lower()

        # Fix 'rn' → 'm' pattern (very common OCR error)
        fixed_lower = fixed_lower.replace('rn', 'm')

        # Fix 'vv' → 'w' pattern
        fixed_lower = fixed_lower.replace('vv', 'w')

        # Fix 'cl' → 'd' only in specific contexts (not at word boundaries)
        # This is risky so we skip it

        # Step 3: Number-letter substitutions
        ocr_fixes = [
            ('0', 'o'),
            ('1', 'l'),
            ('1', 'i'),
            ('5', 's'),
            ('8', 'b'),
            ('|', 'l'),
            ('$', 's'),
        ]

        for wrong, right in ocr_fixes:
            fixed_lower = fixed_lower.replace(wrong, right)

        # Cache result (limit cache size)
        if len(self._ocr_fix_cache) < 10000:
            self._ocr_fix_cache[cache_key] = fixed_lower

        return fixed_lower

    def preprocess_invoice_text(self, invoice_data):
        """Preprocess invoice data to fix common OCR issues

        This method should be called before matching to improve accuracy.
        Handles vendor names, amounts, dates, and invoice numbers.

        Args:
            invoice_data: Invoice dictionary from OCR

        Returns:
            dict: Cleaned invoice data
        """
        cleaned = dict(invoice_data)

        # Clean vendor name
        if 'vendor' in cleaned and cleaned['vendor']:
            cleaned['vendor'] = self._clean_vendor_ocr(cleaned['vendor'])
            cleaned['vendor_original'] = invoice_data.get('vendor', '')

        # Clean and validate amount
        if 'amount' in cleaned:
            cleaned['amount'] = self._clean_amount_ocr(cleaned['amount'])
            cleaned['amount_original'] = invoice_data.get('amount', 0)

        # Clean invoice number
        if 'invoice_number' in cleaned and cleaned['invoice_number']:
            cleaned['invoice_number'] = self._clean_invoice_number_ocr(cleaned['invoice_number'])
            cleaned['invoice_number_original'] = invoice_data.get('invoice_number', '')

        # Clean date
        if 'date' in cleaned and cleaned['date']:
            cleaned['date'] = self._clean_date_ocr(cleaned['date'])
            cleaned['date_original'] = invoice_data.get('date', '')

        return cleaned

    def _clean_vendor_ocr(self, vendor):
        """Clean vendor name from OCR errors"""
        if not vendor:
            return ''

        cleaned = str(vendor)

        # Apply word corrections
        for wrong, right in self.ocr_word_corrections.items():
            pattern = re.compile(re.escape(wrong), re.IGNORECASE)
            cleaned = pattern.sub(right, cleaned)

        # Fix 'rn' → 'm' (common OCR issue)
        cleaned = re.sub(r'([a-z])rn([a-z])', r'\1m\2', cleaned, flags=re.IGNORECASE)

        # Fix double spaces
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        return cleaned

    def _clean_amount_ocr(self, amount):
        """Clean amount from OCR errors"""
        if amount is None:
            return 0

        if isinstance(amount, (int, float)):
            return float(amount)

        # Convert to string and clean
        amount_str = str(amount)

        # Remove currency symbols and spaces
        amount_str = re.sub(r'[$€£¥\s]', '', amount_str)

        # Fix common OCR errors in numbers
        # O → 0, l/I → 1, S → 5, B → 8
        ocr_number_fixes = {
            'O': '0', 'o': '0', 'Q': '0', 'D': '0',
            'l': '1', 'I': '1', 'i': '1', '|': '1', '!': '1',
            'S': '5', 's': '5',
            'B': '8', 'b': '8',
            'Z': '2', 'z': '2',
            'g': '9', 'q': '9',
        }

        for wrong, right in ocr_number_fixes.items():
            amount_str = amount_str.replace(wrong, right)

        # Handle comma vs period decimal separator
        # If has both comma and period, assume last one is decimal
        if ',' in amount_str and '.' in amount_str:
            # Remove thousands separators (the earlier one)
            if amount_str.rfind(',') > amount_str.rfind('.'):
                # European format: 1.234,56 → 1234.56
                amount_str = amount_str.replace('.', '').replace(',', '.')
            else:
                # US format: 1,234.56 → 1234.56
                amount_str = amount_str.replace(',', '')
        elif ',' in amount_str:
            # Determine if comma is decimal or thousands separator
            parts = amount_str.split(',')
            if len(parts) == 2 and len(parts[1]) <= 2:
                # Likely decimal: 1234,56 → 1234.56
                amount_str = amount_str.replace(',', '.')
            else:
                # Likely thousands: 1,234 → 1234
                amount_str = amount_str.replace(',', '')

        try:
            return float(amount_str)
        except ValueError:
            return 0

    def _clean_invoice_number_ocr(self, inv_num):
        """Clean invoice number from OCR errors"""
        if not inv_num:
            return ''

        cleaned = str(inv_num).strip()

        # Remove stray characters often added by OCR
        cleaned = re.sub(r'^[#№:.\s]+', '', cleaned)
        cleaned = re.sub(r'[.\s]+$', '', cleaned)

        # Fix common OCR character substitutions
        # Keep alphanumeric characters mostly intact
        # Only fix obvious errors like | → 1
        ocr_fixes = [
            ('|', '1'),
            ('!', '1'),
            ('¡', '1'),
        ]

        for wrong, right in ocr_fixes:
            cleaned = cleaned.replace(wrong, right)

        return cleaned

    def _clean_date_ocr(self, date_str):
        """Clean date string from OCR errors"""
        if not date_str:
            return ''

        cleaned = str(date_str).strip()

        # Fix month name OCR errors
        month_fixes = {
            'rnar': 'Mar', 'rnarch': 'March',
            'rnay': 'May',
            'ju1': 'Jul', 'ju1y': 'July',
            '0ct': 'Oct', '0ctober': 'October',
            'n0v': 'Nov', 'n0vember': 'November',
        }

        for wrong, right in month_fixes.items():
            pattern = re.compile(re.escape(wrong), re.IGNORECASE)
            cleaned = pattern.sub(right, cleaned)

        # Fix number OCR errors in dates
        # Be careful: only fix in numeric contexts
        # e.g., "01/l5/2024" → "01/15/2024"
        cleaned = re.sub(r'(\d)[lI|](\d)', r'\g<1>1\2', cleaned)
        cleaned = re.sub(r'(\d)[oO](\d)', r'\g<1>0\2', cleaned)

        return cleaned
    
    def _ocr_similarity(self, text1, text2):
        """Calculate similarity accounting for OCR errors"""
        if not text1 or not text2:
            return 0
        
        fixed1 = self._fix_ocr_errors(text1)
        fixed2 = self._fix_ocr_errors(text2)
        
        return max(
            fuzz.ratio(fixed1, fixed2),
            fuzz.partial_ratio(fixed1, fixed2)
        )
    
    def _normalize_vendor(self, vendor):
        """Normalize vendor name for comparison (with caching)"""
        if not vendor:
            return ''

        # Check cache first
        cache_key = str(vendor)
        if cache_key in self._vendor_normalize_cache:
            return self._vendor_normalize_cache[cache_key]

        normalized = cache_key.lower().strip()

        # Remove common suffixes using pre-compiled pattern
        normalized = self._SUFFIX_PATTERN.sub('', normalized)

        # Remove special characters using pre-compiled pattern
        normalized = self._SPECIAL_CHARS_PATTERN.sub('', normalized)

        # Remove extra spaces using pre-compiled pattern
        normalized = self._MULTI_SPACE_PATTERN.sub(' ', normalized).strip()

        # Cache result (limit cache size to prevent memory issues)
        if len(self._vendor_normalize_cache) < 10000:
            self._vendor_normalize_cache[cache_key] = normalized

        return normalized
    
    def _get_status(self, result):
        """Get status based on invoice match per SOP requirements

        Simplified Validation Logic (SOP Compliant):
        - VALIDATED: Invoice matched with sufficient confidence (>= THRESHOLD_PARTIAL)
        - UNVALIDATED: No invoice match or confidence too low

        A transaction is VALIDATED only when it has a matching invoice.
        """
        confidence = result.get('invoice_confidence', 0)

        if result['invoice_match'] and confidence >= self.THRESHOLD_PARTIAL:
            return 'VALIDATED'
        return 'UNVALIDATED'
    
    def get_validation_summary(self, results):
        """Summary with match type breakdown (SOP Compliant - Invoice Match Only)"""
        summary = {
            'total': len(results),
            'validated': sum(1 for r in results if r['status'] == 'VALIDATED'),
            'unvalidated': sum(1 for r in results if r['status'] == 'UNVALIDATED'),
            'single_matches': sum(1 for r in results if r.get('match_type') == 'single'),
            'multi_matches': sum(1 for r in results if r.get('match_type') == 'multiple'),
        }
        return summary
    
    def add_vendor_alias(self, main_vendor, aliases):
        """Add custom vendor alias"""
        main = main_vendor.lower().strip()
        self.vendor_aliases[main] = [a.lower().strip() for a in aliases]

    def update_exchange_rate(self, currency, rate):
        """Update exchange rate"""
        self.exchange_rates[currency.upper()] = rate

    # ==================== SELF-LEARNING VENDOR ALIAS SYSTEM ====================

    def _load_learned_aliases(self):
        """Load learned vendor aliases from persistent storage"""
        try:
            if os.path.exists(self.LEARNED_ALIASES_FILE):
                with open(self.LEARNED_ALIASES_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return data.get('aliases', {})
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not load learned aliases: {e}")
        return {}

    def _save_learned_aliases(self):
        """Save learned vendor aliases to persistent storage"""
        try:
            data = {
                '_description': 'Auto-learned vendor aliases from successful matches',
                '_last_updated': datetime.now().isoformat(),
                '_count': len(self._learned_aliases),
                'aliases': self._learned_aliases
            }
            os.makedirs(os.path.dirname(self.LEARNED_ALIASES_FILE), exist_ok=True)
            with open(self.LEARNED_ALIASES_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4)
            return True
        except IOError as e:
            print(f"Warning: Could not save learned aliases: {e}")
            return False

    def _merge_aliases(self):
        """Merge base aliases with learned aliases"""
        merged = dict(self._base_vendor_aliases)
        for main_vendor, aliases in self._learned_aliases.items():
            main_vendor_lower = main_vendor.lower()
            if main_vendor_lower in merged:
                # Add new aliases to existing vendor
                existing = set(merged[main_vendor_lower])
                existing.update(aliases)
                merged[main_vendor_lower] = list(existing)
            else:
                merged[main_vendor_lower] = aliases
        return merged

    def learn_vendor_alias(self, trans_vendor, inv_vendor, confidence_score):
        """Learn a new vendor alias from a successful high-confidence match

        This method is called automatically when a match has confidence >= LEARNING_CONFIDENCE_THRESHOLD.
        It identifies if the two vendor names are different but belong to the same entity,
        and persists the alias for future matching.

        Args:
            trans_vendor: Vendor name from transaction
            inv_vendor: Vendor name from invoice
            confidence_score: Match confidence score

        Returns:
            bool: True if a new alias was learned, False otherwise
        """
        if confidence_score < self.LEARNING_CONFIDENCE_THRESHOLD:
            return False

        # Normalize vendor names
        v1 = self._normalize_vendor(trans_vendor)
        v2 = self._normalize_vendor(inv_vendor)

        # Skip if names are identical or empty
        if not v1 or not v2 or v1 == v2:
            return False

        # Skip if already known aliases
        if self._are_vendor_aliases(v1, v2):
            return False

        # Determine which is the "main" vendor (use shorter name as main)
        if len(v1) <= len(v2):
            main_vendor, alias = v1, v2
        else:
            main_vendor, alias = v2, v1

        # Check if this main vendor already exists in learned aliases
        if main_vendor in self._learned_aliases:
            if alias not in self._learned_aliases[main_vendor]:
                self._learned_aliases[main_vendor].append(alias)
                self._save_learned_aliases()
                self.vendor_aliases = self._merge_aliases()
                print(f"  [LEARNED] New alias: '{alias}' → '{main_vendor}'")
                return True
        else:
            # Create new entry
            self._learned_aliases[main_vendor] = [alias]
            self._save_learned_aliases()
            self.vendor_aliases = self._merge_aliases()
            print(f"  [LEARNED] New vendor alias group: '{main_vendor}' = ['{alias}']")
            return True

        return False

    def get_learned_aliases_count(self):
        """Get count of learned vendor alias groups"""
        return len(self._learned_aliases)

    def get_all_aliases_count(self):
        """Get total count of all vendor alias groups (base + learned)"""
        return len(self.vendor_aliases)

    def suggest_aliases(self, vendor_name, min_similarity=70):
        """Suggest potential aliases for a vendor based on fuzzy matching

        This can be used to identify vendors that might be the same company
        but with different names.

        Args:
            vendor_name: Vendor name to find suggestions for
            min_similarity: Minimum fuzzy match score (0-100)

        Returns:
            list: List of tuples (vendor_name, similarity_score)
        """
        normalized = self._normalize_vendor(vendor_name)
        suggestions = []

        # Check against all known vendors
        all_vendors = set()
        for main, aliases in self.vendor_aliases.items():
            all_vendors.add(main)
            all_vendors.update(aliases)

        for known_vendor in all_vendors:
            if known_vendor == normalized:
                continue
            similarity = max(
                fuzz.ratio(normalized, known_vendor),
                fuzz.partial_ratio(normalized, known_vendor),
                fuzz.token_set_ratio(normalized, known_vendor)
            )
            if similarity >= min_similarity:
                suggestions.append((known_vendor, similarity))

        # Sort by similarity descending
        suggestions.sort(key=lambda x: x[1], reverse=True)
        return suggestions[:5]  # Return top 5 suggestions

    def export_learned_aliases(self):
        """Export learned aliases for review/manual editing

        Returns:
            dict: Learned aliases dictionary
        """
        return dict(self._learned_aliases)

    def import_aliases(self, aliases_dict, overwrite=False):
        """Import vendor aliases from a dictionary

        Args:
            aliases_dict: Dictionary of {main_vendor: [aliases]}
            overwrite: If True, replace existing. If False, merge.

        Returns:
            int: Number of aliases imported
        """
        count = 0
        for main_vendor, aliases in aliases_dict.items():
            main_lower = main_vendor.lower()
            if overwrite or main_lower not in self._learned_aliases:
                self._learned_aliases[main_lower] = [a.lower() for a in aliases]
                count += len(aliases)
            else:
                # Merge
                existing = set(self._learned_aliases.get(main_lower, []))
                for alias in aliases:
                    if alias.lower() not in existing:
                        existing.add(alias.lower())
                        count += 1
                self._learned_aliases[main_lower] = list(existing)

        self._save_learned_aliases()
        self.vendor_aliases = self._merge_aliases()
        return count