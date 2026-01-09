"""
Capital Addition Tool
Automated Capital Asset Detection & Validation System
Harshwal Consulting Services

FAST VERSION - No AI delays
"""

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file, session
from werkzeug.utils import secure_filename
import os
import json
import pandas as pd
from datetime import datetime
import uuid
import requests
import zipfile
import re
from io import BytesIO

from modules.gl_parser import GLParser
from modules.gl_code_assigner import GLCodeAssigner
from modules.asset_detector import AssetDetector
from modules.invoice_processor import InvoiceProcessor
from modules.validator import Validator
from modules.export_handler import ExportHandler
from modules.audit_logger import AuditLogger

# Import enhanced modules if available
try:
    from modules.aggregator import TransactionAggregator
    from modules.asset_categorizer import AssetCategorizer
    from modules.deletion_detector import DeletionDetector
    ENHANCED_MODULES = True
except ImportError:
    ENHANCED_MODULES = False

# Initialize audit logger for compliance tracking
audit_logger = AuditLogger()

# Initialize Flask App
app = Flask(__name__)
app.secret_key = 'capital-addition-tool-secret-key-2024'

# Register API Blueprint
try:
    from api.routes import api
    app.register_blueprint(api)
    print("[OK] API routes registered")
except ImportError as e:
    print(f"[WARN] API routes not available: {e}")

# Configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
OUTPUT_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outputs')
DATA_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
ALLOWED_EXTENSIONS = {'xlsx', 'xls', 'csv', 'pdf', 'png', 'jpg', 'jpeg'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

LM_STUDIO_URL = os.environ.get('LM_STUDIO_URL', 'http://localhost:1234/v1')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Session cleanup settings
SESSION_MAX_AGE_DAYS = 7  # Delete sessions older than 7 days

def cleanup_old_sessions():
    """Remove session folders older than SESSION_MAX_AGE_DAYS"""
    import shutil
    from datetime import datetime, timedelta

    cutoff_time = datetime.now() - timedelta(days=SESSION_MAX_AGE_DAYS)
    cleaned_count = 0
    cleaned_size = 0

    try:
        if os.path.exists(UPLOAD_FOLDER):
            for session_id in os.listdir(UPLOAD_FOLDER):
                session_path = os.path.join(UPLOAD_FOLDER, session_id)
                if os.path.isdir(session_path):
                    try:
                        # Get folder modification time
                        mtime = datetime.fromtimestamp(os.path.getmtime(session_path))
                        if mtime < cutoff_time:
                            # Calculate size before deleting
                            folder_size = sum(
                                os.path.getsize(os.path.join(dirpath, filename))
                                for dirpath, dirnames, filenames in os.walk(session_path)
                                for filename in filenames
                            )
                            shutil.rmtree(session_path)
                            cleaned_count += 1
                            cleaned_size += folder_size
                            print(f"[CLEANUP] Removed old session: {session_id} (age: {(datetime.now() - mtime).days} days)")
                    except Exception as e:
                        print(f"[CLEANUP] Error removing session {session_id}: {e}")
    except Exception as e:
        print(f"[CLEANUP] Error during cleanup: {e}")

    if cleaned_count > 0:
        print(f"[CLEANUP] Removed {cleaned_count} old sessions, freed {cleaned_size / (1024*1024):.2f} MB")

    return cleaned_count, cleaned_size

# Run cleanup on startup
cleanup_old_sessions()

# Global cached instances
_VALIDATOR_INSTANCE = None
_PROCESSOR_INSTANCE = None
_GL_CODES_CACHE = None
_GL_CODES_MTIME = None
_CAPITAL_KEYWORDS_CACHE = None
_CAPITAL_KEYWORDS_MTIME = None

def get_validator():
    """Get cached validator instance - NO AI for speed"""
    global _VALIDATOR_INSTANCE
    if _VALIDATOR_INSTANCE is None:
        _VALIDATOR_INSTANCE = Validator(use_ai=False)
    return _VALIDATOR_INSTANCE

def get_processor():
    """Get cached processor instance"""
    global _PROCESSOR_INSTANCE
    if _PROCESSOR_INSTANCE is None:
        _PROCESSOR_INSTANCE = InvoiceProcessor()
    return _PROCESSOR_INSTANCE


def is_lm_studio_available():
    """Check if LM Studio server is running"""
    try:
        response = requests.get(f"{LM_STUDIO_URL}/models", timeout=2)
        return response.status_code == 200
    except:
        return False

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_session_id():
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    return session['session_id']

def get_session_folder():
    session_id = get_session_id()
    folder = os.path.join(UPLOAD_FOLDER, session_id)
    os.makedirs(folder, exist_ok=True)
    return folder

def load_gl_codes():
    """Load GL codes from JSON file with caching"""
    global _GL_CODES_CACHE, _GL_CODES_MTIME

    gl_codes_path = os.path.join(DATA_FOLDER, 'gl_codes.json')
    if not os.path.exists(gl_codes_path):
        return {}

    # Check if file has been modified since last cache
    current_mtime = os.path.getmtime(gl_codes_path)
    if _GL_CODES_CACHE is not None and _GL_CODES_MTIME == current_mtime:
        return _GL_CODES_CACHE

    # Load and cache
    with open(gl_codes_path, 'r') as f:
        _GL_CODES_CACHE = json.load(f)
        _GL_CODES_MTIME = current_mtime

    return _GL_CODES_CACHE

def load_capital_keywords():
    """Load capital asset keywords for auto-selection in GL code filter with caching"""
    global _CAPITAL_KEYWORDS_CACHE, _CAPITAL_KEYWORDS_MTIME

    keywords_path = os.path.join(DATA_FOLDER, 'capital_keywords.json')

    # Default keywords if file doesn't exist
    default_keywords = {
        'capital': ['software', 'hardware', 'capital', 'hvac', 'building', 'infrastructure',
                    'land', 'renovation', 'vehicle', 'project', 'equipment', 'computer',
                    'licence', 'license', 'program', 'culture', 'recreation', 'construction',
                    'improvement', 'purchase', 'acquisition', 'fixed asset', 'furniture'],
        'exclude': ['maintenance', 'repair', 'service', 'subscription', 'rental', 'lease',
                    'operating', 'supplies', 'utilities', 'rent', 'salaries', 'routine']
    }

    if not os.path.exists(keywords_path):
        return default_keywords

    # Check if file has been modified since last cache
    current_mtime = os.path.getmtime(keywords_path)
    if _CAPITAL_KEYWORDS_CACHE is not None and _CAPITAL_KEYWORDS_MTIME == current_mtime:
        return _CAPITAL_KEYWORDS_CACHE

    # Load and cache
    try:
        with open(keywords_path, 'r') as f:
            data = json.load(f)
            _CAPITAL_KEYWORDS_CACHE = {
                'capital': [k.lower() for k in data.get('capital_keywords', [])],
                'exclude': [k.lower() for k in data.get('exclude_keywords', [])]
            }
            _CAPITAL_KEYWORDS_MTIME = current_mtime
            return _CAPITAL_KEYWORDS_CACHE
    except:
        return default_keywords

def load_session_data():
    """Load session data from file with retry logic for Windows file locking"""
    session_folder = get_session_folder()
    data_file = os.path.join(session_folder, 'session_data.json')
    default_data = {
        'gl_uploaded': False,
        'gl_file': None,
        'gl_transactions': [],
        'filtered_transactions': [],
        'invoices': [],
        'bank_statements': [],
        'validation_results': [],
        'capital_assets': []
    }

    if not os.path.exists(data_file):
        return default_data

    # Retry logic for Windows file locking issues
    max_retries = 5
    retry_delay = 0.1  # 100ms

    for attempt in range(max_retries):
        try:
            with open(data_file, 'r', encoding='utf-8') as f:
                content = f.read()
                if not content.strip():
                    # Empty file - return default
                    return default_data
                return json.loads(content)
        except json.JSONDecodeError:
            # Corrupted session file - try to delete it and start fresh
            print(f"[WARN] Corrupted session file detected, resetting: {data_file}")
            try:
                os.remove(data_file)
            except PermissionError:
                # File is locked, wait and retry
                import time
                time.sleep(retry_delay)
                continue
            return default_data
        except PermissionError:
            # File is locked by another process, wait and retry
            import time
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            else:
                print(f"[ERROR] Could not access session file after {max_retries} attempts: {data_file}")
                return default_data
        except Exception as e:
            print(f"[ERROR] Unexpected error loading session data: {e}")
            return default_data

    return default_data

def save_session_data(data):
    """Save session data to file with retry logic for Windows file locking"""
    session_folder = get_session_folder()
    data_file = os.path.join(session_folder, 'session_data.json')
    temp_file = data_file + '.tmp'

    # Retry logic for Windows file locking issues
    max_retries = 5
    retry_delay = 0.1  # 100ms

    for attempt in range(max_retries):
        try:
            # Write to temp file first, then rename (atomic operation)
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, default=str)

            # Try to replace the original file
            try:
                if os.path.exists(data_file):
                    os.remove(data_file)
                os.rename(temp_file, data_file)
                return  # Success
            except PermissionError:
                # Original file is locked, wait and retry
                import time
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                    continue
                else:
                    # Last resort: try direct write
                    with open(data_file, 'w', encoding='utf-8') as f:
                        json.dump(data, f, default=str)
                    # Clean up temp file
                    if os.path.exists(temp_file):
                        try:
                            os.remove(temp_file)
                        except:
                            pass
                    return
        except PermissionError:
            # File is locked by another process, wait and retry
            import time
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            else:
                print(f"[ERROR] Could not save session file after {max_retries} attempts: {data_file}")
                raise
        except Exception as e:
            print(f"[ERROR] Unexpected error saving session data: {e}")
            # Clean up temp file on error
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except:
                    pass
            raise


# ==================== ROUTES ====================

@app.route('/')
def index():
    """Dashboard / Home page"""
    session_data = load_session_data()
    return render_template('index.html', data=session_data)


