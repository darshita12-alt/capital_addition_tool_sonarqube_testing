"""
GL Parser Module
Parses General Ledger files (Excel, CSV) and extracts transaction data
"""

import pandas as pd
import re
from datetime import datetime


class GLParser:
    """Parse General Ledger files from various formats"""
    
    def __init__(self):
        self.supported_formats = ['xlsx', 'xls', 'csv']
    
    def parse(self, filepath):
        """
        Parse GL file and return list of transactions
        
        Args:
            filepath: Path to GL file (Excel or CSV)
        
        Returns:
            List of transaction dictionaries
        """
        file_ext = filepath.rsplit('.', 1)[-1].lower()
        
        if file_ext in ['xlsx', 'xls']:
            return self._parse_excel(filepath)
        elif file_ext == 'csv':
            return self._parse_csv(filepath)
        else:
            raise ValueError(f"Unsupported file format: {file_ext}")
    
    def _parse_excel(self, filepath):
        """Parse Excel GL file - optimized for large files"""
        # Try to read Excel file
        xl = pd.ExcelFile(filepath)

        # Check for multiple sheets
        target_sheet = None
        if len(xl.sheet_names) > 1:
            # Try to find the main GL sheet
            for sheet_name in xl.sheet_names:
                sheet_lower = sheet_name.lower()
                if any(kw in sheet_lower for kw in ['gl', 'ledger', 'transaction', 'journal', 'detail']):
                    target_sheet = sheet_name
                    break

        # Read file ONCE with no header (raw data) - much faster for large files
        sheet_to_read = target_sheet if target_sheet else 0
        df_raw = pd.read_excel(xl, sheet_name=sheet_to_read, header=None)

        # Try different header row positions WITHOUT re-reading file (extended to row 15)
        best_result = []
        best_score = 0
        best_header = 0
        for header_row in range(min(16, len(df_raw))):  # Try rows 0-15
            try:
                if header_row >= len(df_raw):
                    continue
                # Create new dataframe with specified header row
                df = df_raw.iloc[header_row:].copy()
                df.columns = df_raw.iloc[header_row]
                df = df.iloc[1:].reset_index(drop=True)  # Remove header row from data

                transactions = self._process_dataframe(df)

                # Score based on data quality, not just count
                # Check first 100 transactions for quality indicators
                sample = transactions[:100]
                if sample:
                    vendor_count = sum(1 for t in sample if t.get('vendor'))
                    gl_count = sum(1 for t in sample if t.get('gl_code'))
                    date_count = sum(1 for t in sample if t.get('date'))
                    # Quality score: prioritize having vendor, GL code, and date
                    quality_ratio = (vendor_count + gl_count + date_count) / (len(sample) * 3)
                    # Final score combines count and quality
                    score = len(transactions) * (0.3 + 0.7 * quality_ratio)
                else:
                    score = 0

                if score > best_score:
                    best_result = transactions
                    best_score = score
                    best_header = header_row
            except Exception:
                continue

        if best_result:
            return best_result

        # Fallback: use header=0
        df_raw.columns = df_raw.iloc[0]
        df = df_raw.iloc[1:].reset_index(drop=True)
        return self._process_dataframe(df)
    
    def _parse_csv(self, filepath):
        """Parse CSV GL file"""
        # Try different encodings
        encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']

        for encoding in encodings:
            try:
                # Read file once, then try different header positions
                df_raw = pd.read_csv(filepath, encoding=encoding, header=None)

                # Try different header row positions (extended to row 15)
                best_result = []
                best_score = 0
                for header_row in range(min(16, len(df_raw))):  # Try rows 0-15
                    try:
                        if header_row >= len(df_raw):
                            continue
                        df = df_raw.iloc[header_row:].copy()
                        df.columns = df_raw.iloc[header_row]
                        df = df.iloc[1:].reset_index(drop=True)
                        transactions = self._process_dataframe(df)

                        # Score based on data quality, not just count
                        sample = transactions[:100]
                        if sample:
                            vendor_count = sum(1 for t in sample if t.get('vendor'))
                            gl_count = sum(1 for t in sample if t.get('gl_code'))
                            date_count = sum(1 for t in sample if t.get('date'))
                            quality_ratio = (vendor_count + gl_count + date_count) / (len(sample) * 3)
                            score = len(transactions) * (0.3 + 0.7 * quality_ratio)
                        else:
                            score = 0

                        if score > best_score:
                            best_result = transactions
                            best_score = score
                    except Exception:
                        continue

                if best_result:
                    return best_result

                # Fallback: use header=0
                df_raw.columns = df_raw.iloc[0]
                df = df_raw.iloc[1:].reset_index(drop=True)
                return self._process_dataframe(df)
            except UnicodeDecodeError:
                continue

        raise ValueError("Could not parse CSV file with any encoding")
    
    def _process_dataframe(self, df):
        """Process DataFrame and extract transactions"""
        # Handle empty dataframe
        if df.empty:
            return []

        # Clean column names - handle non-string column names
        df.columns = [str(col).strip() for col in df.columns]

        # Check if first row might be headers (common in some exports)
        df = self._detect_and_fix_headers(df)

        # Try to identify columns
        column_mapping = self._identify_columns(df)

        # Skip header rows if needed
        df = self._skip_header_rows(df, column_mapping)

        # Extract transactions
        transactions = []
        skipped_no_amount = 0
        for idx, row in df.iterrows():
            trans = self._extract_transaction(row, column_mapping, idx)
            if trans:
                # Include transaction even with 0 amount - many GL files have legitimate 0 amount entries
                # or the amount might be in a column we couldn't detect
                if trans.get('amount') or trans.get('description') or trans.get('vendor') or trans.get('date'):
                    transactions.append(trans)
                else:
                    skipped_no_amount += 1

        return transactions

    def _detect_and_fix_headers(self, df):
        """Detect if actual headers are in a data row and fix"""
        # Check if column names look like data (e.g., 'Unnamed: 0', numeric, dates)
        unnamed_count = sum(1 for col in df.columns if 'unnamed' in str(col).lower())
        numeric_cols = sum(1 for col in df.columns if str(col).replace('.', '').isdigit())

        # If most columns are unnamed or numeric, headers might be in first few rows
        if unnamed_count > len(df.columns) * 0.5 or numeric_cols > len(df.columns) * 0.5:
            # Look for header row in first 10 rows
            for i in range(min(10, len(df))):
                row = df.iloc[i]
                # Check if this row looks like headers
                text_count = sum(1 for val in row if pd.notna(val) and isinstance(val, str) and len(str(val)) > 1)
                if text_count >= len(df.columns) * 0.4:
                    # This row likely contains headers
                    new_headers = [str(val).strip() if pd.notna(val) else f'Column_{j}' for j, val in enumerate(row)]
                    df = df.iloc[i+1:].reset_index(drop=True)
                    df.columns = new_headers
                    break

        return df
    
    def _identify_columns(self, df):
        """Identify column mappings based on column names"""
        mapping = {
            'trans_no': None,
            'date': None,
            'description': None,
            'vendor': None,
            'account': None,
            'gl_code': None,
            'gl_title': None,  # Separate GL Title column (common in Spokane-style exports)
            'debit': None,
            'credit': None,
            'amount': None,
            'memo': None,
            'class': None,
            'type': None,
            'num': None
        }

        column_patterns = {
            'trans_no': ['trans', 'transaction', 'trans#', 'trans no', 'id', 'entry', 'txn', 'sr', 'serial', 'sno', 's.no', 'sl', 'sl.', 'line'],
            'date': ['date', 'trans date', 'posting date', 'entry date', 'txn date', 'transaction date', 'doc date', 'document date', 'voucher date', 'effective date', 'value date', 'dated', 'session date'],
            'description': ['description', 'desc', 'particulars', 'narrative', 'details', 'narration', 'remark', 'comment', 'note', 'text', 'line description', 'item description', 'transaction description', 'document description', 'session description'],
            'vendor': ['vendor', 'name', 'payee', 'supplier', 'customer', 'party', 'party name', 'vendor name', 'supplier name', 'customer name', 'paid to', 'received from', 'beneficiary', 'payer'],
            'account': ['account', 'acct', 'gl account', 'account name', 'ledger', 'ledger name', 'gl name', 'account title', 'head', 'head of account', 'account head', 'coa', 'chart of account'],
            'gl_code': ['gl code', 'account code', 'acct code', 'gl#', 'gl no', 'gl number', 'account no', 'account number', 'ledger code', 'acc code', 'a/c code', 'ac code', 'acct no', 'account id', 'gl id'],
            'gl_title': ['gl title', 'gl name', 'gl description', 'account title', 'ledger title', 'ledger name', 'account description'],  # GL Title column
            'debit': ['debit', 'dr', 'debit amount', 'dr amount', 'debit amt', 'dr amt', 'debit value', 'dr.', 'debits'],
            'credit': ['credit', 'cr', 'credit amount', 'cr amount', 'credit amt', 'cr amt', 'credit value', 'cr.', 'credits'],
            'amount': ['amount', 'value', 'total', 'amt', 'sum', 'net', 'net amount', 'gross', 'gross amount', 'transaction amount', 'txn amount', 'balance', 'payment', 'receipt', 'paid', 'received', 'document amount'],
            'memo': ['memo', 'notes', 'reference', 'remarks', 'ref', 'ref no', 'reference no', 'voucher', 'voucher no', 'document', 'doc no', 'document no', 'doc number'],
            'class': ['class', 'department', 'fund', 'cost center', 'cost centre', 'division', 'branch', 'location', 'segment', 'project', 'job', 'fund title', 'activity title'],
            'type': ['type', 'trans type', 'entry type', 'transaction type', 'txn type', 'voucher type', 'doc type', 'document type', 'category', 'tran src'],
            'num': ['num', 'number', 'check no', 'ref no', 'invoice no', 'bill no', 'cheque no', 'chq no', 'receipt no', 'payment no', 'voucher no', 'doc no', 'invoice', 'bill', 'session id']
        }
        
        for col in df.columns:
            col_lower = str(col).lower().strip()
            for field, patterns in column_patterns.items():
                if mapping[field] is None:
                    for pattern in patterns:
                        # For short patterns (2-3 chars like 'cr', 'dr'), require exact or word boundary match
                        # to avoid false matches like 'description' matching 'cr'
                        if len(pattern) <= 3:
                            # Exact match or word boundary match
                            if col_lower == pattern or col_lower.startswith(pattern + ' ') or col_lower.endswith(' ' + pattern) or (' ' + pattern + ' ') in col_lower:
                                mapping[field] = col
                                break
                        else:
                            # Check for exact match first, then partial match
                            if col_lower == pattern or pattern in col_lower:
                                mapping[field] = col
                                break

        # Fallback: If no amount/debit/credit columns found, try to detect numeric columns
        if mapping['amount'] is None and mapping['debit'] is None and mapping['credit'] is None:
            mapping = self._detect_numeric_amount_columns(df, mapping)

        return mapping

    def _detect_numeric_amount_columns(self, df, mapping):
        """Fallback: Detect numeric columns that could be amount fields"""
        numeric_cols = []

        for col in df.columns:
            col_lower = str(col).lower().strip()
            # Skip columns already mapped
            if col in mapping.values():
                continue

            # Check if column contains numeric data
            try:
                # Get non-null values
                sample = df[col].dropna().head(20)
                if len(sample) == 0:
                    continue

                # Try to convert to numeric
                numeric_count = 0
                for val in sample:
                    try:
                        if isinstance(val, (int, float)):
                            numeric_count += 1
                        else:
                            # Try parsing as currency/number
                            val_str = str(val).strip()
                            val_str = re.sub(r'[$,₹€£()\-\s]', '', val_str)
                            if val_str and float(val_str) > 0:
                                numeric_count += 1
                    except:
                        pass

                # If majority are numeric, consider it an amount column
                if numeric_count >= len(sample) * 0.5:
                    numeric_cols.append((col, numeric_count / len(sample)))
            except:
                continue

        # Sort by confidence and assign
        numeric_cols.sort(key=lambda x: x[1], reverse=True)

        if numeric_cols:
            # Assign the most likely numeric column as amount
            mapping['amount'] = numeric_cols[0][0]

        return mapping
    
    def _skip_header_rows(self, df, mapping):
        """Skip any header/title rows at the top"""
        # Find the first row that has valid data
        for i in range(min(5, len(df))):
            row = df.iloc[i]
            # Check if this row has actual data
            if mapping['date']:
                try:
                    pd.to_datetime(row[mapping['date']])
                    return df.iloc[i:].reset_index(drop=True)
                except:
                    continue
        
        return df
    
    def _extract_transaction(self, row, mapping, idx):
        """Extract transaction data from a row"""
        trans = {'row_index': idx}
        
        # Transaction number
        if mapping['trans_no']:
            trans['trans_no'] = str(row.get(mapping['trans_no'], '')).strip()
        else:
            trans['trans_no'] = f"T{idx+1}"
        
        # Date
        if mapping['date']:
            try:
                date_val = row[mapping['date']]
                if pd.notna(date_val):
                    trans['date'] = pd.to_datetime(date_val).strftime('%Y-%m-%d')
                else:
                    trans['date'] = ''
            except:
                trans['date'] = str(row.get(mapping['date'], ''))
        
        # Vendor/Name
        if mapping['vendor']:
            trans['vendor'] = str(row.get(mapping['vendor'], '')).strip()
        else:
            trans['vendor'] = ''
        
        # Description
        if mapping['description']:
            trans['description'] = str(row.get(mapping['description'], '')).strip()
        elif mapping['memo']:
            trans['description'] = str(row.get(mapping['memo'], '')).strip()
        else:
            trans['description'] = ''
        
        # Account - try multiple sources: account column, gl_title column
        account_val = ''
        if mapping['account']:
            account_val = str(row.get(mapping['account'], '')).strip()

        # GL Title (separate column - common in Spokane-style GL exports)
        # Use GL Title as the account name if account column is empty or numeric
        gl_title_val = ''
        if mapping['gl_title']:
            gl_title_val = str(row.get(mapping['gl_title'], '')).strip()
            if gl_title_val and gl_title_val.lower() != 'nan':
                # If account is empty or just a number, use GL Title
                if not account_val or account_val.replace('.', '').isdigit():
                    account_val = gl_title_val

        trans['account'] = account_val
        trans['gl_title'] = gl_title_val  # Also store separately for reference

        # Try to extract GL code from account field
        if account_val:
            gl_match = re.match(r'^(\d{4,6})', account_val)
            if gl_match:
                trans['gl_code'] = gl_match.group(1)
                trans['has_gl_code'] = True
            else:
                trans['has_gl_code'] = False
        else:
            trans['has_gl_code'] = False

        # GL Code (if separate column - takes priority)
        if mapping['gl_code']:
            gl_val = row.get(mapping['gl_code'], '')
            if pd.notna(gl_val) and str(gl_val).strip():
                trans['gl_code'] = str(gl_val).strip()
                trans['has_gl_code'] = True
        
        # Amount (Debit/Credit or Amount)
        amount = 0
        if mapping['debit'] or mapping['credit']:
            debit = self._parse_amount(row.get(mapping['debit'], 0) if mapping['debit'] else 0)
            credit = self._parse_amount(row.get(mapping['credit'], 0) if mapping['credit'] else 0)
            amount = debit if debit > 0 else credit
        elif mapping['amount']:
            amount = abs(self._parse_amount(row.get(mapping['amount'], 0)))
        
        trans['amount'] = amount
        
        # Additional fields
        if mapping['memo']:
            trans['memo'] = str(row.get(mapping['memo'], '')).strip()
        
        if mapping['class']:
            trans['class'] = str(row.get(mapping['class'], '')).strip()
        
        if mapping['type']:
            trans['type'] = str(row.get(mapping['type'], '')).strip()
        
        if mapping['num']:
            trans['num'] = str(row.get(mapping['num'], '')).strip()
        
        return trans
    
    def _parse_amount(self, value):
        """Parse amount value to float"""
        if pd.isna(value) or value == '':
            return 0
        
        if isinstance(value, (int, float)):
            return abs(float(value))
        
        # Remove currency symbols and commas
        value_str = str(value).strip()
        value_str = re.sub(r'[$,₹€£]', '', value_str)
        value_str = value_str.replace('(', '-').replace(')', '')
        
        try:
            return abs(float(value_str))
        except ValueError:
            return 0
