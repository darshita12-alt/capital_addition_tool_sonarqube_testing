"""
Bank Statement Processor Module
Full OCR and parsing of bank statement PDFs

SOLVES: Bank statement not actually parsed, only marked as present
"""

import os
import re
from datetime import datetime
from typing import Dict, List, Any, Optional


class BankStatementProcessor:
    """Process bank statements and extract transactions"""
    
    def __init__(self, ai_extractor=None):
        """
        Initialize processor
        
        Args:
            ai_extractor: AIExtractor instance for intelligent extraction
        """
        self.ai_extractor = ai_extractor
        
        # Common bank transaction patterns
        self.date_patterns = [
            r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
            r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})',
            r'((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})'
        ]
        
        self.amount_patterns = [
            r'\$?\s*([\d,]+\.\d{2})',
            r'([\d,]+\.\d{2})\s*(?:DR|CR|DB|CD)?',
        ]
        
        self.check_patterns = [
            r'(?:check|chk|ck)\s*#?\s*(\d+)',
            r'#(\d{4,})',
        ]
    
    def extract_transactions(self, filepath: str) -> Dict[str, Any]:
        """
        Extract transactions from bank statement file
        
        Args:
            filepath: Path to bank statement (PDF, Excel, CSV)
        
        Returns:
            Dictionary with extracted data
        """
        file_ext = filepath.rsplit('.', 1)[-1].lower()
        
        if file_ext == 'pdf':
            return self._process_pdf(filepath)
        elif file_ext in ['xlsx', 'xls']:
            return self._process_excel(filepath)
        elif file_ext == 'csv':
            return self._process_csv(filepath)
        else:
            return {'error': f'Unsupported format: {file_ext}', 'transactions': []}
    
    def _process_pdf(self, filepath: str) -> Dict[str, Any]:
        """Process PDF bank statement"""
        text = ''
        
        # Try pdfplumber first (for digital PDFs)
        try:
            import pdfplumber
            
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + '\n'
                    
                    # Also try to extract tables
                    tables = page.extract_tables()
                    for table in tables:
                        for row in table:
                            if row:
                                text += ' | '.join(str(cell) for cell in row if cell) + '\n'
        except Exception as e:
            pass
        
        # If no text, try OCR
        if not text.strip():
            text = self._ocr_pdf(filepath)
        
        # Use AI extraction if available
        if self.ai_extractor and self.ai_extractor.is_available():
            ai_result = self.ai_extractor.extract_bank_statement_data(text)
            if ai_result.get('transactions') and ai_result.get('confidence', 0) > 50:
                ai_result['extraction_method'] = 'ai'
                ai_result['raw_text'] = text[:500]
                return ai_result
        
        # Fallback to rule-based extraction
        return self._rule_based_extraction(text, filepath)
    
    def _process_excel(self, filepath: str) -> Dict[str, Any]:
        """Process Excel bank statement"""
        import pandas as pd
        
        try:
            df = pd.read_excel(filepath)
            return self._extract_from_dataframe(df, filepath)
        except Exception as e:
            return {'error': str(e), 'transactions': []}
    
    def _process_csv(self, filepath: str) -> Dict[str, Any]:
        """Process CSV bank statement"""
        import pandas as pd
        
        try:
            df = pd.read_csv(filepath)
            return self._extract_from_dataframe(df, filepath)
        except Exception as e:
            return {'error': str(e), 'transactions': []}
    
    def _extract_from_dataframe(self, df, filepath: str) -> Dict[str, Any]:
        """Extract transactions from DataFrame"""
        transactions = []
        
        # Try to identify columns
        date_col = self._find_column(df, ['date', 'trans date', 'posting date'])
        desc_col = self._find_column(df, ['description', 'memo', 'narrative', 'details'])
        amount_col = self._find_column(df, ['amount', 'value', 'transaction amount'])
        debit_col = self._find_column(df, ['debit', 'withdrawal', 'dr'])
        credit_col = self._find_column(df, ['credit', 'deposit', 'cr'])
        check_col = self._find_column(df, ['check', 'check no', 'check number', 'chk'])
        
        for idx, row in df.iterrows():
            trans = {}
            
            # Date
            if date_col:
                try:
                    trans['date'] = pd.to_datetime(row[date_col]).strftime('%Y-%m-%d')
                except:
                    trans['date'] = str(row[date_col])
            
            # Description
            if desc_col:
                trans['description'] = str(row[desc_col])
            
            # Amount
            if amount_col:
                trans['amount'] = self._parse_amount(row[amount_col])
                trans['type'] = 'debit' if trans['amount'] < 0 else 'credit'
            elif debit_col and credit_col:
                debit = self._parse_amount(row[debit_col])
                credit = self._parse_amount(row[credit_col])
                if debit > 0:
                    trans['amount'] = -debit
                    trans['type'] = 'debit'
                else:
                    trans['amount'] = credit
                    trans['type'] = 'credit'
            
            # Check number
            if check_col:
                trans['check_number'] = str(row[check_col]) if pd.notna(row[check_col]) else None
            
            if trans.get('amount'):
                transactions.append(trans)
        
        return {
            'transactions': transactions,
            'transaction_count': len(transactions),
            'extraction_method': 'excel',
            'filepath': filepath,
            'confidence': 90
        }
    
    def _ocr_pdf(self, filepath: str) -> str:
        """OCR a PDF file"""
        try:
            from pdf2image import convert_from_path
            import pytesseract
            
            images = convert_from_path(filepath, dpi=200)
            
            text = ''
            for image in images:
                text += pytesseract.image_to_string(image) + '\n'
            
            return text
        except ImportError:
            return ''
        except Exception as e:
            return ''
    
    def _rule_based_extraction(self, text: str, filepath: str) -> Dict[str, Any]:
        """Extract transactions using rules"""
        transactions = []
        
        # Detect bank name
        bank_name = self._detect_bank(text)
        
        # Split into lines
        lines = text.split('\n')
        
        for line in lines:
            trans = self._parse_transaction_line(line)
            if trans:
                transactions.append(trans)
        
        # Calculate totals
        total_debits = sum(t['amount'] for t in transactions if t.get('type') == 'debit')
        total_credits = sum(t['amount'] for t in transactions if t.get('type') == 'credit')
        
        return {
            'bank_name': bank_name,
            'transactions': transactions,
            'transaction_count': len(transactions),
            'total_debits': abs(total_debits),
            'total_credits': total_credits,
            'extraction_method': 'rule_based',
            'filepath': filepath,
            'raw_text': text[:500],
            'confidence': 60
        }
    
    def _parse_transaction_line(self, line: str) -> Optional[Dict]:
        """Parse a single transaction line"""
        if not line or len(line) < 10:
            return None
        
        trans = {}
        
        # Find date
        for pattern in self.date_patterns:
            match = re.search(pattern, line)
            if match:
                trans['date'] = match.group(1)
                break
        
        if not trans.get('date'):
            return None
        
        # Find amount
        amounts = []
        for pattern in self.amount_patterns:
            matches = re.findall(pattern, line)
            for m in matches:
                try:
                    amt = float(m.replace(',', ''))
                    amounts.append(amt)
                except:
                    pass
        
        if not amounts:
            return None
        
        # Determine if debit or credit
        line_lower = line.lower()
        if any(kw in line_lower for kw in ['withdrawal', 'debit', 'payment', 'check', 'chk', ' dr', '-']):
            trans['amount'] = -max(amounts)
            trans['type'] = 'debit'
        else:
            trans['amount'] = max(amounts)
            trans['type'] = 'credit'
        
        # Find check number
        for pattern in self.check_patterns:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                trans['check_number'] = match.group(1)
                break
        
        # Description is everything else
        desc = line
        # Remove date and amounts
        desc = re.sub(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', '', desc)
        desc = re.sub(r'\$?\s*[\d,]+\.\d{2}', '', desc)
        desc = ' '.join(desc.split())
        trans['description'] = desc[:100] if desc else 'Transaction'
        
        return trans
    
    def _detect_bank(self, text: str) -> str:
        """Detect bank name from statement"""
        banks = [
            'PNC', 'Wells Fargo', 'Bank of America', 'Chase', 'Citi',
            'US Bank', 'Capital One', 'TD Bank', 'BB&T', 'SunTrust',
            'Regions', 'Fifth Third', 'KeyBank', 'M&T Bank',
            'Farmers Bank', 'Banc of California'
        ]
        
        text_upper = text.upper()
        for bank in banks:
            if bank.upper() in text_upper:
                return bank
        
        return 'Unknown Bank'
    
    def _find_column(self, df, possible_names: List[str]) -> Optional[str]:
        """Find column by possible names"""
        for col in df.columns:
            col_lower = str(col).lower().strip()
            for name in possible_names:
                if name in col_lower:
                    return col
        return None
    
    def _parse_amount(self, value) -> float:
        """Parse amount to float"""
        import pandas as pd
        
        if pd.isna(value) or value == '':
            return 0
        
        if isinstance(value, (int, float)):
            return float(value)
        
        value_str = str(value).strip()
        value_str = re.sub(r'[$,()]', '', value_str)
        
        try:
            return float(value_str)
        except:
            return 0
    
    def match_with_gl(self, bank_transactions: List[Dict], gl_transaction: Dict,
                     date_tolerance_days: int = 30, amount_tolerance: float = 0.02) -> Optional[Dict]:
        """
        Find matching bank transaction for a GL entry
        
        Args:
            bank_transactions: List of bank transactions
            gl_transaction: GL transaction to match
            date_tolerance_days: Days tolerance for date matching
            amount_tolerance: Percentage tolerance for amount matching
        
        Returns:
            Best matching bank transaction or None
        """
        gl_amount = float(gl_transaction.get('amount', 0) or 0)
        gl_vendor = str(gl_transaction.get('vendor', '')).lower()
        gl_date_str = gl_transaction.get('date', '')
        
        # Parse GL date
        try:
            gl_date = datetime.strptime(gl_date_str, '%Y-%m-%d')
        except:
            gl_date = None
        
        best_match = None
        best_score = 0
        
        for bank_trans in bank_transactions:
            score = 0
            
            # Amount match (most important)
            bank_amount = abs(float(bank_trans.get('amount', 0) or 0))
            amount_diff = abs(gl_amount - bank_amount) / gl_amount if gl_amount > 0 else 1
            
            if amount_diff <= amount_tolerance:
                score += 50  # Exact match
            elif amount_diff <= amount_tolerance * 2:
                score += 30  # Close match
            elif amount_diff <= amount_tolerance * 5:
                score += 10  # Approximate match
            else:
                continue  # Too different, skip
            
            # Date match
            bank_date_str = bank_trans.get('date', '')
            if gl_date and bank_date_str:
                try:
                    bank_date = datetime.strptime(bank_date_str, '%Y-%m-%d')
                    days_diff = abs((gl_date - bank_date).days)
                    
                    if days_diff <= 3:
                        score += 30
                    elif days_diff <= 7:
                        score += 20
                    elif days_diff <= date_tolerance_days:
                        score += 10
                except:
                    pass
            
            # Vendor/Description match
            bank_desc = str(bank_trans.get('description', '')).lower()
            if gl_vendor and bank_desc:
                from fuzzywuzzy import fuzz
                vendor_score = fuzz.partial_ratio(gl_vendor, bank_desc)
                if vendor_score >= 70:
                    score += 20
                elif vendor_score >= 50:
                    score += 10
            
            # Check number match
            gl_check = str(gl_transaction.get('num', ''))
            bank_check = str(bank_trans.get('check_number', ''))
            if gl_check and bank_check and gl_check == bank_check:
                score += 30
            
            # Update best match
            if score > best_score:
                best_score = score
                best_match = {
                    **bank_trans,
                    'match_score': score,
                    'amount_diff_pct': amount_diff * 100
                }
        
        return best_match if best_score >= 50 else None
