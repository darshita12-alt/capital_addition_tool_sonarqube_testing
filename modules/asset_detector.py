"""
Asset Detector Module - Enhanced for Federal Grant Compliance
Filters and detects potential capital assets from transactions

CAPITALIZATION CRITERIA (per 2 CFR 200.313):
1. Tangible personal property with useful life > 1 year
2. Acquisition cost >= capitalization threshold ($5,000 default)
3. Not a repair/maintenance that restores to original condition
4. Adds value, extends useful life, or creates new functionality

EXCLUSION CRITERIA:
- Operating expenses (utilities, rent, insurance)
- Professional services (accounting, legal, consulting)
- Routine maintenance and repairs
- Consumable supplies
- Training and travel

GL CODE RANGE HANDLING (IMPORTANT):
=====================================
This tool supports both 4-digit and 5-digit GL codes:

4-Digit GL Codes (Standard):
- Capital Asset Range: 5000-5999 (typical capital outlay accounts)
- Common capital codes: 5000 (Equipment), 5100 (Construction), 5700 (Vehicles)
- Expense Range: 6000-6999 (operating expenses), 7000-7999 (payroll)

5-Digit GL Codes (Extended):
- Some systems use 5-digit GL codes (e.g., 50100 instead of 5010)
- The tool automatically handles 5-digit to 4-digit conversion for matching
- Example: GL code 50100 is treated as equivalent to 5010

Conversion Logic:
- If a 5-digit GL code >= 10000, we also check the 4-digit equivalent (divide by 10)
- This ensures proper matching when user data has 5-digit codes but config has 4-digit
- Example: User selects "5010", system matches both "5010" and "50100"
"""

import re
import json
import os