@app.route('/upload-gl', methods=['GET', 'POST'])
def upload_gl():
    """Step 1: Upload General Ledger"""
    if request.method == 'POST':
        if 'gl_file' not in request.files:
            flash('No file selected', 'error')
            return redirect(request.url)

        file = request.files['gl_file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            session_folder = get_session_folder()
            filepath = os.path.join(session_folder, filename)
            file.save(filepath)

            parser = GLParser()
            try:
                transactions = parser.parse(filepath)

                # Issue 3: Check for empty GL file - provide more details and option to manually map
                if not transactions:
                    # Save file for manual mapping
                    session_data = load_session_data()
                    session_data['temp_gl_file'] = filename
                    save_session_data(session_data)

                    # Try to give user more context about the file
                    try:
                        file_ext = filepath.rsplit('.', 1)[-1].lower()
                        if file_ext in ['xlsx', 'xls']:
                            df = pd.read_excel(filepath, sheet_name=0)
                        else:
                            df = pd.read_csv(filepath)
                        cols_info = f"Columns found: {', '.join(str(c) for c in df.columns[:10])}"
                        if len(df.columns) > 10:
                            cols_info += f"... ({len(df.columns)} total)"
                        rows_info = f"Rows: {len(df)}"
                        flash(f'GL file contains 0 recognized transactions. {rows_info}. {cols_info}. You can manually map columns below or try a different file.', 'warning')
                    except:
                        flash('GL file contains 0 transactions. You can try manually mapping columns.', 'warning')
                    return redirect(url_for('column_mapping'))

                session_data = load_session_data()
                session_data['gl_uploaded'] = True
                session_data['gl_file'] = filename
                session_data['gl_transactions'] = transactions
                session_data['total_transactions'] = len(transactions)
                save_session_data(session_data)

                flash(f'Successfully uploaded {len(transactions)} transactions', 'success')
                return redirect(url_for('filter_transactions'))
            except Exception as e:
                flash(f'Error parsing file: {str(e)}', 'error')
                return redirect(request.url)
        else:
            flash('Invalid file type. Please upload Excel or CSV file.', 'error')
            return redirect(request.url)

    return render_template('upload_gl.html')


@app.route('/assign-gl-codes', methods=['GET', 'POST'])
def assign_gl_codes():
    """Step 2: Assign GL Codes (if missing)"""
    session_data = load_session_data()
    
    if not session_data.get('gl_uploaded'):
        flash('Please upload GL file first', 'warning')
        return redirect(url_for('upload_gl'))
    
    transactions = session_data.get('gl_transactions', [])
    gl_codes = load_gl_codes()
    
    assigner = GLCodeAssigner()
    transactions_with_status = assigner.check_gl_codes(transactions)
    
    if request.method == 'POST':
        updated_transactions = []
        for i, trans in enumerate(transactions):
            gl_code = request.form.get(f'gl_code_{i}')
            if gl_code:
                trans['assigned_gl_code'] = gl_code
                trans['gl_code_source'] = 'manual'
            updated_transactions.append(trans)
        
        session_data['gl_transactions'] = updated_transactions
        save_session_data(session_data)
        
        flash('GL codes assigned successfully', 'success')
        return redirect(url_for('filter_transactions'))
    
    for trans in transactions_with_status:
        if not trans.get('has_gl_code'):
            suggestion = assigner.suggest_gl_code(trans, gl_codes)
            trans['ai_suggestion'] = suggestion
    
    return render_template('assign_gl_codes.html', 
                         transactions=transactions_with_status,
                         gl_codes=gl_codes)


@app.route('/filter-transactions', methods=['GET', 'POST'])
def filter_transactions():
    """Step 3: Filter transactions by amount and GL code"""
    session_data = load_session_data()

    if not session_data.get('gl_uploaded'):
        flash('Please upload GL file first', 'warning')
        return redirect(url_for('upload_gl'))

    transactions = session_data.get('gl_transactions', [])

    # Issue 3: Check for empty GL file
    if not transactions:
        flash('GL file contains 0 transactions. Please upload a valid GL file with transaction data.', 'error')
        return redirect(url_for('upload_gl'))

    # Get filter parameters with defaults
    # Default to $5000 for federal grant compliance (2 CFR 200.313)
    # IRS de minimis safe harbor: $2,500 (without AFS) or $5,000 (with AFS)
    min_amount = float(request.form.get('min_amount', 5000))
    gl_code_start = request.form.get('gl_code_start', '')
    gl_code_end = request.form.get('gl_code_end', '')
    date_from = request.form.get('date_from', '')
    date_to = request.form.get('date_to', '')
    vendor_filter = request.form.get('vendor_filter', '')
    keyword_filter = request.form.get('keyword_filter', '')
    exclude_keywords_filter = request.form.get('exclude_keywords_filter', '')
    # Smart filtering is ON by default for better capital asset detection accuracy
    # User can uncheck the box to disable if they want broader results
    use_smart_filtering = request.form.get('use_smart_filtering', 'on') != 'off'
    selected_gl_codes = request.form.getlist('selected_gl_codes')
    # New: GL codes selected from uploaded data (primary filter)
    # Handle both comma-separated string (from hidden field) and list (from checkboxes)
    selected_data_gl_codes_raw = request.form.get('selected_data_gl_codes', '')
    if selected_data_gl_codes_raw and ',' in selected_data_gl_codes_raw:
        # Comma-separated string from hidden field
        selected_data_gl_codes = [code.strip() for code in selected_data_gl_codes_raw.split(',') if code.strip()]
    else:
        # Try getlist for backward compatibility with multiple checkboxes
        selected_data_gl_codes = request.form.getlist('selected_data_gl_codes')
        if not selected_data_gl_codes and selected_data_gl_codes_raw:
            # Single value
            selected_data_gl_codes = [selected_data_gl_codes_raw]

    # Convert GL code range to int if provided
    gl_code_start_int = int(gl_code_start) if gl_code_start else None
    gl_code_end_int = int(gl_code_end) if gl_code_end else None

    if request.method == 'POST':
        detector = AssetDetector()

        # Combine GL codes: use data GL codes as primary, fall back to configured GL codes
        combined_gl_codes = selected_data_gl_codes if selected_data_gl_codes else selected_gl_codes

        # Debug logging for GL code filtering
        print(f"[FILTER] Raw GL codes from hidden field: '{selected_data_gl_codes_raw[:100] if selected_data_gl_codes_raw else 'empty'}'")
        print(f"[FILTER] Parsed GL codes count: {len(selected_data_gl_codes)}")
        print(f"[FILTER] Selected GL codes: {selected_data_gl_codes[:20] if selected_data_gl_codes else 'None'}{'...' if selected_data_gl_codes and len(selected_data_gl_codes) > 20 else ''}")
        print(f"[FILTER] Combined GL codes for filtering: {combined_gl_codes[:20] if combined_gl_codes else 'None'}{'...' if combined_gl_codes and len(combined_gl_codes) > 20 else ''}")

        filtered = detector.filter_transactions(
            transactions,
            min_amount=min_amount,
            gl_code_start=gl_code_start_int,
            gl_code_end=gl_code_end_int,
            date_from=date_from if date_from else None,
            date_to=date_to if date_to else None,
            vendor_filter=vendor_filter if vendor_filter else None,
            keyword_filter=keyword_filter if keyword_filter else None,
            exclude_keywords_filter=exclude_keywords_filter if exclude_keywords_filter else None,
            use_smart_filtering=use_smart_filtering,
            selected_gl_codes=combined_gl_codes if combined_gl_codes else None
        )

        # Debug: Log filtered results
        print(f"[FILTER] ========== FILTER RESULTS ==========")
        print(f"[FILTER] Total transactions in session: {len(transactions)}")
        print(f"[FILTER] Filtered transactions count: {len(filtered)}")
        if filtered:
            sample_gls = set()
            for t in filtered[:100]:
                gl = t.get('gl_code', '')
                if gl:
                    # Extract numeric part of GL code
                    gl_str = str(gl)
                    gl_digits = ''.join(c for c in gl_str if c.isdigit())[:5]
                    sample_gls.add(gl_digits if gl_digits else gl_str)
            print(f"[FILTER] Unique GL codes in filtered results: {sorted(list(sample_gls))}")
            # Check if any GL code doesn't match selection
            if combined_gl_codes:
                unexpected_gls = sample_gls - set(combined_gl_codes)
                if unexpected_gls:
                    print(f"[FILTER] WARNING: Unexpected GL codes found: {unexpected_gls}")
        print(f"[FILTER] ========================================")

        # Helper function to check if transaction GL matches selected codes
        # Enhanced to handle 4-digit, 5-digit, 6-digit GL codes and codes with letters
        def gl_matches_selection(trans, selected_codes):
            """
            Match GL codes supporting various formats and digit lengths.

            This function handles:
            - 4-digit codes: 5010, 1802
            - 5-digit codes: 50100 (also matches 5010 via division)
            - 6-digit codes: 501000 (also matches 5010 via division)
            - Codes with letters: 5010A, 1802-B (alphanumeric suffix preserved)
            - Prefix matching: 18 matches 1802, 1810, etc.

            Conversion rules:
            - 5-digit >= 10000: also check code // 10
            - 6-digit >= 100000: also check code // 100 and code // 10
            - Always check first 2, 3, 4 digits for prefix matching
            """
            if not selected_codes:
                return True  # No filter = include all

            gl = str(trans.get('gl_code', '')).strip()
            if not gl:
                return False

            # Extract numeric prefix and any letter suffix
            gl_digits = ''.join(c for c in gl if c.isdigit())[:6]  # Up to 6 digits
            gl_letters = ''.join(c for c in gl if c.isalpha()).upper()[:2]  # Up to 2 letters

            if not gl_digits:
                return False

            # Create variants for matching
            variants = {gl_digits}

            # Add alphanumeric variant if there are letters
            if gl_letters:
                variants.add(f"{gl_digits}{gl_letters}")

            try:
                gl_int = int(gl_digits)
                # 5-digit conversion: 50100 -> 5010
                if gl_int >= 10000:
                    variants.add(str(gl_int // 10))
                # 6-digit conversion: 501000 -> 50100 -> 5010
                if gl_int >= 100000:
                    variants.add(str(gl_int // 100))

                # Add prefix variants (first 2, 3, 4 digits)
                if len(gl_digits) >= 4:
                    variants.add(gl_digits[:4])
                if len(gl_digits) >= 3:
                    variants.add(gl_digits[:3])
                if len(gl_digits) >= 2:
                    variants.add(gl_digits[:2])
            except:
                pass

            # Normalize selected codes the same way
            selected_normalized = set()
            for sel in selected_codes:
                sel_clean = sel.strip()
                sel_digits = ''.join(c for c in sel_clean if c.isdigit())[:6]
                sel_letters = ''.join(c for c in sel_clean if c.isalpha()).upper()[:2]

                if sel_digits:
                    selected_normalized.add(sel_digits)
                    if sel_letters:
                        selected_normalized.add(f"{sel_digits}{sel_letters}")
                    try:
                        sel_int = int(sel_digits)
                        if sel_int >= 10000:
                            selected_normalized.add(str(sel_int // 10))
                        if sel_int >= 100000:
                            selected_normalized.add(str(sel_int // 100))
                    except:
                        pass

            return bool(variants & selected_normalized)

        # ==================== AGGREGATION LOGIC (SOP Requirement) ====================
        # Find multiple payments to same vendor that together exceed threshold
        # Per SOP: "Multiple payments totaling > $5,000" should be flagged
        # NOTE: Only aggregate transactions that match the selected GL codes
        # DISABLED: Aggregation was causing small transactions to appear in results
        # To re-enable, set enable_aggregation = True below
        enable_aggregation = False  # Set to True to enable aggregation of small transactions
        aggregated_groups = []
        try:
            if ENHANCED_MODULES and enable_aggregation:
                from modules.aggregator import TransactionAggregator
                aggregator = TransactionAggregator(vendor_match_threshold=80, date_range_days=90)

                # Find transactions below threshold that could be aggregated
                # IMPORTANT: Only include transactions that match selected GL codes
                below_threshold = [
                    t for t in transactions
                    if float(t.get('amount', 0) or 0) < min_amount
                    and gl_matches_selection(t, combined_gl_codes)
                ]
                aggregated_groups = aggregator.aggregate(below_threshold, min_amount=min_amount)

                # Add aggregated transactions to filtered list if not already included
                for group in aggregated_groups:
                    for trans in group.get('transactions', []):
                        trans['is_aggregated'] = True
                        trans['aggregation_group'] = group['group_key']
                        trans['aggregation_total'] = group['total_amount']
                        trans['aggregation_count'] = group['transaction_count']
                        # Add to filtered if not already there
                        if trans not in filtered:
                            filtered.append(trans)

                if aggregated_groups:
                    print(f"[AGGREGATION] Found {len(aggregated_groups)} groups with combined total >= ${min_amount:,.0f}")
        except Exception as e:
            print(f"[WARN] Aggregation skipped: {e}")

        # ==================== DELETION DETECTION (SOP Requirement) ====================
        # Detect asset deletions: sales, retirements, write-offs, disposals
        # Per SOP: "Check for deletions that should trigger depreciation updates"
        # NOTE: Only detect deletions for transactions that match selected GL codes
        deletion_transactions = []
        try:
            # Filter transactions to only those matching selected GL codes before deletion detection
            gl_filtered_transactions = transactions
            if combined_gl_codes:
                gl_filtered_transactions = [
                    t for t in transactions
                    if gl_matches_selection(t, combined_gl_codes)
                ]

            deletion_transactions = detector.detect_deletions(gl_filtered_transactions)
            for trans in deletion_transactions:
                trans['requires_depreciation_review'] = True
                # Add to filtered if significant amount and not already there
                if float(trans.get('amount', 0) or 0) >= min_amount and trans not in filtered:
                    filtered.append(trans)
            if deletion_transactions:
                print(f"[DELETION] Found {len(deletion_transactions)} potential asset deletions")
        except Exception as e:
            print(f"[WARN] Deletion detection skipped: {e}")

        session_data['filtered_transactions'] = filtered
        session_data['aggregated_groups'] = aggregated_groups
        session_data['deletion_transactions'] = deletion_transactions
        filter_settings = {
            'min_amount': min_amount,
            'gl_code_start': gl_code_start,
            'gl_code_end': gl_code_end,
            'date_from': date_from,
            'date_to': date_to,
            'vendor_filter': vendor_filter,
            'keyword_filter': keyword_filter,
            'exclude_keywords_filter': exclude_keywords_filter,
            'use_smart_filtering': use_smart_filtering,
            'selected_gl_codes': selected_gl_codes,
            'selected_data_gl_codes': selected_data_gl_codes,
            'aggregation_enabled': True,
            'deletion_detection_enabled': True
        }
        session_data['filter_settings'] = filter_settings
        save_session_data(session_data)

        # AUDIT LOG: Record GL code filtering action for compliance
        try:
            audit_logger.log_filter_applied(
                user=session.get('user', 'anonymous'),
                project_id=get_session_id(),
                filter_settings={
                    'min_amount': min_amount,
                    'gl_codes_selected': len(combined_gl_codes) if combined_gl_codes else 0,
                    'gl_codes_list': combined_gl_codes[:20] if combined_gl_codes else [],  # First 20 for log readability
                    'smart_filtering': use_smart_filtering,
                    'date_from': date_from,
                    'date_to': date_to,
                    'total_transactions': len(transactions),
                    'aggregated_groups': len(aggregated_groups),
                    'deletion_detections': len(deletion_transactions)
                },
                result_count=len(filtered),
                session_id=get_session_id()
            )
        except Exception as e:
            print(f"[AUDIT] Failed to log filter action: {e}")

        agg_msg = f" (including {len(aggregated_groups)} aggregated groups)" if aggregated_groups else ""
        del_msg = f", {len(deletion_transactions)} deletions" if deletion_transactions else ""
        flash(f'Found {len(filtered)} potential capital assets{agg_msg}{del_msg}', 'success')
        return redirect(url_for('upload_documents'))

    # Load GL codes for reference
    gl_codes = load_gl_codes()

    # Load capital keywords for auto-selection
    capital_keywords = load_capital_keywords()

    # Extract unique GL codes from uploaded transactions (from the GL code column)
    # Also extract account names from the data for display
    unique_gl_codes_from_data = {}  # Dict: {gl_code: {'name': account_name, 'auto_select': bool}}
    for trans in transactions:
        gl_code = trans.get('gl_code') or trans.get('assigned_gl_code') or ''
        if gl_code:
            # Extract numeric part if mixed
            match = re.match(r'^(\d+)', str(gl_code))
            if match:
                code = match.group(1)
                # Get account name from transaction if not already stored
                if code not in unique_gl_codes_from_data:
                    account_name = trans.get('account', '') or ''

                    # Determine if this GL code should be auto-selected based on keywords
                    name_lower = account_name.lower()

                    # Check if name contains any capital keywords
                    has_capital_keyword = any(kw in name_lower for kw in capital_keywords['capital'])

                    # Check if name contains any exclude keywords (override capital)
                    has_exclude_keyword = any(kw in name_lower for kw in capital_keywords['exclude'])

                    # Auto-select if has capital keyword but NOT exclude keyword
                    auto_select = has_capital_keyword and not has_exclude_keyword

                    unique_gl_codes_from_data[code] = {
                        'name': account_name,
                        'auto_select': auto_select
                    }

    # Sort: Auto-selected GL codes first (sorted numerically), then unselected (sorted numerically)
    auto_selected = [(code, data['name'], True) for code, data in unique_gl_codes_from_data.items() if data['auto_select']]
    not_selected = [(code, data['name'], False) for code, data in unique_gl_codes_from_data.items() if not data['auto_select']]

    # Sort each group numerically
    auto_selected.sort(key=lambda x: int(x[0]) if x[0].isdigit() else 0)
    not_selected.sort(key=lambda x: int(x[0]) if x[0].isdigit() else 0)

    # Combine: auto-selected at top, unselected at bottom
    # Format: list of tuples (code, name, auto_select)
    unique_gl_codes_from_data = auto_selected + not_selected

    # Get GL code settings from column mapping (if available)
    gl_code_settings = session_data.get('gl_code_settings', {
        'use_gl_code_filter': True,
        'gl_range_start': 50000,
        'gl_range_end': 99999
    })

    return render_template('filter_transactions.html',
                           transactions=transactions,
                           total_count=len(transactions),
                           min_amount=min_amount,
                           gl_code_start=gl_code_start,
                           gl_code_end=gl_code_end,
                           date_from=date_from,
                           date_to=date_to,
                           vendor_filter=vendor_filter,
                           keyword_filter=keyword_filter,
                           exclude_keywords_filter=exclude_keywords_filter,
                           use_smart_filtering=use_smart_filtering,
                           selected_gl_codes=selected_gl_codes,
                           gl_codes=gl_codes,
                           unique_gl_codes_from_data=unique_gl_codes_from_data,
                           gl_code_settings=gl_code_settings,
                           capital_keywords=capital_keywords['capital'])


@app.route('/upload-documents', methods=['GET', 'POST'])
def upload_documents():
    """Step 4: Upload Invoices (with history retention)"""
    session_data = load_session_data()

    if not session_data.get('filtered_transactions'):
        flash('Please filter transactions first', 'warning')
        return redirect(url_for('filter_transactions'))

    filtered_transactions = session_data.get('filtered_transactions', [])

    # Get existing invoice history
    invoice_history = session_data.get('invoice_history', [])

    if request.method == 'POST':
        session_folder = get_session_folder()
        invoices_folder = os.path.join(session_folder, 'invoices')
        os.makedirs(invoices_folder, exist_ok=True)

        invoice_files = request.files.getlist('invoices')
        new_invoices = []
        for file in invoice_files:
            if file and file.filename and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Add timestamp to filename to avoid overwriting
                base, ext = os.path.splitext(filename)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                unique_filename = f"{base}_{timestamp}{ext}"
                filepath = os.path.join(invoices_folder, unique_filename)
                file.save(filepath)
                new_invoices.append({
                    'filename': unique_filename,
                    'original_filename': filename,
                    'filepath': filepath,
                    'uploaded_at': datetime.now().isoformat(),
                    'matched': False,
                    'vendor': None,
                    'amount': None
                })

        # Append to history (don't replace)
        invoice_history.extend(new_invoices)
        session_data['invoice_history'] = invoice_history

        # Also set invoices for validation (includes all history)
        session_data['invoices'] = invoice_history
        session_data['bank_statements'] = []  # Not using bank statements anymore
        save_session_data(session_data)

        log_audit_action('invoice_upload', {
            'new_files': len(new_invoices),
            'total_files': len(invoice_history)
        })

        flash(f'Uploaded {len(new_invoices)} invoices. Total: {len(invoice_history)} invoices in pool.', 'success')
        return redirect(url_for('validate_assets'))

    return render_template('upload_documents.html',
                         filtered_transactions=filtered_transactions,
                         transaction_count=len(filtered_transactions),
                         invoice_history=invoice_history)


@app.route('/validate-assets', methods=['GET', 'POST'])
def validate_assets():
    """Step 5: Validate assets - FAST"""
    session_data = load_session_data()
    
    if not session_data.get('filtered_transactions'):
        flash('Please filter transactions first', 'warning')
        return redirect(url_for('filter_transactions'))
    
    filtered_transactions = session_data.get('filtered_transactions', [])
    invoices = session_data.get('invoices', [])
    bank_statements = session_data.get('bank_statements', [])
    
    # Process invoices (use cached processor)
    processor = get_processor()
    invoice_data = []
    for inv in invoices:
        try:
            extracted = processor.extract_data(inv['filepath'])
            extracted['filename'] = inv['filename']
            extracted['matched'] = False
            invoice_data.append(extracted)
        except Exception as e:
            invoice_data.append({
                'filename': inv['filename'],
                'error': str(e),
                'matched': False
            })
    
    # Validate (use cached validator - NO AI)
    validator = get_validator()
    validation_results = validator.validate_transactions(
        filtered_transactions,
        invoice_data,
        bank_statements
    )
    
    # Mark matched invoices
    for result in validation_results:
        if result.get('invoice_match') and result.get('invoice_file'):
            for inv in invoice_data:
                if inv.get('filename') == result.get('invoice_file'):
                    inv['matched'] = True
    
    session_data['validation_results'] = validation_results
    session_data['invoice_data'] = invoice_data
    save_session_data(session_data)

    validated_count = sum(1 for v in validation_results if v['status'] == 'VALIDATED')
    partial_count = sum(1 for v in validation_results if v['status'] == 'PARTIAL')
    unvalidated_count = sum(1 for v in validation_results if v['status'] == 'UNVALIDATED')

    # Sort validation results: VALIDATED at top, PARTIAL in middle, UNVALIDATED at bottom
    status_order = {'VALIDATED': 0, 'PARTIAL': 1, 'UNVALIDATED': 2}
    validation_results_sorted = sorted(
        validation_results,
        key=lambda x: status_order.get(x.get('status', 'UNVALIDATED'), 2)
    )

    if request.method == 'POST':
        for i, result in enumerate(validation_results):
            manual_status = request.form.get(f'status_{i}')
            manual_comment = request.form.get(f'comment_{i}')
            if manual_status:
                validation_results[i]['manual_status'] = manual_status
            if manual_comment:
                validation_results[i]['reviewer_comment'] = manual_comment
        
        session_data['validation_results'] = validation_results
        save_session_data(session_data)
        
        flash('Validation updated', 'success')
        return redirect(url_for('final_output'))
    
    return render_template('validate_assets.html',
                         results=validation_results_sorted,
                         invoices=invoice_data,
                         bank_statements=bank_statements,
                         validated_count=validated_count,
                         partial_count=partial_count,
                         unvalidated_count=unvalidated_count,
                         total_count=len(validation_results))


@app.route('/final-output', methods=['GET', 'POST'])
def final_output():
    """Step 6: Generate final capital asset list"""
    session_data = load_session_data()
    
    if not session_data.get('validation_results'):
        flash('Please validate assets first', 'warning')
        return redirect(url_for('validate_assets'))
    
    validation_results = session_data.get('validation_results', [])
    
    capital_assets = []
    for result in validation_results:
        final_status = result.get('manual_status') or result.get('status')
        if final_status in ['VALIDATED', 'APPROVED']:
            capital_assets.append(result)
    
    session_data['capital_assets'] = capital_assets
    save_session_data(session_data)
    
    total_value = sum(float(asset.get('amount', 0) or 0) for asset in capital_assets)
    
    return render_template('final_output.html',
                         capital_assets=capital_assets,
                         all_results=validation_results,
                         total_assets=len(capital_assets),
                         total_value=total_value)


@app.route('/export/<export_type>')
def export_data(export_type):
    """Export data in various formats"""
    session_data = load_session_data()
    session_folder = get_session_folder()
    
    exporter = ExportHandler(app.config['OUTPUT_FOLDER'])
    
    if export_type == 'review_excel':
        results = session_data.get('validation_results', [])
        filepath = exporter.export_review_excel(results, session_folder)
        return send_file(filepath, as_attachment=True)
    
    elif export_type == 'capital_assets':
        assets = session_data.get('capital_assets', [])
        filepath = exporter.export_capital_assets(assets, session_folder)
        return send_file(filepath, as_attachment=True)
    
    elif export_type == 'full_report':
        filepath = exporter.export_full_report(session_data, session_folder)
        return send_file(filepath, as_attachment=True)
    
    elif export_type == 'zip_all':
        memory_file = BytesIO()
        
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            results = session_data.get('validation_results', [])
            assets = session_data.get('capital_assets', [])
            
            if assets:
                assets_path = exporter.export_capital_assets(assets, session_folder)
                zf.write(assets_path, 'Capital_Assets_Final.xlsx')
            
            if results:
                review_path = exporter.export_review_excel(results, session_folder)
                zf.write(review_path, 'Capital_Asset_Review.xlsx')
            
            full_path = exporter.export_full_report(session_data, session_folder)
            zf.write(full_path, 'Full_Report.xlsx')
        
        memory_file.seek(0)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        return send_file(
            memory_file,
            mimetype='application/zip',
            as_attachment=True,
            download_name=f'Capital_Addition_Reports_{timestamp}.zip'
        )
    
    flash('Invalid export type', 'error')
    return redirect(url_for('final_output'))


@app.route('/api/suggest-gl-code', methods=['POST'])
def api_suggest_gl_code():
    """API endpoint for GL code suggestion"""
    data = request.json
    description = data.get('description', '')
    amount = data.get('amount', 0)
    
    gl_codes = load_gl_codes()
    assigner = GLCodeAssigner()
    
    suggestion = assigner.suggest_gl_code({
        'description': description,
        'amount': amount
    }, gl_codes)
    
    return jsonify(suggestion or {})


@app.route('/api/preview-filter', methods=['POST'])
def api_preview_filter():
    """API endpoint to preview filter results"""
    session_data = load_session_data()
    transactions = session_data.get('gl_transactions', [])

    data = request.json
    # Default to $1000 instead of $5000 to be less restrictive
    min_amount = float(data.get('min_amount', 1000))
    gl_code_start = data.get('gl_code_start', '')
    gl_code_end = data.get('gl_code_end', '')
    date_from = data.get('date_from', '')
    date_to = data.get('date_to', '')
    vendor_filter = data.get('vendor_filter', '')
    keyword_filter = data.get('keyword_filter', '')
    exclude_keywords_filter = data.get('exclude_keywords_filter', '')
    # Smart filtering OFF by default to be less aggressive
    use_smart_filtering = data.get('use_smart_filtering', False)
    selected_gl_codes = data.get('selected_gl_codes', [])
    # GL codes selected from uploaded data (primary filter - based on GL Code column)
    selected_data_gl_codes = data.get('selected_data_gl_codes', [])

    # Convert GL code range to int if provided
    gl_code_start_int = int(gl_code_start) if gl_code_start else None
    gl_code_end_int = int(gl_code_end) if gl_code_end else None

    # Combine GL codes: use data GL codes as primary, fall back to configured GL codes
    combined_gl_codes = selected_data_gl_codes if selected_data_gl_codes else selected_gl_codes

    detector = AssetDetector()
    filtered = detector.filter_transactions(
        transactions,
        min_amount=min_amount,
        gl_code_start=gl_code_start_int,
        gl_code_end=gl_code_end_int,
        date_from=date_from if date_from else None,
        date_to=date_to if date_to else None,
        vendor_filter=vendor_filter if vendor_filter else None,
        keyword_filter=keyword_filter if keyword_filter else None,
        exclude_keywords_filter=exclude_keywords_filter if exclude_keywords_filter else None,
        use_smart_filtering=use_smart_filtering,
        selected_gl_codes=combined_gl_codes if combined_gl_codes else None
    )

    return jsonify({
        'count': len(filtered),
        'total_value': sum(float(t.get('amount', 0) or 0) for t in filtered)
    })


# ==================== GL CODE MANAGEMENT API (Issue 1) ====================

def save_gl_codes(gl_codes):
    """Save GL codes to JSON file"""
    gl_codes_path = os.path.join(DATA_FOLDER, 'gl_codes.json')
    with open(gl_codes_path, 'w') as f:
        json.dump(gl_codes, f, indent=4)


@app.route('/api/gl-codes', methods=['GET'])
def api_get_gl_codes():
    """Get all GL codes"""
    gl_codes = load_gl_codes()
    return jsonify(gl_codes)


@app.route('/api/gl-codes', methods=['POST'])
def api_add_gl_code():
    """Add a new GL code"""
    data = request.json
    code = str(data.get('code', '')).strip()
    name = data.get('name', '').strip()
    category = data.get('category', '').strip()
    is_capital = data.get('is_capital', True)

    if not code or not name:
        return jsonify({'error': 'Code and name are required'}), 400

    gl_codes = load_gl_codes()

    if code in gl_codes:
        return jsonify({'error': f'GL code {code} already exists'}), 400

    gl_codes[code] = {
        'code': code,
        'name': name,
        'category': category or 'Other',
        'is_capital': is_capital
    }

    save_gl_codes(gl_codes)
    return jsonify({'success': True, 'gl_code': gl_codes[code]})


@app.route('/api/gl-codes/<code>', methods=['PUT'])
def api_update_gl_code(code):
    """Update an existing GL code"""
    data = request.json
    name = data.get('name', '').strip()
    category = data.get('category', '').strip()
    is_capital = data.get('is_capital', True)

    if not name:
        return jsonify({'error': 'Name is required'}), 400

    gl_codes = load_gl_codes()

    if code not in gl_codes:
        return jsonify({'error': f'GL code {code} not found'}), 404

    gl_codes[code] = {
        'code': code,
        'name': name,
        'category': category or gl_codes[code].get('category', 'Other'),
        'is_capital': is_capital
    }

    save_gl_codes(gl_codes)
    return jsonify({'success': True, 'gl_code': gl_codes[code]})


@app.route('/api/gl-codes/<code>', methods=['DELETE'])
def api_delete_gl_code(code):
    """Delete a GL code"""
    gl_codes = load_gl_codes()

    if code not in gl_codes:
        return jsonify({'error': f'GL code {code} not found'}), 404

    deleted = gl_codes.pop(code)
    save_gl_codes(gl_codes)
    return jsonify({'success': True, 'deleted': deleted})


# ==================== FEATURE 1: COLUMN MAPPING ====================

@app.route('/column-mapping', methods=['GET', 'POST'])
def column_mapping():
    """Manual column mapping when auto-detection fails"""
    session_data = load_session_data()
    session_folder = get_session_folder()

    # Get the uploaded file info
    temp_file = session_data.get('temp_gl_file')
    if not temp_file:
        flash('No file to map. Please upload a GL file first.', 'warning')
        return redirect(url_for('upload_gl'))

    filepath = os.path.join(session_folder, temp_file)
    if not os.path.exists(filepath):
        flash('File not found. Please upload again.', 'error')
        return redirect(url_for('upload_gl'))

    # Read the file to get columns
    file_ext = filepath.rsplit('.', 1)[-1].lower()
    try:
        if file_ext in ['xlsx', 'xls']:
            df = pd.read_excel(filepath, sheet_name=0, nrows=100)
        else:
            df = pd.read_csv(filepath, nrows=100)
    except Exception as e:
        flash(f'Error reading file: {str(e)}', 'error')
        return redirect(url_for('upload_gl'))

    columns = [str(col).strip() for col in df.columns]

    # Get sample data for each column
    sample_data = {}
    for col in columns:
        sample_val = df[col].dropna().head(1)
        sample_data[col] = str(sample_val.iloc[0]) if len(sample_val) > 0 else ''

    # Try auto-detection for initial mapping
    parser = GLParser()
    df_clean = df.copy()
    df_clean.columns = columns
    detected_mapping = parser._identify_columns(df_clean)
    detected_mapping = {k: v for k, v in detected_mapping.items() if v is not None}

    if request.method == 'POST':
        # Get user mapping
        user_mapping = {
            'date': request.form.get('date_col'),
            'amount': request.form.get('amount_col'),
            'debit': request.form.get('debit_col'),
            'credit': request.form.get('credit_col'),
            'trans_no': request.form.get('trans_no_col'),
            'description': request.form.get('description_col'),
            'vendor': request.form.get('vendor_col'),
            'gl_code': request.form.get('gl_code_col'),
            'trans_code': request.form.get('trans_code_col'),
            'account': request.form.get('account_col'),
            'memo': request.form.get('memo_col')
        }

        # Get GL code filter settings
        gl_code_settings = {
            'use_gl_code_filter': request.form.get('use_gl_code_filter') == 'on',
            'use_both_codes': request.form.get('use_both_codes') == 'on',
            'gl_range_start': int(request.form.get('gl_range_start', 50000) or 50000),
            'gl_range_end': int(request.form.get('gl_range_end', 99999) or 99999)
        }

        # Parse with custom mapping
        transactions = parse_with_mapping(filepath, user_mapping, gl_code_settings)

        if not transactions:
            flash('Could not extract transactions with this mapping. Please verify column selections.', 'error')
            return redirect(request.url)

        session_data['gl_uploaded'] = True
        session_data['gl_file'] = temp_file
        session_data['gl_transactions'] = transactions
        session_data['total_transactions'] = len(transactions)
        session_data['custom_mapping'] = user_mapping
        session_data['gl_code_settings'] = gl_code_settings
        del session_data['temp_gl_file']
        save_session_data(session_data)

        flash(f'Successfully mapped and imported {len(transactions)} transactions', 'success')
        return redirect(url_for('assign_gl_codes'))

    return render_template('column_mapping.html',
                         filename=temp_file,
                         columns=columns,
                         row_count=len(df),
                         detected_mapping=detected_mapping,
                         sample_data=sample_data)


def parse_with_mapping(filepath, mapping, gl_code_settings=None):
    """Parse file with custom column mapping

    Args:
        filepath: Path to the GL file
        mapping: Column mapping dictionary
        gl_code_settings: GL code filter settings including:
            - use_gl_code_filter: Apply capital asset rule (50000-99999)
            - use_both_codes: Use both GL Code and Transaction Code columns
            - gl_range_start: Start of capital asset GL code range (default 50000)
            - gl_range_end: End of capital asset GL code range (default 99999)
    """
    import re

    if gl_code_settings is None:
        gl_code_settings = {
            'use_gl_code_filter': True,
            'use_both_codes': False,
            'gl_range_start': 50000,
            'gl_range_end': 99999
        }

    file_ext = filepath.rsplit('.', 1)[-1].lower()
    try:
        if file_ext in ['xlsx', 'xls']:
            df = pd.read_excel(filepath, sheet_name=0)
        else:
            df = pd.read_csv(filepath)
    except:
        return []

    transactions = []
    for idx, row in df.iterrows():
        trans = {'row_index': idx}

        # Transaction number
        if mapping.get('trans_no'):
            trans['trans_no'] = str(row.get(mapping['trans_no'], '')).strip()
        else:
            trans['trans_no'] = f"T{idx+1}"

        # Date
        if mapping.get('date'):
            try:
                date_val = row[mapping['date']]
                if pd.notna(date_val):
                    trans['date'] = pd.to_datetime(date_val).strftime('%Y-%m-%d')
                else:
                    trans['date'] = ''
            except:
                trans['date'] = str(row.get(mapping['date'], ''))
        else:
            trans['date'] = ''

        # Vendor
        trans['vendor'] = str(row.get(mapping.get('vendor', ''), '')).strip() if mapping.get('vendor') else ''

        # Description
        trans['description'] = str(row.get(mapping.get('description', ''), '')).strip() if mapping.get('description') else ''
        if not trans['description'] and mapping.get('memo'):
            trans['description'] = str(row.get(mapping['memo'], '')).strip()

        # Account
        trans['account'] = str(row.get(mapping.get('account', ''), '')).strip() if mapping.get('account') else ''

        # GL Code - Primary column
        gl_code = None
        trans_code = None

        if mapping.get('gl_code'):
            gl_val = row.get(mapping['gl_code'], '')
            if pd.notna(gl_val):
                gl_code = str(gl_val).strip()
                # Try to extract numeric part if it's mixed
                gl_match = re.match(r'^(\d+)', gl_code)
                if gl_match:
                    gl_code = gl_match.group(1)

        # Transaction Code - Secondary column (optional)
        if mapping.get('trans_code'):
            tc_val = row.get(mapping['trans_code'], '')
            if pd.notna(tc_val):
                trans_code = str(tc_val).strip()
                # Try to extract numeric part
                tc_match = re.match(r'^(\d+)', trans_code)
                if tc_match:
                    trans_code = tc_match.group(1)

        # Determine which code to use
        if gl_code_settings.get('use_both_codes'):
            # Use GL code if available, otherwise use trans_code
            trans['gl_code'] = gl_code or trans_code or ''
            trans['trans_code'] = trans_code or ''
            trans['has_gl_code'] = bool(gl_code or trans_code)
        else:
            # Only use GL code column
            trans['gl_code'] = gl_code or ''
            trans['trans_code'] = trans_code or ''
            trans['has_gl_code'] = bool(gl_code)

        # Check if GL code is in capital asset range (50000-99999)
        trans['is_capital_asset_range'] = False
        if trans['gl_code']:
            try:
                gl_code_int = int(trans['gl_code'])
                range_start = gl_code_settings.get('gl_range_start', 50000)
                range_end = gl_code_settings.get('gl_range_end', 99999)
                trans['is_capital_asset_range'] = range_start <= gl_code_int <= range_end
            except (ValueError, TypeError):
                pass

        # Amount
        amount = 0
        if mapping.get('debit') or mapping.get('credit'):
            debit = parse_amount(row.get(mapping.get('debit', ''), 0))
            credit = parse_amount(row.get(mapping.get('credit', ''), 0))
            amount = debit if debit > 0 else credit
        elif mapping.get('amount'):
            amount = abs(parse_amount(row.get(mapping['amount'], 0)))

        trans['amount'] = amount

        if trans.get('amount') or trans.get('description') or trans.get('vendor') or trans.get('date'):
            transactions.append(trans)

    return transactions


def parse_amount(value):
    """Parse amount value to float"""
    import re
    if pd.isna(value) or value == '':
        return 0
    if isinstance(value, (int, float)):
        return abs(float(value))
    value_str = str(value).strip()
    value_str = re.sub(r'[$,₹€£]', '', value_str)
    value_str = value_str.replace('(', '-').replace(')', '')
    try:
        return abs(float(value_str))
    except ValueError:
        return 0


@app.route('/api/preview-mapping', methods=['POST'])
def api_preview_mapping():
    """Preview data with custom column mapping"""
    session_data = load_session_data()
    session_folder = get_session_folder()
    temp_file = session_data.get('temp_gl_file')

    if not temp_file:
        return jsonify({'error': 'No file to preview'})

    filepath = os.path.join(session_folder, temp_file)
    data = request.json

    try:
        file_ext = filepath.rsplit('.', 1)[-1].lower()
        if file_ext in ['xlsx', 'xls']:
            df = pd.read_excel(filepath, sheet_name=0, nrows=10)
        else:
            df = pd.read_csv(filepath, nrows=10)

        # Build preview with mapped columns
        preview_cols = ['Trans #', 'Date', 'Vendor', 'Description', 'GL Code', 'Trans Code', 'Amount', 'Capital?']
        rows = []

        for idx, row in df.iterrows():
            gl_code_val = str(row.get(data.get('gl_code_col', ''), '')) if data.get('gl_code_col') else ''
            trans_code_val = str(row.get(data.get('trans_code_col', ''), '')) if data.get('trans_code_col') else ''

            # Check if in capital asset range (50000-99999)
            is_capital = ''
            code_to_check = gl_code_val or trans_code_val
            if code_to_check:
                try:
                    # Extract numeric part
                    import re
                    match = re.match(r'^(\d+)', code_to_check)
                    if match:
                        code_int = int(match.group(1))
                        if 50000 <= code_int <= 99999:
                            is_capital = 'Yes'
                except:
                    pass

            preview_row = {
                'Trans #': str(row.get(data.get('trans_no_col', ''), f'T{idx+1}')),
                'Date': str(row.get(data.get('date_col', ''), '')),
                'Vendor': str(row.get(data.get('vendor_col', ''), '')),
                'Description': str(row.get(data.get('description_col', ''), '')),
                'GL Code': gl_code_val,
                'Trans Code': trans_code_val,
                'Amount': '',
                'Capital?': is_capital
            }

            # Calculate amount
            if data.get('amount_col'):
                preview_row['Amount'] = str(row.get(data['amount_col'], ''))
            elif data.get('debit_col') or data.get('credit_col'):
                debit = row.get(data.get('debit_col', ''), 0) or 0
                credit = row.get(data.get('credit_col', ''), 0) or 0
                preview_row['Amount'] = str(debit if debit else credit)

            rows.append(preview_row)

        return jsonify({'columns': preview_cols, 'rows': rows})
    except Exception as e:
        return jsonify({'error': str(e)})


# ==================== FEATURE 2: FILTER PRESETS ====================

def load_filter_presets():
    """Load saved filter presets"""
    presets_path = os.path.join(DATA_FOLDER, 'filter_presets.json')
    if os.path.exists(presets_path):
        with open(presets_path, 'r') as f:
            return json.load(f)
    return {}


def save_filter_presets(presets):
    """Save filter presets"""
    presets_path = os.path.join(DATA_FOLDER, 'filter_presets.json')
    with open(presets_path, 'w') as f:
        json.dump(presets, f, indent=4)


@app.route('/api/filter-presets', methods=['GET'])
def api_get_filter_presets():
    """Get all filter presets"""
    presets = load_filter_presets()
    return jsonify(presets)


@app.route('/api/filter-presets', methods=['POST'])
def api_save_filter_preset():
    """Save a new filter preset"""
    data = request.json
    name = data.get('name', '').strip()

    if not name:
        return jsonify({'error': 'Preset name is required'}), 400

    presets = load_filter_presets()
    presets[name] = {
        'name': name,
        'min_amount': data.get('min_amount', 1000),
        'gl_code_start': data.get('gl_code_start', ''),
        'gl_code_end': data.get('gl_code_end', ''),
        'date_from': data.get('date_from', ''),
        'date_to': data.get('date_to', ''),
        'vendor_filter': data.get('vendor_filter', ''),
        'keyword_filter': data.get('keyword_filter', ''),
        'exclude_keywords_filter': data.get('exclude_keywords_filter', ''),
        'use_smart_filtering': data.get('use_smart_filtering', False),
        'selected_gl_codes': data.get('selected_gl_codes', []),
        'created_at': datetime.now().isoformat()
    }
    save_filter_presets(presets)
    return jsonify({'success': True, 'preset': presets[name]})


@app.route('/api/filter-presets/<name>', methods=['DELETE'])
def api_delete_filter_preset(name):
    """Delete a filter preset"""
    presets = load_filter_presets()
    if name in presets:
        del presets[name]
        save_filter_presets(presets)
        return jsonify({'success': True})
    return jsonify({'error': 'Preset not found'}), 404


# ==================== FEATURE 5: GL CODE IMPORT/EXPORT ====================

@app.route('/api/gl-codes/export', methods=['GET'])
def api_export_gl_codes():
    """Export GL codes as JSON file"""
    gl_codes = load_gl_codes()

    # Create file in memory
    output = BytesIO()
    output.write(json.dumps(gl_codes, indent=4).encode('utf-8'))
    output.seek(0)

    return send_file(
        output,
        mimetype='application/json',
        as_attachment=True,
        download_name=f'gl_codes_export_{datetime.now().strftime("%Y%m%d")}.json'
    )


@app.route('/api/gl-codes/import', methods=['POST'])
def api_import_gl_codes():
    """Import GL codes from JSON file"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if not file.filename.endswith('.json'):
        return jsonify({'error': 'Please upload a JSON file'}), 400

    try:
        imported = json.load(file)
        gl_codes = load_gl_codes()

        added = 0
        updated = 0
        for code, info in imported.items():
            if code in gl_codes:
                updated += 1
            else:
                added += 1
            gl_codes[code] = info

        save_gl_codes(gl_codes)
        return jsonify({
            'success': True,
            'added': added,
            'updated': updated,
            'total': len(gl_codes)
        })
    except Exception as e:
        return jsonify({'error': f'Error importing: {str(e)}'}), 400


# ==================== FEATURE 7: TRANSACTION SEARCH ====================

@app.route('/api/search-transactions', methods=['POST'])
def api_search_transactions():
    """Search transactions globally"""
    session_data = load_session_data()
    transactions = session_data.get('gl_transactions', [])

    data = request.json
    query = data.get('query', '').lower().strip()
    search_in = data.get('search_in', ['vendor', 'description', 'gl_code', 'amount'])

    if not query:
        return jsonify({'results': [], 'count': 0})

    results = []
    for trans in transactions:
        match = False
        for field in search_in:
            value = str(trans.get(field, '')).lower()
            if query in value:
                match = True
                break
        if match:
            results.append(trans)

    return jsonify({
        'results': results[:100],  # Limit to 100 results
        'count': len(results),
        'total': len(transactions)
    })


# ==================== FEATURE 8: DUPLICATE DETECTION ====================

@app.route('/api/detect-duplicates', methods=['GET'])
def api_detect_duplicates():
    """Detect potential duplicate transactions"""
    session_data = load_session_data()
    transactions = session_data.get('gl_transactions', [])

    duplicates = []
    seen = {}

    for i, trans in enumerate(transactions):
        # Create a key based on amount, date, and vendor
        key = f"{trans.get('amount', 0)}_{trans.get('date', '')}_{trans.get('vendor', '').lower()[:20]}"

        if key in seen:
            # Found potential duplicate
            original_idx = seen[key]
            duplicates.append({
                'original': transactions[original_idx],
                'duplicate': trans,
                'original_index': original_idx,
                'duplicate_index': i,
                'match_key': key
            })
        else:
            seen[key] = i

    return jsonify({
        'duplicates': duplicates,
        'count': len(duplicates)
    })


# ==================== GL CODE OVERRIDE ====================

@app.route('/api/override-gl-codes', methods=['POST'])
def api_override_gl_codes():
    """Override GL codes for specific transactions"""
    session_data = load_session_data()
    transactions = session_data.get('gl_transactions', [])

    data = request.json
    updates = data.get('updates', [])  # List of {index, gl_code}

    updated_count = 0
    for update in updates:
        idx = update.get('index')
        gl_code = update.get('gl_code')
        if idx is not None and 0 <= idx < len(transactions):
            transactions[idx]['gl_code_override'] = gl_code
            transactions[idx]['assigned_gl_code'] = gl_code
            transactions[idx]['gl_code_source'] = 'manual_override'
            updated_count += 1

    session_data['gl_transactions'] = transactions
    save_session_data(session_data)

    log_audit_action('gl_code_override', {
        'count': updated_count,
        'updates': updates
    })

    return jsonify({'success': True, 'updated': updated_count})


# ==================== FEATURE 3: BULK EDIT TRANSACTIONS ====================

@app.route('/api/bulk-update-gl-codes', methods=['POST'])
def api_bulk_update_gl_codes():
    """Bulk update GL codes for multiple transactions"""
    session_data = load_session_data()
    transactions = session_data.get('gl_transactions', [])

    data = request.json
    updates = data.get('updates', [])  # List of {index, gl_code}

    updated_count = 0
    for update in updates:
        idx = update.get('index')
        gl_code = update.get('gl_code')
        if idx is not None and 0 <= idx < len(transactions):
            transactions[idx]['assigned_gl_code'] = gl_code
            transactions[idx]['gl_code_source'] = 'bulk_edit'
            updated_count += 1

    session_data['gl_transactions'] = transactions
    save_session_data(session_data)

    return jsonify({'success': True, 'updated': updated_count})


# ==================== FEATURE 4: CUSTOM GL CODE CATEGORIES ====================

def load_gl_categories():
    """Load custom GL categories"""
    categories_path = os.path.join(DATA_FOLDER, 'gl_categories.json')
    if os.path.exists(categories_path):
        with open(categories_path, 'r') as f:
            return json.load(f)
    # Default categories
    return [
        "Equipment", "Building", "Building Improvement", "Vehicle",
        "Technology", "Furniture", "Housing", "Grounds", "Recreation",
        "Services", "Supplies", "Other"
    ]


def save_gl_categories(categories):
    """Save custom GL categories"""
    categories_path = os.path.join(DATA_FOLDER, 'gl_categories.json')
    with open(categories_path, 'w') as f:
        json.dump(categories, f, indent=4)


@app.route('/api/gl-categories', methods=['GET'])
def api_get_gl_categories():
    """Get all GL categories"""
    categories = load_gl_categories()
    return jsonify(categories)


# ==================== CAPITAL KEYWORDS MANAGEMENT ====================

def save_capital_keywords(keywords_data):
    """Save capital keywords to JSON file"""
    keywords_path = os.path.join(DATA_FOLDER, 'capital_keywords.json')
    with open(keywords_path, 'w') as f:
        json.dump(keywords_data, f, indent=4)


@app.route('/api/capital-keywords', methods=['GET'])
def api_get_capital_keywords():
    """Get all capital keywords (both capital and exclude)"""
    keywords_path = os.path.join(DATA_FOLDER, 'capital_keywords.json')
    if os.path.exists(keywords_path):
        with open(keywords_path, 'r') as f:
            return jsonify(json.load(f))
    # Return default structure
    return jsonify({
        "_metadata": {
            "description": "Capital Asset Keywords for Auto-Selection in GL Code Filter",
            "version": "1.0",
            "last_updated": datetime.now().strftime('%Y-%m-%d')
        },
        "capital_keywords": [
            "software", "hardware", "capital", "hvac", "building", "infrastructure",
            "land", "renovation", "vehicle", "project", "equipment", "computer",
            "licence", "license", "program", "culture", "recreation", "construction",
            "improvement", "purchase", "acquisition", "fixed asset", "furniture",
            "fixture", "security system", "telephone system", "roof replacement",
            "electrical upgrade", "plumbing upgrade", "fencing", "grounds improvement"
        ],
        "exclude_keywords": [
            "maintenance", "repair", "service", "subscription", "rental", "lease",
            "operating", "supplies", "utilities", "rent", "salaries", "wages",
            "benefits", "routine"
        ]
    })


@app.route('/api/capital-keywords', methods=['POST'])
def api_add_capital_keyword():
    """Add a new capital or exclude keyword"""
    data = request.json
    keyword = data.get('keyword', '').strip().lower()
    keyword_type = data.get('type', 'capital')  # 'capital' or 'exclude'

    if not keyword:
        return jsonify({'error': 'Keyword is required'}), 400

    if keyword_type not in ['capital', 'exclude']:
        return jsonify({'error': 'Type must be "capital" or "exclude"'}), 400

    # Load existing keywords
    keywords_path = os.path.join(DATA_FOLDER, 'capital_keywords.json')
    if os.path.exists(keywords_path):
        with open(keywords_path, 'r') as f:
            keywords_data = json.load(f)
    else:
        keywords_data = {
            "_metadata": {
                "description": "Capital Asset Keywords for Auto-Selection in GL Code Filter",
                "version": "1.0",
                "last_updated": datetime.now().strftime('%Y-%m-%d')
            },
            "capital_keywords": [],
            "exclude_keywords": []
        }

    # Determine which list to add to
    list_key = 'capital_keywords' if keyword_type == 'capital' else 'exclude_keywords'
    other_key = 'exclude_keywords' if keyword_type == 'capital' else 'capital_keywords'

    # Check if keyword already exists in either list
    if keyword in keywords_data.get(list_key, []):
        return jsonify({'error': f'Keyword "{keyword}" already exists in {keyword_type} keywords'}), 400

    # Remove from other list if present (user is moving it)
    if keyword in keywords_data.get(other_key, []):
        keywords_data[other_key].remove(keyword)

    # Add the keyword
    if list_key not in keywords_data:
        keywords_data[list_key] = []
    keywords_data[list_key].append(keyword)

    # Update metadata
    keywords_data['_metadata']['last_updated'] = datetime.now().strftime('%Y-%m-%d')

    save_capital_keywords(keywords_data)
    log_audit_action('capital_keyword_added', {'keyword': keyword, 'type': keyword_type})

    return jsonify({
        'success': True,
        'keyword': keyword,
        'type': keyword_type,
        'capital_keywords': keywords_data.get('capital_keywords', []),
        'exclude_keywords': keywords_data.get('exclude_keywords', [])
    })


@app.route('/api/capital-keywords/<keyword_type>/<keyword>', methods=['DELETE'])
def api_delete_capital_keyword(keyword_type, keyword):
    """Delete a capital or exclude keyword"""
    keyword = keyword.lower()

    if keyword_type not in ['capital', 'exclude']:
        return jsonify({'error': 'Type must be "capital" or "exclude"'}), 400

    keywords_path = os.path.join(DATA_FOLDER, 'capital_keywords.json')
    if not os.path.exists(keywords_path):
        return jsonify({'error': 'Keywords file not found'}), 404

    with open(keywords_path, 'r') as f:
        keywords_data = json.load(f)

    list_key = 'capital_keywords' if keyword_type == 'capital' else 'exclude_keywords'

    if keyword not in keywords_data.get(list_key, []):
        return jsonify({'error': f'Keyword "{keyword}" not found in {keyword_type} keywords'}), 404

    keywords_data[list_key].remove(keyword)
    keywords_data['_metadata']['last_updated'] = datetime.now().strftime('%Y-%m-%d')

    save_capital_keywords(keywords_data)
    log_audit_action('capital_keyword_deleted', {'keyword': keyword, 'type': keyword_type})

    return jsonify({
        'success': True,
        'deleted': keyword,
        'type': keyword_type,
        'capital_keywords': keywords_data.get('capital_keywords', []),
        'exclude_keywords': keywords_data.get('exclude_keywords', [])
    })


@app.route('/api/gl-categories', methods=['POST'])
def api_add_gl_category():
    """Add a new GL category"""
    data = request.json
    category = data.get('category', '').strip()

    if not category:
        return jsonify({'error': 'Category name is required'}), 400

    categories = load_gl_categories()
    if category not in categories:
        categories.append(category)
        save_gl_categories(categories)

    return jsonify({'success': True, 'categories': categories})


@app.route('/api/gl-categories/<category>', methods=['DELETE'])
def api_delete_gl_category(category):
    """Delete a GL category"""
    categories = load_gl_categories()
    if category in categories:
        categories.remove(category)
        save_gl_categories(categories)
        return jsonify({'success': True, 'categories': categories})
    return jsonify({'error': 'Category not found'}), 404


# ==================== FEATURE 9: AUDIT TRAIL ====================

def log_audit_action(action, details=None):
    """Log an audit action"""
    audit_path = os.path.join(DATA_FOLDER, 'audit_log.json')

    if os.path.exists(audit_path):
        with open(audit_path, 'r') as f:
            audit_log = json.load(f)
    else:
        audit_log = []

    entry = {
        'id': str(uuid.uuid4()),
        'timestamp': datetime.now().isoformat(),
        'action': action,
        'details': details or {},
        'session_id': session.get('session_id', 'unknown')
    }

    audit_log.insert(0, entry)  # Add to beginning

    # Keep only last 1000 entries
    audit_log = audit_log[:1000]

    with open(audit_path, 'w') as f:
        json.dump(audit_log, f, indent=2)

    return entry


@app.route('/api/audit-log', methods=['GET'])
def api_get_audit_log():
    """Get audit log entries"""
    audit_path = os.path.join(DATA_FOLDER, 'audit_log.json')

    if os.path.exists(audit_path):
        with open(audit_path, 'r') as f:
            audit_log = json.load(f)
    else:
        audit_log = []

    # Filter by date if provided
    date_from = request.args.get('date_from')
    date_to = request.args.get('date_to')
    action_filter = request.args.get('action')

    if date_from:
        audit_log = [e for e in audit_log if e['timestamp'] >= date_from]
    if date_to:
        audit_log = [e for e in audit_log if e['timestamp'] <= date_to]
    if action_filter:
        audit_log = [e for e in audit_log if action_filter.lower() in e['action'].lower()]

    return jsonify({
        'entries': audit_log[:100],
        'total': len(audit_log)
    })


# ==================== FEATURE 10: MULTI-FILE UPLOAD ====================

@app.route('/upload-gl-multi', methods=['POST'])
def upload_gl_multi():
    """Upload multiple GL files at once"""
    if 'gl_files' not in request.files:
        return jsonify({'error': 'No files provided'}), 400

    files = request.files.getlist('gl_files')
    session_folder = get_session_folder()

    all_transactions = []
    file_results = []

    parser = GLParser()

    for file in files:
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(session_folder, filename)
            file.save(filepath)

            try:
                transactions = parser.parse(filepath)
                for trans in transactions:
                    trans['source_file'] = filename
                all_transactions.extend(transactions)
                file_results.append({
                    'filename': filename,
                    'status': 'success',
                    'count': len(transactions)
                })
            except Exception as e:
                file_results.append({
                    'filename': filename,
                    'status': 'error',
                    'error': str(e)
                })

    if all_transactions:
        session_data = load_session_data()
        session_data['gl_uploaded'] = True
        session_data['gl_file'] = 'Multiple Files'
        session_data['gl_transactions'] = all_transactions
        session_data['total_transactions'] = len(all_transactions)
        session_data['file_results'] = file_results
        save_session_data(session_data)

        log_audit_action('multi_file_upload', {
            'files': [f['filename'] for f in file_results],
            'total_transactions': len(all_transactions)
        })

    return jsonify({
        'success': True,
        'files': file_results,
        'total_transactions': len(all_transactions)
    })


# ==================== USER SETTINGS ====================

def load_user_settings():
    """Load user settings"""
    settings_path = os.path.join(DATA_FOLDER, 'user_settings.json')
    default_settings = {
        'match_threshold': 50,
        'default_min_amount': 1000,
        'amount_tolerance': 5,
        'smart_filtering_default': False,
        'transactions_per_page': 100,
        'date_format': 'YYYY-MM-DD',
        'currency_symbol': '$',
        'default_export': 'xlsx',
        'export_invoice_details': True,
        'export_reviewer_comments': True,
        'export_match_confidence': True,
        'vendor_aliases': {}
    }
    if os.path.exists(settings_path):
        with open(settings_path, 'r') as f:
            saved = json.load(f)
            default_settings.update(saved)
    return default_settings


def save_user_settings(settings):
    """Save user settings"""
    settings_path = os.path.join(DATA_FOLDER, 'user_settings.json')
    with open(settings_path, 'w') as f:
        json.dump(settings, f, indent=4)


@app.route('/settings')
def settings_page():
    """User settings page"""
    settings = load_user_settings()
    categories = load_gl_categories()
    return render_template('settings.html', settings=settings, categories=categories)


@app.route('/api/settings', methods=['GET'])
def api_get_settings():
    """Get user settings"""
    settings = load_user_settings()
    return jsonify(settings)


@app.route('/api/settings', methods=['POST'])
def api_save_settings():
    """Save user settings"""
    data = request.json
    settings = load_user_settings()
    settings.update(data)
    save_user_settings(settings)
    log_audit_action('settings_updated', data)
    return jsonify({'success': True})


@app.route('/api/settings/reset', methods=['POST'])
def api_reset_settings():
    """Reset settings to defaults"""
    settings_path = os.path.join(DATA_FOLDER, 'user_settings.json')
    if os.path.exists(settings_path):
        os.remove(settings_path)
    log_audit_action('settings_reset')
    return jsonify({'success': True})


# ==================== VENDOR ALIASES ====================

@app.route('/api/vendor-aliases', methods=['GET'])
def api_get_vendor_aliases():
    """Get all vendor aliases"""
    settings = load_user_settings()
    return jsonify(settings.get('vendor_aliases', {}))


@app.route('/api/vendor-aliases', methods=['POST'])
def api_add_vendor_alias():
    """Add vendor alias"""
    data = request.json
    main_vendor = data.get('main_vendor', '').strip()
    aliases = data.get('aliases', [])

    if not main_vendor or not aliases:
        return jsonify({'error': 'Vendor name and aliases required'}), 400

    settings = load_user_settings()
    if 'vendor_aliases' not in settings:
        settings['vendor_aliases'] = {}

    settings['vendor_aliases'][main_vendor] = aliases
    save_user_settings(settings)

    # Also update the validator's aliases
    validator = get_validator()
    validator.add_vendor_alias(main_vendor, aliases)

    log_audit_action('vendor_alias_added', {'vendor': main_vendor, 'aliases': aliases})
    return jsonify({'success': True})


@app.route('/api/vendor-aliases/<vendor>', methods=['DELETE'])
def api_delete_vendor_alias(vendor):
    """Delete vendor alias"""
    settings = load_user_settings()
    if 'vendor_aliases' in settings and vendor in settings['vendor_aliases']:
        del settings['vendor_aliases'][vendor]
        save_user_settings(settings)
        log_audit_action('vendor_alias_deleted', {'vendor': vendor})
        return jsonify({'success': True})
    return jsonify({'error': 'Alias not found'}), 404


# ==================== MANUAL INVOICE LINKING ====================

@app.route('/api/link-invoice', methods=['POST'])
def api_link_invoice():
    """Manually link an invoice to a transaction"""
    data = request.json
    transaction_index = data.get('transaction_index')
    invoice_filename = data.get('invoice_filename')

    if transaction_index is None or not invoice_filename:
        return jsonify({'error': 'Transaction index and invoice filename required'}), 400

    session_data = load_session_data()
    validation_results = session_data.get('validation_results', [])
    invoice_data = session_data.get('invoice_data', [])

    if transaction_index >= len(validation_results):
        return jsonify({'error': 'Invalid transaction index'}), 400

    # Find the invoice
    target_invoice = None
    for inv in invoice_data:
        if inv.get('filename') == invoice_filename:
            target_invoice = inv
            break

    if not target_invoice:
        return jsonify({'error': 'Invoice not found'}), 404

    # Update the validation result with manual link
    validation_results[transaction_index]['invoice_match'] = True
    validation_results[transaction_index]['invoice_file'] = invoice_filename
    validation_results[transaction_index]['invoice_confidence'] = 100
    validation_results[transaction_index]['invoice_date'] = target_invoice.get('date', '')
    validation_results[transaction_index]['invoice_vendor'] = target_invoice.get('vendor', '')
    validation_results[transaction_index]['invoice_amount'] = target_invoice.get('amount', 0)
    validation_results[transaction_index]['match_type'] = 'manual'
    validation_results[transaction_index]['status'] = 'VALIDATED'
    validation_results[transaction_index]['match_details'] = ['Manually linked by user']

    # Mark invoice as matched in invoice_data
    target_invoice['matched'] = True

    # ALSO update the 'invoices' list (used by template for display)
    # This fixes the bug where manually linked invoices still show as "Pending"
    invoices = session_data.get('invoices', [])
    for inv in invoices:
        if inv.get('filename') == invoice_filename:
            inv['matched'] = True
            break

    # Also update invoice_history if it exists
    invoice_history = session_data.get('invoice_history', [])
    for inv in invoice_history:
        if inv.get('filename') == invoice_filename:
            inv['matched'] = True
            break

    session_data['validation_results'] = validation_results
    session_data['invoice_data'] = invoice_data
    session_data['invoices'] = invoices
    session_data['invoice_history'] = invoice_history
    save_session_data(session_data)

    log_audit_action('manual_invoice_link', {
        'transaction_index': transaction_index,
        'invoice': invoice_filename
    })

    return jsonify({'success': True, 'message': f'Invoice linked successfully'})


@app.route('/api/unlink-invoice', methods=['POST'])
def api_unlink_invoice():
    """Remove manual invoice link from a transaction"""
    data = request.json
    transaction_index = data.get('transaction_index')

    if transaction_index is None:
        return jsonify({'error': 'Transaction index required'}), 400

    session_data = load_session_data()
    validation_results = session_data.get('validation_results', [])

    if transaction_index >= len(validation_results):
        return jsonify({'error': 'Invalid transaction index'}), 400

    # Get the invoice filename before clearing
    result = validation_results[transaction_index]
    invoice_filename = result.get('invoice_file', '')

    # Clear the invoice link
    result['invoice_match'] = False
    result['invoice_file'] = ''
    result['invoice_confidence'] = 0
    result['invoice_date'] = ''
    result['invoice_vendor'] = ''
    result['invoice_amount'] = 0
    result['match_type'] = 'none'
    result['status'] = 'UNVALIDATED'
    result['match_details'] = []

    # Check if any other transaction is using this invoice
    invoice_still_used = False
    for i, vr in enumerate(validation_results):
        if i != transaction_index and vr.get('invoice_file') == invoice_filename:
            invoice_still_used = True
            break

    # If no other transaction uses this invoice, mark it as unmatched
    if not invoice_still_used and invoice_filename:
        # Update invoice_data
        invoice_data = session_data.get('invoice_data', [])
        for inv in invoice_data:
            if inv.get('filename') == invoice_filename:
                inv['matched'] = False
                break

        # Update invoices list (used by template)
        invoices = session_data.get('invoices', [])
        for inv in invoices:
            if inv.get('filename') == invoice_filename:
                inv['matched'] = False
                break

        # Update invoice_history
        invoice_history = session_data.get('invoice_history', [])
        for inv in invoice_history:
            if inv.get('filename') == invoice_filename:
                inv['matched'] = False
                break

        session_data['invoice_data'] = invoice_data
        session_data['invoices'] = invoices
        session_data['invoice_history'] = invoice_history

    session_data['validation_results'] = validation_results
    save_session_data(session_data)

    log_audit_action('invoice_unlinked', {'transaction_index': transaction_index})

    return jsonify({'success': True})


# ==================== BULK ACTIONS ====================

@app.route('/api/bulk-approve', methods=['POST'])
def api_bulk_approve():
    """Bulk approve/reject transactions"""
    data = request.json
    indices = data.get('indices', [])
    action = data.get('action', 'approve')  # approve, reject, pending

    session_data = load_session_data()
    validation_results = session_data.get('validation_results', [])

    status_map = {
        'approve': 'APPROVED',
        'reject': 'REJECTED',
        'pending': 'UNVALIDATED'
    }

    new_status = status_map.get(action, 'UNVALIDATED')
    updated = 0

    for idx in indices:
        if 0 <= idx < len(validation_results):
            validation_results[idx]['manual_status'] = new_status
            updated += 1

    session_data['validation_results'] = validation_results
    save_session_data(session_data)

    log_audit_action('bulk_status_update', {
        'action': action,
        'count': updated,
        'indices': indices
    })

    return jsonify({'success': True, 'updated': updated})


@app.route('/api/bulk-assign-category', methods=['POST'])
def api_bulk_assign_category():
    """Bulk assign category to transactions"""
    data = request.json
    indices = data.get('indices', [])
    category = data.get('category', '')

    if not category:
        return jsonify({'error': 'Category required'}), 400

    session_data = load_session_data()
    validation_results = session_data.get('validation_results', [])

    updated = 0
    for idx in indices:
        if 0 <= idx < len(validation_results):
            validation_results[idx]['category'] = category
            updated += 1

    session_data['validation_results'] = validation_results
    save_session_data(session_data)

    log_audit_action('bulk_category_assign', {
        'category': category,
        'count': updated
    })

    return jsonify({'success': True, 'updated': updated})


# ==================== QUICK ACTIONS ====================

@app.route('/api/quick-validate', methods=['POST'])
def api_quick_validate():
    """Quick validate a single transaction"""
    data = request.json
    index = data.get('index')
    comment = data.get('comment', '')

    session_data = load_session_data()
    validation_results = session_data.get('validation_results', [])

    if index is None or index >= len(validation_results):
        return jsonify({'error': 'Invalid index'}), 400

    validation_results[index]['manual_status'] = 'APPROVED'
    validation_results[index]['reviewer_comment'] = comment
    validation_results[index]['quick_validated'] = True
    validation_results[index]['validated_at'] = datetime.now().isoformat()

    session_data['validation_results'] = validation_results
    save_session_data(session_data)

    return jsonify({'success': True})


@app.route('/reset')
def reset_session():
    """Reset current session"""
    log_audit_action('session_reset')
    session.clear()
    flash('Session reset successfully', 'info')
    return redirect(url_for('index'))


@app.errorhandler(404)
def not_found(error):
    return render_template('error.html', error='Page not found'), 404

@app.errorhandler(500)
def server_error(error):
    return render_template('error.html', error='Server error'), 500


if __name__ == '__main__':
    print("\n" + "="*50)
    print("CAPITAL ADDITION TOOL - FAST MODE")
    print("="*50)
    
    if is_lm_studio_available():
        print("[OK] LM Studio: Available")
    else:
        print("[--] LM Studio: Not connected")

    try:
        from modules.database import get_database
        db = get_database()
        print("[OK] MongoDB: Connected")
    except:
        print("[--] MongoDB: Not connected")
    
    print("="*50)
    print("Server: http://localhost:8588")
    print("="*50 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=6001)