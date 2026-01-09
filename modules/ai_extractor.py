"""
AI Extractor Module
Uses LM Studio for intelligent data extraction from documents

SOLVES: Low OCR accuracy, better understanding of scanned documents
"""

import requests
import json
import re
from typing import Dict, Any, Optional


class AIExtractor:
    """AI-powered data extraction using LM Studio"""
    
    def __init__(self, lm_studio_url: str = "http://localhost:1234/v1"):
        """
        Initialize AI Extractor
        
        Args:
            lm_studio_url: URL for LM Studio API (default: localhost:1234)
        """
        self.base_url = lm_studio_url
        self.chat_endpoint = f"{self.base_url}/chat/completions"
        self.model = "local-model"  # LM Studio uses this for loaded model
        
    def is_available(self) -> bool:
        """Check if LM Studio is running"""
        try:
            response = requests.get(f"{self.base_url}/models", timeout=5)
            return response.status_code == 200
        except:
            return False
    
    def extract_invoice_data(self, ocr_text: str) -> Dict[str, Any]:
        """
        Extract structured data from invoice OCR text
        
        Args:
            ocr_text: Raw OCR text from invoice
        
        Returns:
            Dictionary with extracted fields
        """
        if not ocr_text or len(ocr_text.strip()) < 10:
            return self._empty_invoice_result()
        
        prompt = f"""Analyze this invoice text and extract the following information.
Return ONLY a JSON object with these fields (no other text):

{{
    "vendor_name": "company name issuing the invoice",
    "invoice_number": "invoice number if found",
    "invoice_date": "date in YYYY-MM-DD format",
    "due_date": "due date in YYYY-MM-DD format if found",
    "total_amount": numeric value of total amount (no currency symbol),
    "line_items": [
        {{"description": "item description", "amount": numeric_amount}}
    ],
    "payment_terms": "payment terms if mentioned",
    "confidence": 0-100 confidence score
}}

Invoice text:
{ocr_text[:3000]}

Return only valid JSON:"""
        
        try:
            response = self._call_llm(prompt)
            return self._parse_json_response(response, 'invoice')
        except Exception as e:
            return self._empty_invoice_result(error=str(e))
    
    def extract_bank_statement_data(self, ocr_text: str) -> Dict[str, Any]:
        """
        Extract transactions from bank statement OCR text
        
        Args:
            ocr_text: Raw OCR text from bank statement
        
        Returns:
            Dictionary with extracted transactions
        """
        if not ocr_text or len(ocr_text.strip()) < 10:
            return self._empty_bank_result()
        
        prompt = f"""Analyze this bank statement text and extract all transactions.
Return ONLY a JSON object with these fields (no other text):

{{
    "bank_name": "name of the bank",
    "account_number": "last 4 digits of account if visible",
    "statement_period": {{"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}},
    "transactions": [
        {{
            "date": "YYYY-MM-DD",
            "description": "transaction description",
            "amount": numeric_amount (negative for debits),
            "type": "debit" or "credit",
            "check_number": "check number if applicable",
            "reference": "reference number if any"
        }}
    ],
    "ending_balance": numeric_balance,
    "confidence": 0-100 confidence score
}}

Bank statement text:
{ocr_text[:4000]}

Return only valid JSON:"""
        
        try:
            response = self._call_llm(prompt)
            return self._parse_json_response(response, 'bank')
        except Exception as e:
            return self._empty_bank_result(error=str(e))
    
    def suggest_gl_code(self, transaction: Dict, gl_codes: Dict) -> Dict[str, Any]:
        """
        Use AI to suggest GL code for a transaction
        
        Args:
            transaction: Transaction details
            gl_codes: Available GL codes dictionary
        
        Returns:
            Suggestion with confidence score
        """
        description = transaction.get('description', '')
        vendor = transaction.get('vendor', '')
        amount = transaction.get('amount', 0)
        memo = transaction.get('memo', '')
        
        # Build GL codes context
        gl_context = "\n".join([
            f"- {code}: {info.get('name', '')} ({info.get('category', '')})"
            for code, info in list(gl_codes.items())[:30]
        ])
        
        prompt = f"""Analyze this accounting transaction and suggest the most appropriate GL code.

Transaction Details:
- Vendor: {vendor}
- Description: {description}
- Memo: {memo}
- Amount: ${amount:,.2f}

Available GL Codes:
{gl_context}

Respond with ONLY a JSON object:
{{
    "suggested_code": "4-digit GL code",
    "suggested_name": "GL account name",
    "category": "asset category",
    "confidence": 0-100 confidence score,
    "reasoning": "brief explanation"
}}

Return only valid JSON:"""
        
        try:
            response = self._call_llm(prompt)
            result = self._parse_json_response(response, 'gl_suggestion')
            result['source'] = 'ai_lm_studio'
            return result
        except Exception as e:
            return {
                'suggested_code': None,
                'suggested_name': 'Unknown',
                'category': 'Unknown',
                'confidence': 0,
                'reasoning': f'AI unavailable: {str(e)}',
                'source': 'ai_error'
            }
    
    def categorize_asset(self, transaction: Dict) -> Dict[str, Any]:
        """
        Use AI to categorize an asset and determine useful life
        
        Args:
            transaction: Transaction/asset details
        
        Returns:
            Categorization with useful life
        """
        description = transaction.get('description', '')
        vendor = transaction.get('vendor', '')
        gl_code = transaction.get('gl_code', '')
        amount = transaction.get('amount', 0)
        
        prompt = f"""Categorize this capital asset and determine its useful life for depreciation.

Asset Details:
- Description: {description}
- Vendor: {vendor}
- GL Code: {gl_code}
- Cost: ${amount:,.2f}

Categories to choose from:
1. Land (no depreciation)
2. Buildings (39 years)
3. Building Improvements (15 years)
4. Machinery & Equipment (7 years)
5. Vehicles (5 years)
6. Office Furniture (7 years)
7. Computer Equipment (5 years)
8. Software (3 years)
9. Infrastructure (20 years)
10. Recreation Equipment (10 years)
11. HVAC Systems (15 years)
12. Other (10 years)

Respond with ONLY a JSON object:
{{
    "category": "category name from list above",
    "useful_life_years": numeric years,
    "depreciation_method": "Straight-Line" or "MACRS",
    "annual_depreciation": calculated annual depreciation amount,
    "confidence": 0-100 confidence score,
    "reasoning": "brief explanation"
}}

Return only valid JSON:"""
        
        try:
            response = self._call_llm(prompt)
            return self._parse_json_response(response, 'categorization')
        except Exception as e:
            # Fallback to rule-based categorization
            return self._fallback_categorization(description, amount)
    
    def match_documents(self, transaction: Dict, invoice: Dict, tolerance: float = 0.02) -> Dict[str, Any]:
        """
        Use AI to intelligently match transaction with invoice
        
        Args:
            transaction: GL transaction
            invoice: Invoice data
            tolerance: Amount tolerance percentage
        
        Returns:
            Match result with confidence
        """
        prompt = f"""Determine if this GL transaction matches this invoice.

GL Transaction:
- Date: {transaction.get('date', '')}
- Vendor: {transaction.get('vendor', '')}
- Description: {transaction.get('description', '')}
- Amount: ${float(transaction.get('amount', 0)):,.2f}

Invoice:
- Vendor: {invoice.get('vendor_name', '')}
- Invoice #: {invoice.get('invoice_number', '')}
- Date: {invoice.get('invoice_date', '')}
- Amount: ${float(invoice.get('total_amount', 0)):,.2f}
- Description: {invoice.get('description', '')}

Consider:
1. Vendor names may have slight variations
2. Dates may be off by a few days
3. Amounts should be within {tolerance*100}% tolerance

Respond with ONLY a JSON object:
{{
    "is_match": true or false,
    "confidence": 0-100 confidence score,
    "vendor_match": true or false,
    "amount_match": true or false,
    "date_match": true or false,
    "reasoning": "explanation of match decision"
}}

Return only valid JSON:"""
        
        try:
            response = self._call_llm(prompt)
            return self._parse_json_response(response, 'match')
        except Exception as e:
            return {
                'is_match': False,
                'confidence': 0,
                'vendor_match': False,
                'amount_match': False,
                'date_match': False,
                'reasoning': f'AI matching failed: {str(e)}'
            }
    
    def _call_llm(self, prompt: str, max_tokens: int = 1000) -> str:
        """Make API call to LM Studio"""
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a financial data extraction assistant. Always respond with valid JSON only."},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": max_tokens,
            "temperature": 0.1,  # Low temperature for consistent extraction
            "stream": False
        }
        
        response = requests.post(
            self.chat_endpoint,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            return result['choices'][0]['message']['content']
        else:
            raise Exception(f"LM Studio API error: {response.status_code}")
    
    def _parse_json_response(self, response: str, response_type: str) -> Dict:
        """Parse JSON from LLM response"""
        # Try to find JSON in response
        json_match = re.search(r'\{[\s\S]*\}', response)
        
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        
        # Return empty result based on type
        if response_type == 'invoice':
            return self._empty_invoice_result(error='Could not parse response')
        elif response_type == 'bank':
            return self._empty_bank_result(error='Could not parse response')
        elif response_type == 'gl_suggestion':
            return {'suggested_code': None, 'confidence': 0}
        elif response_type == 'categorization':
            return {'category': 'Other', 'useful_life_years': 10}
        else:
            return {'error': 'Could not parse response'}
    
    def _empty_invoice_result(self, error: str = None) -> Dict:
        """Return empty invoice result"""
        return {
            'vendor_name': None,
            'invoice_number': None,
            'invoice_date': None,
            'total_amount': None,
            'line_items': [],
            'confidence': 0,
            'error': error
        }
    
    def _empty_bank_result(self, error: str = None) -> Dict:
        """Return empty bank result"""
        return {
            'bank_name': None,
            'account_number': None,
            'transactions': [],
            'confidence': 0,
            'error': error
        }
    
    def _fallback_categorization(self, description: str, amount: float) -> Dict:
        """Fallback rule-based categorization"""
        desc_lower = description.lower()
        
        categories = {
            'HVAC Systems': (['hvac', 'heating', 'cooling', 'air conditioning', 'furnace'], 15),
            'Vehicles': (['vehicle', 'truck', 'car', 'van', 'bus', 'auto'], 5),
            'Computer Equipment': (['computer', 'laptop', 'server', 'workstation', 'dell', 'hp'], 5),
            'Buildings': (['building', 'construction', 'renovation', 'roof'], 39),
            'Building Improvements': (['improvement', 'upgrade', 'remodel', 'rehabilitation'], 15),
            'Office Furniture': (['furniture', 'desk', 'chair', 'cabinet'], 7),
            'Machinery & Equipment': (['equipment', 'machinery', 'machine', 'generator'], 7),
            'Recreation Equipment': (['recreation', 'playground', 'bleacher', 'gym'], 10),
            'Software': (['software', 'license', 'system'], 3),
            'Infrastructure': (['infrastructure', 'road', 'bridge', 'utility'], 20),
        }
        
        for category, (keywords, life) in categories.items():
            if any(kw in desc_lower for kw in keywords):
                return {
                    'category': category,
                    'useful_life_years': life,
                    'depreciation_method': 'Straight-Line',
                    'annual_depreciation': amount / life if life > 0 else 0,
                    'confidence': 70,
                    'reasoning': f'Matched keywords: {keywords[0]}'
                }
        
        return {
            'category': 'Other',
            'useful_life_years': 10,
            'depreciation_method': 'Straight-Line',
            'annual_depreciation': amount / 10,
            'confidence': 30,
            'reasoning': 'No keyword match, using default'
        }