class AssetDetector:
    """
    Detect potential capital assets from GL transactions

    Uses a multi-factor approach:
    1. GL code configuration (is_capital flag)
    2. Amount threshold filtering
    3. Keyword analysis (capital vs expense indicators)
    4. GL code range heuristics
    """

    # Default capitalization threshold per 2 CFR 200.313
    DEFAULT_THRESHOLD = 5000

    def __init__(self):
        # Capital asset keywords - strong indicators of capitalizable items
        self.asset_keywords = [
            # HVAC and Building Systems
            'hvac', 'heating system', 'cooling system', 'air conditioning', 'furnace', 'boiler',
            # Vehicles
            'vehicle', 'truck', 'car', 'van', 'bus', 'automobile', 'fleet',
            # Equipment
            'equipment', 'machinery', 'machine', 'generator', 'forklift', 'tractor', 'mower',
            # Technology
            'computer', 'laptop', 'server', 'workstation', 'network equipment',
            # Building and Construction
            'building', 'construction', 'renovation', 'improvement', 'addition',
            'roof replacement', 'flooring installation', 'electrical upgrade',
            # Furniture
            'furniture', 'fixture', 'desk', 'chair', 'cabinet', 'shelving',
            # Infrastructure
            'installation', 'upgrade', 'system implementation',
            # Software (perpetual licenses only)
            'software license', 'perpetual license',
            # Recreation
            'bleacher', 'playground', 'recreation equipment', 'gym equipment',
            # General capital indicators
            'capital', 'asset', 'purchase', 'acquisition', 'new equipment'
        ]

        # Non-capital keywords - operating expenses (GAAP/GASB compliant)
        self.exclude_keywords = [
            # Consumable Supplies
            'supplies', 'office supplies', 'paper', 'toner', 'ink', 'stationery',
            'cleaning supplies', 'janitorial supplies',
            # Utilities
            'utility', 'utilities', 'phone bill', 'internet service', 'electric bill',
            'gas bill', 'water bill', 'telephone', 'cell phone',
            # Insurance and Rent
            'insurance premium', 'insurance policy', 'rent', 'lease payment',
            'monthly rent', 'office rent',
            # Payroll and Benefits
            'salary', 'wages', 'payroll', 'bonus', 'commission', 'benefits',
            'health insurance', 'retirement contribution',
            # Travel and Entertainment
            'travel', 'mileage', 'per diem', 'hotel', 'airfare', 'lodging',
            'food', 'catering', 'meals', 'lunch', 'dinner', 'refreshment',
            # Professional Services - NOT capitalizable
            'accounting fee', 'accounting service', 'audit fee', 'audit service',
            'professional fee', 'professional service', 'consulting fee',
            'consulting service', 'advisory fee', 'advisory service',
            'legal fee', 'legal service', 'attorney fee', 'lawyer fee',
            'tax preparation', 'tax service', 'bookkeeping fee',
            # Subscriptions and Memberships
            'subscription', 'membership', 'dues', 'annual fee',
            'saas', 'cloud service', 'monthly subscription',
            # Marketing
            'advertising', 'marketing', 'promotion', 'sponsorship',
            # Shipping and Communication
            'postage', 'shipping', 'freight', 'courier', 'delivery',
            # Routine Maintenance (NOT capitalizable)
            'repair', 'maintenance', 'service call', 'tune-up',
            'oil change', 'routine maintenance', 'preventive maintenance',
            'cleaning service', 'janitorial service', 'pest control',
            'lawn care', 'landscaping service', 'snow removal',
            # Banking and Finance
            'bank charge', 'bank fee', 'service charge', 'credit card fee',
            'interest expense', 'finance charge',
            # Training (unless new equipment training)
            'training', 'seminar', 'conference', 'workshop', 'education',
            # Miscellaneous Operating
            'office expense', 'miscellaneous', 'sundry', 'petty cash',
            'license fee', 'permit fee', 'filing fee', 'registration fee'
        ]

        # GL code ranges that are typically CAPITAL assets
        # Based on standard governmental chart of accounts
        self.capital_gl_ranges = [
            (1500, 1599),  # Fixed Assets - Land
            (1600, 1699),  # Fixed Assets - Buildings, Equipment
            (1700, 1799),  # Accumulated Depreciation (indicates related asset)
        ]

        # GL codes that are DEFINITELY expenses - never capitalize
        self.definite_expense_gl_ranges = [
            (5600, 5699),  # Professional services - NEVER capital
            (5800, 5899),  # Supplies - NEVER capital
            (6000, 6099),  # Utilities - NEVER capital
            (6100, 6199),  # Rent - NEVER capital
            (6200, 6299),  # Insurance - NEVER capital
            (6300, 6399),  # Travel - NEVER capital
            (7000, 7999),  # Payroll - NEVER capital
        ]

        # Load GL codes config for is_capital flag checking
        self.gl_codes_config = self._load_gl_codes_config()

        # Smart inference rules for unknown GL codes
        self.gl_inference_rules = self._build_inference_rules()

    def _build_inference_rules(self):
        """Build smart inference rules for GL codes not in config

        These rules use patterns to infer whether a GL code is likely capital or expense
        based on the code number range and common governmental accounting patterns.
        """
        return {
            # Balance Sheet Asset Accounts - Almost always capital
            'capital_ranges': [
                {'start': 1500, 'end': 1599, 'category': 'Land', 'reason': 'Fixed Asset - Land accounts'},
                {'start': 1600, 'end': 1699, 'category': 'Buildings', 'reason': 'Fixed Asset - Buildings accounts'},
                {'start': 1700, 'end': 1799, 'category': 'Equipment', 'reason': 'Fixed Asset - Equipment accounts'},
                {'start': 5000, 'end': 5099, 'category': 'Equipment', 'reason': 'Capital Outlay range'},
                {'start': 5100, 'end': 5199, 'category': 'Construction', 'reason': 'Construction/Building Systems'},
                {'start': 5200, 'end': 5299, 'category': 'Equipment', 'reason': 'Heavy Equipment range'},
                {'start': 5440, 'end': 5499, 'category': 'Building', 'reason': 'Building Improvement range'},
                {'start': 5700, 'end': 5709, 'category': 'Vehicle', 'reason': 'Vehicle Purchase range'},
                {'start': 5900, 'end': 5914, 'category': 'Software', 'reason': 'Capital Software range'},
                {'start': 5915, 'end': 5924, 'category': 'Technology', 'reason': 'Security/Telecom Systems'},
                {'start': 8000, 'end': 8099, 'category': 'Recreation', 'reason': 'Recreation Equipment range'},
            ],
            # Expense Accounts - Never capital
            'expense_ranges': [
                {'start': 5300, 'end': 5399, 'category': 'Maintenance', 'reason': 'Computer/Equipment Maintenance'},
                {'start': 5405, 'end': 5419, 'category': 'Grounds', 'reason': 'Grounds Maintenance'},
                {'start': 5600, 'end': 5699, 'category': 'Services', 'reason': 'Professional Services - NEVER capital'},
                {'start': 5710, 'end': 5799, 'category': 'Vehicle', 'reason': 'Vehicle Operating Expenses'},
                {'start': 5800, 'end': 5899, 'category': 'Supplies', 'reason': 'Supplies - NEVER capital'},
                {'start': 5925, 'end': 5999, 'category': 'Services', 'reason': 'Communication Services'},
                {'start': 6000, 'end': 6099, 'category': 'Utilities', 'reason': 'Utilities - NEVER capital'},
                {'start': 6100, 'end': 6199, 'category': 'Rent', 'reason': 'Rent/Lease - NEVER capital'},
                {'start': 6200, 'end': 6299, 'category': 'Insurance', 'reason': 'Insurance - NEVER capital'},
                {'start': 6300, 'end': 6999, 'category': 'Operating', 'reason': 'Operating Expenses'},
                {'start': 7000, 'end': 7999, 'category': 'Payroll', 'reason': 'Payroll - NEVER capital'},
            ],
            # Keywords that override GL code inference
            'capital_override_keywords': [
                'purchase', 'acquisition', 'new', 'install', 'replacement', 'upgrade',
                'capital', 'asset', 'fixed asset', 'equipment purchase'
            ],
            'expense_override_keywords': [
                'repair', 'maintenance', 'service', 'fee', 'rental', 'lease',
                'monthly', 'annual', 'subscription', 'routine'
            ]
        }

    def infer_gl_code_type(self, gl_code, transaction=None):
        """Smart inference for GL codes not in configuration

        Uses pattern matching and keyword analysis to determine if unknown
        GL codes are likely capital or expense.

        Args:
            gl_code: The GL code to analyze
            transaction: Optional transaction for keyword analysis

        Returns:
            dict: {is_capital: bool, confidence: str, reason: str, category: str}
        """
        if gl_code is None:
            return {'is_capital': None, 'confidence': 'unknown', 'reason': 'No GL code', 'category': None}

        gl_code_int = int(gl_code) if isinstance(gl_code, str) else gl_code

        # First check if it's explicitly in config
        gl_code_str = str(gl_code)
        if gl_code_str in self.gl_codes_config:
            config = self.gl_codes_config[gl_code_str]
            return {
                'is_capital': config.get('is_capital', True),
                'confidence': 'high',
                'reason': f'Configured in GL codes: {config.get("name", gl_code_str)}',
                'category': config.get('category')
            }

        # Check capital ranges
        for rule in self.gl_inference_rules['capital_ranges']:
            if rule['start'] <= gl_code_int <= rule['end']:
                return {
                    'is_capital': True,
                    'confidence': 'medium',
                    'reason': rule['reason'],
                    'category': rule['category']
                }

        # Check expense ranges
        for rule in self.gl_inference_rules['expense_ranges']:
            if rule['start'] <= gl_code_int <= rule['end']:
                return {
                    'is_capital': False,
                    'confidence': 'medium',
                    'reason': rule['reason'],
                    'category': rule['category']
                }

        # If transaction provided, use keyword analysis
        if transaction:
            full_text = self._get_full_text(transaction).lower()

            # Check capital override keywords
            for keyword in self.gl_inference_rules['capital_override_keywords']:
                if keyword in full_text:
                    return {
                        'is_capital': True,
                        'confidence': 'low',
                        'reason': f'Capital keyword detected: "{keyword}"',
                        'category': 'Other'
                    }

            # Check expense override keywords
            for keyword in self.gl_inference_rules['expense_override_keywords']:
                if keyword in full_text:
                    return {
                        'is_capital': False,
                        'confidence': 'low',
                        'reason': f'Expense keyword detected: "{keyword}"',
                        'category': 'Operating'
                    }

        # Default: unknown GL codes with high amounts are potentially capital
        return {
            'is_capital': None,
            'confidence': 'unknown',
            'reason': f'GL code {gl_code} not in known ranges - manual review recommended',
            'category': None
        }

    def suggest_gl_code(self, transaction):
        """Suggest an appropriate GL code based on transaction content

        Uses keyword analysis to suggest the most appropriate GL code
        from the configuration.

        Args:
            transaction: Transaction dictionary

        Returns:
            list: List of suggested GL codes with confidence scores
        """
        full_text = self._get_full_text(transaction).lower()
        suggestions = []

        # Keyword to GL code mapping
        keyword_gl_map = {
            # Vehicles
            ('vehicle', 'truck', 'car', 'van', 'bus', 'automobile'): '5700',
            ('vehicle repair', 'oil change', 'tire', 'vehicle maintenance'): '5705',
            # Technology
            ('computer', 'laptop', 'server', 'workstation', 'network'): '5320',
            ('it service', 'tech support', 'software subscription', 'saas'): '5326',
            ('security camera', 'access control', 'surveillance'): '5915',
            ('phone system', 'pbx', 'voip', 'telephone system'): '5920',
            # Building
            ('hvac', 'heating', 'cooling', 'air conditioning'): '5181',
            ('roof replacement', 'new roof', 'roofing'): '5460',
            ('roof repair', 'roof patch', 'leak repair'): '5465',
            ('plumbing upgrade', 'plumbing replacement'): '5470',
            ('plumbing repair', 'pipe repair', 'drain'): '5475',
            ('electrical upgrade', 'rewiring', 'panel upgrade'): '5480',
            ('electrical repair', 'outlet', 'switch repair'): '5485',
            ('building improvement', 'renovation', 'remodel'): '5450',
            ('building repair', 'building maintenance'): '5455',
            # Equipment
            ('equipment', 'machinery', 'generator', 'forklift'): '5065',
            ('heavy equipment', 'tractor', 'backhoe', 'excavator'): '5200',
            ('equipment rental', 'equipment lease'): '5205',
            ('tools', 'hand tools', 'small equipment'): '5210',
            # Grounds
            ('landscaping service', 'lawn care', 'grounds maintenance'): '5410',
            ('grounds improvement', 'parking lot', 'irrigation'): '5415',
            ('fencing', 'fence installation', 'new fence'): '5420',
            ('fence repair', 'fence maintenance'): '5425',
            # Furniture
            ('furniture', 'desk', 'chair', 'cabinet', 'fixture'): '5800',
            # Software
            ('software license', 'perpetual license'): '5900',
            ('software subscription', 'cloud service'): '5905',
            # Services (expenses)
            ('accounting', 'audit', 'tax preparation'): '5600',
            # Utilities (expenses)
            ('electric', 'electricity'): '6000',
            ('gas', 'natural gas'): '6010',
            ('water', 'sewer'): '6020',
        }

        for keywords, gl_code in keyword_gl_map.items():
            for keyword in keywords:
                if keyword in full_text:
                    if gl_code in self.gl_codes_config:
                        config = self.gl_codes_config[gl_code]
                        suggestions.append({
                            'gl_code': gl_code,
                            'name': config.get('name', 'Unknown'),
                            'is_capital': config.get('is_capital', True),
                            'keyword_matched': keyword,
                            'confidence': 'high' if len(keyword) > 10 else 'medium'
                        })
                    break

        # Remove duplicates and sort by confidence
        seen = set()
        unique_suggestions = []
        for s in suggestions:
            if s['gl_code'] not in seen:
                seen.add(s['gl_code'])
                unique_suggestions.append(s)

        return unique_suggestions[:3]  # Return top 3 suggestions

    def _load_gl_codes_config(self):
        """Load GL codes configuration from JSON file"""
        try:
            data_folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
            gl_codes_path = os.path.join(data_folder, 'gl_codes.json')
            if os.path.exists(gl_codes_path):
                with open(gl_codes_path, 'r') as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _is_gl_code_capital(self, gl_code):
        """Check if GL code is marked as capital in config"""
        if gl_code is None:
            return None  # Unknown

        gl_code_str = str(gl_code)
        if gl_code_str in self.gl_codes_config:
            return self.gl_codes_config[gl_code_str].get('is_capital', True)

        return None  # Not in config, will use other heuristics

    def filter_transactions(self, transactions, min_amount=5000,
                            gl_code_start=None, gl_code_end=None,
                            date_from=None, date_to=None,
                            vendor_filter=None, keyword_filter=None,
                            exclude_keywords_filter=None,
                            use_smart_filtering=True,
                            selected_gl_codes=None):
        """
        Filter transactions to find potential capital assets

        Args:
            transactions: List of transaction dictionaries
            min_amount: Minimum amount threshold (default $5,000)
            gl_code_start: Start of GL code range (optional, uses smart filtering if not set)
            gl_code_end: End of GL code range (optional, uses smart filtering if not set)
            date_from: Filter transactions from this date (optional)
            date_to: Filter transactions up to this date (optional)
            vendor_filter: Filter by vendor name contains (optional)
            keyword_filter: Only include transactions with these keywords (optional)
            exclude_keywords_filter: Additional keywords to exclude (optional)
            use_smart_filtering: Use intelligent GL code and keyword filtering (default True)
            selected_gl_codes: List of specific GL codes to include (optional)

        Returns:
            List of filtered transactions
        """
        filtered = []

        for trans in transactions:
            # Check amount threshold
            amount = float(trans.get('amount', 0) or 0)
            if amount < min_amount:
                trans['filter_reason'] = f'Amount ${amount:,.2f} below threshold ${min_amount:,.2f}'
                continue

            # Check date range filter (Issue 2 enhancement)
            if date_from or date_to:
                trans_date = trans.get('date', '')
                if not self._is_date_in_range(trans_date, date_from, date_to):
                    trans['filter_reason'] = f'Date {trans_date} outside range'
                    continue

            # Check vendor filter (Issue 2 enhancement)
            if vendor_filter:
                vendor = str(trans.get('vendor', '')).lower()
                if vendor_filter.lower() not in vendor:
                    trans['filter_reason'] = f'Vendor does not match filter: {vendor_filter}'
                    continue

            # Check GL code
            gl_code = self._extract_gl_code(trans)
            gl_code_str = str(gl_code) if gl_code else None

            # If specific GL codes are selected, only include those
            if selected_gl_codes and len(selected_gl_codes) > 0:
                # Get original gl_code field from transaction
                original_gl = str(trans.get('gl_code', '')).strip()
                # Extract just the numeric part from original (e.g., "5010 - Advertising" -> "5010")
                original_gl_match = re.match(r'^(\d+)', original_gl)
                original_gl_num = original_gl_match.group(1) if original_gl_match else original_gl

                # Build list of all GL code representations to match against
                gl_variants = set()
                if gl_code_str:
                    gl_variants.add(gl_code_str)  # Extracted/converted code
                if original_gl_num:
                    gl_variants.add(original_gl_num)  # Original numeric part
                    # If 5-digit, also add 4-digit equivalent
                    try:
                        orig_int = int(original_gl_num)
                        if orig_int >= 10000:
                            gl_variants.add(str(orig_int // 10))
                    except:
                        pass

                # Normalize selected GL codes (some may be 5-digit, some 4-digit)
                selected_normalized = set()
                for sel_code in selected_gl_codes:
                    sel_code_clean = sel_code.strip()
                    selected_normalized.add(sel_code_clean)
                    # If 5-digit, also add 4-digit equivalent
                    try:
                        sel_int = int(sel_code_clean)
                        if sel_int >= 10000:
                            selected_normalized.add(str(sel_int // 10))
                    except:
                        pass

                # Check if any variant matches any selected code
                gl_match = bool(gl_variants & selected_normalized)

                if not gl_match:
                    trans['filter_reason'] = f'GL code {original_gl_num or gl_code_str} not in selected codes: {list(selected_normalized)[:5]}'
                    continue
            elif use_smart_filtering:
                # Smart GL code filtering - check is_capital flag FIRST
                is_capital_in_config = self._is_gl_code_capital(gl_code)

                # If GL code is explicitly marked as non-capital, exclude it
                if is_capital_in_config is False:
                    trans['filter_reason'] = f'GL code {gl_code} marked as non-capital in configuration'
                    continue

                # Check user-specified exclude keywords ONLY (not built-in ones by default)
                # This makes filtering less aggressive
                if exclude_keywords_filter:
                    exclude_match = self._has_user_exclude_keywords(trans, exclude_keywords_filter)
                    if exclude_match:
                        trans['filter_reason'] = f'Contains excluded keyword: "{exclude_match}"'
                        continue

                # For GL codes starting with 1-4 (non-asset accounts), only exclude if explicitly marked non-capital
                # Don't require capital keywords - this was too restrictive
                # If GL code is in range 1000-4999 and NOT in config, include it by default
                # Only exclude if is_capital_in_config is explicitly False
                pass  # Removed restriction - let amount threshold be the main filter

                # For 5xxx-9xxx codes not in config, include them by default (less aggressive)
                # Only exclude if they are clearly expense-like AND explicitly marked non-capital
                if gl_code and gl_code >= 5000 and is_capital_in_config is None:
                    # Include by default - only exclude if it's a known expense GL range
                    # like 5600-5699 (professional services) or 5800-5899 (supplies)
                    if self._is_definitely_expense_gl(gl_code) and self._looks_like_expense(trans):
                        trans['filter_reason'] = f'GL code {gl_code} appears to be an operating expense'
                        continue
            else:
                # Legacy GL code range filtering
                if gl_code_start is not None and gl_code_end is not None:
                    if gl_code:
                        if not (gl_code_start <= gl_code <= gl_code_end):
                            trans['filter_reason'] = f'GL code {gl_code} outside range {gl_code_start}-{gl_code_end}'
                            continue

                # Only check user-specified exclude keywords in legacy mode
                if exclude_keywords_filter:
                    exclude_match = self._has_user_exclude_keywords(trans, exclude_keywords_filter)
                    if exclude_match:
                        trans['filter_reason'] = f'Contains excluded keyword: "{exclude_match}"'
                        continue

            # Check custom keyword filter (Issue 2 enhancement)
            if keyword_filter:
                if not self._has_specific_keywords(trans, keyword_filter):
                    trans['filter_reason'] = f'Does not contain required keyword: {keyword_filter}'
                    continue

            # Transaction passed all filters
            trans['is_potential_asset'] = True
            trans['detected_gl_code'] = gl_code
            trans['asset_keywords_found'] = self._find_asset_keywords(trans)
            filtered.append(trans)

        return filtered

    def _is_definitely_expense_gl(self, gl_code):
        """Check if GL code is in a definitely expense range"""
        if gl_code is None:
            return False
        # Professional services - definitely expenses
        if 5600 <= gl_code <= 5699:
            return True
        # Supplies - definitely expenses
        if 5800 <= gl_code <= 5899:
            return True
        return False

    def _has_user_exclude_keywords(self, transaction, user_keywords):
        """Check if transaction contains user-specified exclude keywords"""
        if not user_keywords:
            return None
        full_text = self._get_full_text(transaction).lower()
        if isinstance(user_keywords, str):
            user_keywords = [k.strip() for k in user_keywords.split(',')]
        for keyword in user_keywords:
            if keyword.lower() in full_text:
                return keyword
        return None

    def _looks_like_expense(self, transaction):
        """Check if transaction looks like an operating expense rather than capital"""
        full_text = self._get_full_text(transaction).lower()

        # Strong expense indicators
        expense_indicators = [
            'fee', 'fees', 'service', 'services', 'consulting',
            'accounting', 'audit', 'legal', 'attorney', 'lawyer',
            'professional', 'advisory', 'management fee',
            'monthly', 'annual', 'subscription', 'renewal',
            'repair', 'maintenance', 'cleaning', 'janitorial',
            'utility', 'utilities', 'electric', 'gas', 'water',
            'phone', 'internet', 'telecom', 'communication',
            'insurance', 'premium', 'coverage',
            'rent', 'lease', 'rental',
            'training', 'seminar', 'conference', 'workshop',
            'travel', 'mileage', 'lodging', 'airfare',
            'supplies', 'office supplies', 'materials',
            'postage', 'shipping', 'freight',
            'bank charge', 'bank fee', 'interest',
            'tax', 'taxes', 'filing fee', 'permit fee'
        ]

        for indicator in expense_indicators:
            if indicator in full_text:
                # But check if it also has capital keywords - if so, might be capital
                if self._has_capital_keywords(transaction):
                    return False
                return True

        return False

    def _is_date_in_range(self, trans_date, date_from, date_to):
        """Check if transaction date is within specified range"""
        if not trans_date:
            return True  # No date to check

        try:
            from datetime import datetime
            # Try various date formats
            for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%Y/%m/%d']:
                try:
                    parsed_date = datetime.strptime(str(trans_date)[:10], fmt)
                    break
                except ValueError:
                    continue
            else:
                return True  # Could not parse, include by default

            if date_from:
                from_date = datetime.strptime(str(date_from), '%Y-%m-%d')
                if parsed_date < from_date:
                    return False

            if date_to:
                to_date = datetime.strptime(str(date_to), '%Y-%m-%d')
                if parsed_date > to_date:
                    return False

            return True
        except Exception:
            return True  # On error, include by default

    def _is_expense_gl_code(self, gl_code):
        """Check if GL code is in typical expense ranges (Issue 4 fix)"""
        if gl_code is None:
            return False

        # Professional services range - definitely expenses
        if 5600 <= gl_code <= 5699:
            return True

        # Supplies range - definitely expenses
        if 5800 <= gl_code <= 5899:
            return True

        # 1000-4999 are NOT capital outlay accounts
        if 1000 <= gl_code <= 4999:
            return True

        return False

    def _has_capital_keywords(self, transaction):
        """Check if transaction has capital asset keywords in description"""
        full_text = self._get_full_text(transaction).lower()

        for keyword in self.asset_keywords:
            if keyword in full_text:
                return True

        return False

    def _has_specific_keywords(self, transaction, keywords):
        """Check if transaction contains specific keywords"""
        full_text = self._get_full_text(transaction).lower()

        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(',')]

        for keyword in keywords:
            if keyword.lower() in full_text:
                return True

        return False
    
    def _extract_gl_code(self, transaction):
        """Extract numeric GL code from transaction

        Handles both 4-digit (5000-9999) and 5-digit (50000-99999) GL codes.
        For 5-digit codes, converts to 4-digit equivalent for range matching:
        - 5-digit codes are divided by 10 (e.g., 57000 -> 5700)
        - This preserves proper range matching while supporting both formats
        """
        # Try direct gl_code field
        gl_code = transaction.get('gl_code', '')
        if gl_code:
            try:
                match = re.search(r'(\d{4,5})', str(gl_code))
                if match:
                    code = int(match.group(1))
                    # Convert 5-digit to 4-digit for consistent range matching
                    if code >= 10000:
                        return code // 10  # 57000 -> 5700, 54400 -> 5440
                    return code
            except:
                pass

        # Try assigned_gl_code
        assigned = transaction.get('assigned_gl_code', '')
        if assigned:
            try:
                match = re.search(r'(\d{4,5})', str(assigned))
                if match:
                    code = int(match.group(1))
                    if code >= 10000:
                        return code // 10
                    return code
            except:
                pass

        # Try account field
        account = transaction.get('account', '')
        if account:
            try:
                match = re.match(r'^(\d{4,5})', str(account))
                if match:
                    code = int(match.group(1))
                    if code >= 10000:
                        return code // 10
                    return code
            except:
                pass

        return None
    
    def _has_exclude_keywords(self, transaction, additional_keywords=None):
        """Check if transaction contains exclusion keywords (Issue 4 fix)

        Returns the matched keyword if found, None otherwise
        """
        full_text = self._get_full_text(transaction).lower()

        # Check built-in exclude keywords
        for keyword in self.exclude_keywords:
            if keyword in full_text:
                return keyword

        # Check additional user-specified keywords (Issue 2 enhancement)
        if additional_keywords:
            if isinstance(additional_keywords, str):
                additional_keywords = [k.strip() for k in additional_keywords.split(',')]
            for keyword in additional_keywords:
                if keyword.lower() in full_text:
                    return keyword

        return None
    
    def _find_asset_keywords(self, transaction):
        """Find asset keywords in transaction"""
        full_text = self._get_full_text(transaction).lower()
        found = []
        
        for keyword in self.asset_keywords:
            if keyword in full_text:
                found.append(keyword)
        
        return found
    
    def _get_full_text(self, transaction):
        """Combine all text fields from transaction (with caching)

        Uses a cached version if available to avoid repeated string concatenation.
        Cache key is the transaction's unique identifier (trans_no or id).
        """
        # Check for cached full_text on transaction object
        if '_full_text_cache' in transaction:
            return transaction['_full_text_cache']

        fields = ['description', 'vendor', 'account', 'memo', 'class']
        text_parts = []

        for field in fields:
            value = transaction.get(field, '')
            if value:
                text_parts.append(str(value))

        full_text = ' '.join(text_parts)

        # Cache on the transaction object for reuse
        transaction['_full_text_cache'] = full_text

        return full_text
    
    def detect_deletions(self, transactions):
        """
        Detect potential asset deletions (sales, retirements, write-offs)
        
        Args:
            transactions: List of transaction dictionaries
        
        Returns:
            List of potential deletion transactions
        """
        deletion_keywords = [
            'sale', 'sold', 'disposal', 'dispose',
            'retire', 'retired', 'retirement',
            'write-off', 'writeoff', 'write off',
            'scrap', 'scrapped', 'junk',
            'loss on', 'gain on', 'proceeds'
        ]
        
        deletions = []
        
        for trans in transactions:
            full_text = self._get_full_text(trans).lower()
            
            for keyword in deletion_keywords:
                if keyword in full_text:
                    trans['deletion_type'] = keyword
                    trans['is_deletion'] = True
                    deletions.append(trans)
                    break
        
        return deletions
    
    def categorize_assets(self, transactions):
        """
        Categorize potential assets by type
        
        Args:
            transactions: List of filtered transactions
        
        Returns:
            Dictionary with categorized transactions
        """
        categories = {
            'Building & Construction': [],
            'HVAC & Climate': [],
            'Vehicles': [],
            'IT & Technology': [],
            'Equipment & Machinery': [],
            'Furniture & Fixtures': [],
            'Recreation & Culture': [],
            'Other': []
        }
        
        category_keywords = {
            'Building & Construction': ['building', 'construction', 'renovation', 'roof', 'floor'],
            'HVAC & Climate': ['hvac', 'heating', 'cooling', 'ac', 'furnace'],
            'Vehicles': ['vehicle', 'truck', 'car', 'van', 'bus', 'auto'],
            'IT & Technology': ['computer', 'laptop', 'server', 'software', 'it', 'tech'],
            'Equipment & Machinery': ['equipment', 'machinery', 'machine', 'generator', 'tool'],
            'Furniture & Fixtures': ['furniture', 'desk', 'chair', 'cabinet', 'fixture'],
            'Recreation & Culture': ['recreation', 'culture', 'gym', 'playground', 'bleacher']
        }
        
        for trans in transactions:
            full_text = self._get_full_text(trans).lower()
            categorized = False
            
            for category, keywords in category_keywords.items():
                for keyword in keywords:
                    if keyword in full_text:
                        categories[category].append(trans)
                        trans['asset_category'] = category
                        categorized = True
                        break
                if categorized:
                    break
            
            if not categorized:
                categories['Other'].append(trans)
                trans['asset_category'] = 'Other'
        
        return categories
