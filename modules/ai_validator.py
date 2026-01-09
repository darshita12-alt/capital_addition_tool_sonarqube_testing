"""
AI Validator - Optimized with Caching
Only checks LM Studio connection ONCE
Capital Addition Tool - Harshwal Consulting Services
"""

import requests
import json
import re
from fuzzywuzzy import fuzz

# Global cache - check connection only once
_LM_STUDIO_AVAILABLE = None


def check_lm_studio_once():
    """Check LM Studio availability only once"""
    global _LM_STUDIO_AVAILABLE
    
    if _LM_STUDIO_AVAILABLE is not None:
        return _LM_STUDIO_AVAILABLE
    
    try:
        response = requests.get("http://localhost:1234/v1/models", timeout=2)
        _LM_STUDIO_AVAILABLE = (response.status_code == 200)
    except:
        _LM_STUDIO_AVAILABLE = False
    
    return _LM_STUDIO_AVAILABLE


class AIValidator:
    """AI-powered validation - Optimized"""
    
    def __init__(self, lm_studio_url="http://localhost:1234/v1"):
        self.lm_studio_url = lm_studio_url
        # Use cached check (instant after first time)
        self.available = check_lm_studio_once()
    
    def _call_lm_studio(self, prompt, max_tokens=500):
        """Call LM Studio API"""
        if not self.available:
            return None
        
        try:
            response = requests.post(
                f"{self.lm_studio_url}/chat/completions",
                json={
                    "model": "local-model",
                    "messages": [
                        {"role": "system", "content": "You are an accounting assistant. Respond with JSON only."},
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": max_tokens,
                    "temperature": 0.1
                },
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                content = result['choices'][0]['message']['content']
                json_match = re.search(r'\{[\s\S]*\}', content)
                if json_match:
                    return json.loads(json_match.group())
            return None
        except:
            return None
    
    def match_vendor_ai(self, gl_vendor, invoice_vendor):
        """Match vendor names with AI"""
        # First try fuzzy match (fast)
        score = fuzz.partial_ratio(gl_vendor.lower(), invoice_vendor.lower())
        if score >= 80:
            return {'match': True, 'confidence': score, 'source': 'fuzzy'}
        
        # Only call AI if fuzzy score is low
        if not self.available:
            return {'match': score >= 60, 'confidence': score, 'source': 'fuzzy'}
        
        prompt = f"""Compare vendors: "{gl_vendor}" vs "{invoice_vendor}"
Are they the same company? Respond JSON only:
{{"is_same": true/false, "confidence": 0-100}}"""
        
        result = self._call_lm_studio(prompt)
        if result:
            return {
                'match': result.get('is_same', False),
                'confidence': result.get('confidence', 0),
                'source': 'ai'
            }
        
        return {'match': score >= 60, 'confidence': score, 'source': 'fuzzy'}
    
    def match_amount_ai(self, gl_amount, invoice_amount, invoice_text=""):
        """Match amounts with AI (handles tax, discounts)"""
        if gl_amount <= 0 or invoice_amount <= 0:
            return {'match': False, 'confidence': 0}
        
        diff = abs(gl_amount - invoice_amount)
        diff_percent = (diff / gl_amount) * 100
        
        # Exact or close match
        if diff_percent <= 1:
            return {'match': True, 'confidence': 100, 'source': 'exact'}
        if diff_percent <= 5:
            return {'match': True, 'confidence': 90, 'source': 'close'}
        if diff_percent <= 10:
            return {'match': True, 'confidence': 70, 'source': 'approximate'}
        
        # Only call AI for larger differences
        if diff_percent <= 15 and self.available:
            prompt = f"""GL: ${gl_amount}, Invoice: ${invoice_amount}, Diff: {diff_percent:.1f}%
Could this be tax/shipping/discount? JSON only:
{{"is_same": true/false, "confidence": 0-100, "reason": "tax/discount/other"}}"""
            
            result = self._call_lm_studio(prompt)
            if result:
                return {
                    'match': result.get('is_same', False),
                    'confidence': result.get('confidence', 0),
                    'source': 'ai'
                }
        
        return {'match': False, 'confidence': 0, 'source': 'rule'}
    
    def fix_ocr_errors_ai(self, ocr_text):
        """Fix OCR errors"""
        if not self.available or not ocr_text:
            return {'text': ocr_text, 'corrections': []}
        
        prompt = f"""Fix OCR errors in: "{ocr_text[:200]}"
Common: 0→O, 1→l, 5→S. JSON only:
{{"corrected": "fixed text", "fixes": ["list"]}}"""
        
        result = self._call_lm_studio(prompt)
        if result:
            return {
                'text': result.get('corrected', ocr_text),
                'corrections': result.get('fixes', [])
            }
        
        return {'text': ocr_text, 'corrections': []}
    
    def extract_invoice_data_ai(self, invoice_text):
        """Extract invoice data with AI"""
        if not self.available or not invoice_text:
            return None
        
        prompt = f"""Extract from invoice: {invoice_text[:500]}
JSON only:
{{"vendor": "", "invoice_number": "", "date": "", "amount": 0}}"""
        
        return self._call_lm_studio(prompt)
    
    def match_date_ai(self, gl_date, invoice_date):
        """Match dates"""
        if not gl_date or not invoice_date:
            return {'match': False, 'confidence': 0}
        
        # Simple string match first
        if gl_date == invoice_date:
            return {'match': True, 'confidence': 100}
        
        return {'match': False, 'confidence': 50}
    
    def validate_with_ai(self, transaction, invoice, invoice_text=""):
        """Complete AI validation"""
        result = {
            'overall_status': 'UNVALIDATED',
            'overall_confidence': 0,
            'vendor_match': None,
            'amount_match': None
        }
        
        # Vendor matching
        vendor_result = self.match_vendor_ai(
            transaction.get('vendor', ''),
            invoice.get('vendor', '')
        )
        result['vendor_match'] = vendor_result
        
        # Amount matching
        amount_result = self.match_amount_ai(
            float(transaction.get('amount', 0) or 0),
            float(invoice.get('amount', 0) or 0)
        )
        result['amount_match'] = amount_result
        
        # Calculate confidence
        scores = []
        if vendor_result.get('match'):
            scores.append(vendor_result.get('confidence', 0))
        if amount_result.get('match'):
            scores.append(amount_result.get('confidence', 0))
        
        if scores:
            result['overall_confidence'] = sum(scores) / len(scores)
        
        if vendor_result.get('match') and amount_result.get('match'):
            result['overall_status'] = 'VALIDATED' if result['overall_confidence'] >= 55 else 'UNVALIDATED'
        
        return result