"""
GL Code Assigner Module
Assigns GL codes to transactions using rules and AI suggestions
"""

import re
from fuzzywuzzy import fuzz
from fuzzywuzzy import process


class GLCodeAssigner:
    """Assign GL codes to transactions using rules and AI"""
    
    def __init__(self):
        # Keyword to GL code mapping
        self.keyword_mappings = {
            # HVAC & Climate Control
            'hvac': {'code': '5181', 'name': 'HVAC Upgrade', 'category': 'Building Improvement'},
            'heating': {'code': '5181', 'name': 'HVAC Upgrade', 'category': 'Building Improvement'},
            'cooling': {'code': '5181', 'name': 'HVAC Upgrade', 'category': 'Building Improvement'},
            'air conditioning': {'code': '5181', 'name': 'HVAC Upgrade', 'category': 'Building Improvement'},
            'ac unit': {'code': '5181', 'name': 'HVAC Upgrade', 'category': 'Building Improvement'},
            'furnace': {'code': '5181', 'name': 'HVAC Upgrade', 'category': 'Building Improvement'},
            
            # Building & Construction
            'building': {'code': '5450', 'name': 'Building Maintenance', 'category': 'Building'},
            'construction': {'code': '5450', 'name': 'Building Maintenance', 'category': 'Building'},
            'renovation': {'code': '5450', 'name': 'Building Maintenance', 'category': 'Building'},
            'remodel': {'code': '5450', 'name': 'Building Maintenance', 'category': 'Building'},
            'roof': {'code': '5450', 'name': 'Building Maintenance', 'category': 'Building'},
            'roofing': {'code': '5450', 'name': 'Building Maintenance', 'category': 'Building'},
            
            # Rehabilitation
            'rehabilitation': {'code': '5660', 'name': 'Rehabilitation', 'category': 'Housing'},
            'rehab': {'code': '5660', 'name': 'Rehabilitation', 'category': 'Housing'},
            'repair': {'code': '5662', 'name': 'Rehabilitation - Emergency', 'category': 'Housing'},
            'emergency repair': {'code': '5662', 'name': 'Rehabilitation - Emergency', 'category': 'Housing'},
            
            # Vehicles
            'vehicle': {'code': '5700', 'name': 'Vehicle Expense', 'category': 'Vehicle'},
            'truck': {'code': '5700', 'name': 'Vehicle Expense', 'category': 'Vehicle'},
            'car': {'code': '5700', 'name': 'Vehicle Expense', 'category': 'Vehicle'},
            'van': {'code': '5700', 'name': 'Vehicle Expense', 'category': 'Vehicle'},
            'bus': {'code': '5700', 'name': 'Vehicle Expense', 'category': 'Vehicle'},
            'auto': {'code': '5700', 'name': 'Vehicle Expense', 'category': 'Vehicle'},
            
            # IT & Technology
            'computer': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'laptop': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'server': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'software': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'technology': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'it equipment': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'workstation': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'dell': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'hp': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            'lenovo': {'code': '5326', 'name': 'IT/Services', 'category': 'Technology'},
            
            # Equipment & Machinery
            'equipment': {'code': '5065', 'name': 'Capital Outlay Expense', 'category': 'Equipment'},
            'machinery': {'code': '5065', 'name': 'Capital Outlay Expense', 'category': 'Equipment'},
            'machine': {'code': '5065', 'name': 'Capital Outlay Expense', 'category': 'Equipment'},
            'forklift': {'code': '5065', 'name': 'Capital Outlay Expense', 'category': 'Equipment'},
            'generator': {'code': '5065', 'name': 'Capital Outlay Expense', 'category': 'Equipment'},
            'tool': {'code': '5065', 'name': 'Capital Outlay Expense', 'category': 'Equipment'},
            
            # Furniture
            'furniture': {'code': '5800', 'name': 'Furniture & Fixtures', 'category': 'Furniture'},
            'desk': {'code': '5800', 'name': 'Furniture & Fixtures', 'category': 'Furniture'},
            'chair': {'code': '5800', 'name': 'Furniture & Fixtures', 'category': 'Furniture'},
            'cabinet': {'code': '5800', 'name': 'Furniture & Fixtures', 'category': 'Furniture'},
            'fixture': {'code': '5800', 'name': 'Furniture & Fixtures', 'category': 'Furniture'},
            
            # Landscaping
            'landscaping': {'code': '5410', 'name': 'Maintenance - Landscaping/Lawn', 'category': 'Grounds'},
            'lawn': {'code': '5410', 'name': 'Maintenance - Landscaping/Lawn', 'category': 'Grounds'},
            'grounds': {'code': '5410', 'name': 'Maintenance - Landscaping/Lawn', 'category': 'Grounds'},
            'playground': {'code': '5410', 'name': 'Maintenance - Landscaping/Lawn', 'category': 'Grounds'},
            
            # Recreation & Culture
            'recreation': {'code': '8015', 'name': 'Culture and Recreation', 'category': 'Recreation'},
            'culture': {'code': '8015', 'name': 'Culture and Recreation', 'category': 'Recreation'},
            'bleacher': {'code': '8015', 'name': 'Culture and Recreation', 'category': 'Recreation'},
            'gym': {'code': '8015', 'name': 'Culture and Recreation', 'category': 'Recreation'},
            'sports': {'code': '8015', 'name': 'Culture and Recreation', 'category': 'Recreation'},
            
            # Office Supplies (NOT Capital - for reference)
            'supplies': {'code': '5825', 'name': 'Supplies - Office', 'category': 'Supplies'},
            'office supplies': {'code': '5825', 'name': 'Supplies - Office', 'category': 'Supplies'},
            'paper': {'code': '5825', 'name': 'Supplies - Office', 'category': 'Supplies'},
        }
        
        # Abbreviation mappings
        self.abbreviations = {
            'veh': 'vehicle',
            'bld': 'building',
            'equip': 'equipment',
            'maint': 'maintenance',
            'constr': 'construction',
            'reno': 'renovation',
            'comp': 'computer',
            'furn': 'furniture',
            'tech': 'technology',
        }
    
    def check_gl_codes(self, transactions):
        """Check which transactions have GL codes"""
        for trans in transactions:
            # Check if GL code exists
            if trans.get('gl_code'):
                trans['has_gl_code'] = True
                try:
                    trans['gl_code_numeric'] = int(re.sub(r'\D', '', str(trans['gl_code']))[:4])
                except:
                    trans['gl_code_numeric'] = 0
            else:
                trans['has_gl_code'] = False
                trans['gl_code_numeric'] = 0
        
        return transactions
    
    def suggest_gl_code(self, transaction, gl_codes_list=None):
        """
        Suggest GL code based on transaction description
        
        Args:
            transaction: Transaction dictionary
            gl_codes_list: Optional list of available GL codes
        
        Returns:
            Dictionary with suggestion details
        """
        description = str(transaction.get('description', '')).lower()
        vendor = str(transaction.get('vendor', '')).lower()
        account = str(transaction.get('account', '')).lower()
        memo = str(transaction.get('memo', '')).lower()
        
        # Combine all text for analysis
        full_text = f"{description} {vendor} {account} {memo}"
        
        # Expand abbreviations
        for abbr, full in self.abbreviations.items():
            full_text = full_text.replace(abbr, full)
        
        # Find best matching keyword
        best_match = None
        best_score = 0
        
        for keyword, gl_info in self.keyword_mappings.items():
            # Check for exact match
            if keyword in full_text:
                score = 100
            else:
                # Fuzzy match
                score = fuzz.partial_ratio(keyword, full_text)
            
            if score > best_score and score >= 60:
                best_score = score
                best_match = {
                    'keyword': keyword,
                    'gl_code': gl_info['code'],
                    'gl_name': gl_info['name'],
                    'category': gl_info['category'],
                    'confidence': min(score, 100)
                }
        
        if best_match:
            return {
                'suggested_code': best_match['gl_code'],
                'suggested_name': best_match['gl_name'],
                'category': best_match['category'],
                'confidence': best_match['confidence'],
                'matched_keyword': best_match['keyword'],
                'source': 'rule_based'
            }
        
        return {
            'suggested_code': None,
            'suggested_name': 'Unknown',
            'category': 'Unknown',
            'confidence': 0,
            'matched_keyword': None,
            'source': 'none'
        }
    
    def suggest_gl_code_ai(self, transaction, gl_codes_list=None):
        """
        Use AI (Ollama) to suggest GL code
        
        Args:
            transaction: Transaction dictionary
            gl_codes_list: Dictionary of available GL codes
        
        Returns:
            Dictionary with AI suggestion
        """
        # First try rule-based
        rule_suggestion = self.suggest_gl_code(transaction, gl_codes_list)
        
        if rule_suggestion['confidence'] >= 80:
            return rule_suggestion
        
        # Try AI if available
        try:
            import ollama
            
            description = transaction.get('description', '')
            amount = transaction.get('amount', 0)
            
            # Build GL codes context
            gl_context = "\n".join([
                f"- {code}: {info['name']}" 
                for code, info in (gl_codes_list or {}).items()
            ][:20])  # Limit to 20 codes
            
            prompt = f"""Analyze this accounting transaction and suggest the most appropriate GL code.

Transaction:
- Description: {description}
- Amount: ${amount:,.2f}

Available GL Codes:
{gl_context}

Common GL Code Ranges:
- 5000-5999: Operating Expenses, Maintenance, Supplies
- 5065: Capital Outlay Expense
- 5181: HVAC Upgrade
- 5326: IT/Services
- 5410: Landscaping
- 5450: Building Maintenance
- 5660-5662: Rehabilitation
- 5700: Vehicle Expense
- 5800: Furniture & Fixtures
- 8015: Culture and Recreation

Based on the description, what GL code should this transaction be assigned to?

Reply in this exact format:
GL_CODE: [4-digit code]
GL_NAME: [account name]
CATEGORY: [category]
CONFIDENCE: [0-100]
REASON: [brief explanation]"""
            
            response = ollama.generate(model='llama3.1', prompt=prompt)
            
            # Parse response
            response_text = response.get('response', '')
            
            gl_code = re.search(r'GL_CODE:\s*(\d{4})', response_text)
            gl_name = re.search(r'GL_NAME:\s*(.+)', response_text)
            category = re.search(r'CATEGORY:\s*(.+)', response_text)
            confidence = re.search(r'CONFIDENCE:\s*(\d+)', response_text)
            reason = re.search(r'REASON:\s*(.+)', response_text)
            
            if gl_code:
                return {
                    'suggested_code': gl_code.group(1),
                    'suggested_name': gl_name.group(1).strip() if gl_name else 'Unknown',
                    'category': category.group(1).strip() if category else 'Unknown',
                    'confidence': int(confidence.group(1)) if confidence else 70,
                    'reason': reason.group(1).strip() if reason else '',
                    'source': 'ai_ollama'
                }
        
        except ImportError:
            pass  # Ollama not installed
        except Exception as e:
            pass  # AI suggestion failed
        
        # Return rule-based suggestion as fallback
        rule_suggestion['source'] = 'rule_based_fallback'
        return rule_suggestion
    
    def get_all_gl_codes(self):
        """Get all predefined GL codes"""
        unique_codes = {}
        for keyword, info in self.keyword_mappings.items():
            code = info['code']
            if code not in unique_codes:
                unique_codes[code] = {
                    'code': code,
                    'name': info['name'],
                    'category': info['category']
                }
        
        return dict(sorted(unique_codes.items()))
