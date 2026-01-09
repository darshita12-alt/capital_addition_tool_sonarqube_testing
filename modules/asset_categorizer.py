"""
Asset Categorizer Module
Auto-categorizes assets and assigns useful life for depreciation

SOLVES: No asset categorization, No useful life assignment
"""

import re
from typing import Dict, Any


class AssetCategorizer:
    """Categorize capital assets and assign depreciation parameters"""
    
    def __init__(self):
        """Initialize with category definitions"""
        
        # Category definitions with keywords and depreciation info
        self.categories = {
            'Land': {
                'keywords': ['land', 'lot', 'parcel', 'acreage', 'property purchase'],
                'useful_life': 0,  # Land doesn't depreciate
                'depreciation_method': 'None',
                'description': 'Land and land rights'
            },
            'Buildings': {
                'keywords': ['building', 'structure', 'facility', 'warehouse', 'office building'],
                'useful_life': 39,
                'depreciation_method': 'Straight-Line',
                'description': 'Permanent structures'
            },
            'Building Improvements': {
                'keywords': ['renovation', 'remodel', 'improvement', 'upgrade', 'rehabilitation', 
                           'roof replacement', 'flooring', 'electrical upgrade', 'plumbing'],
                'useful_life': 15,
                'depreciation_method': 'Straight-Line',
                'description': 'Improvements to existing buildings'
            },
            'HVAC Systems': {
                'keywords': ['hvac', 'heating', 'cooling', 'air conditioning', 'furnace', 
                           'heat pump', 'ventilation', 'ac unit', 'boiler'],
                'useful_life': 15,
                'depreciation_method': 'Straight-Line',
                'description': 'Heating, ventilation, and air conditioning'
            },
            'Vehicles': {
                'keywords': ['vehicle', 'truck', 'car', 'van', 'bus', 'auto', 'automobile',
                           'suv', 'pickup', 'fleet', 'trailer'],
                'useful_life': 5,
                'depreciation_method': 'MACRS',
                'description': 'Motor vehicles'
            },
            'Computer Equipment': {
                'keywords': ['computer', 'laptop', 'server', 'workstation', 'desktop',
                           'dell', 'hp', 'lenovo', 'apple', 'mac', 'monitor', 'printer'],
                'useful_life': 5,
                'depreciation_method': 'MACRS',
                'description': 'IT hardware'
            },
            'Software': {
                'keywords': ['software', 'license', 'subscription', 'erp', 'system implementation',
                           'microsoft', 'adobe', 'oracle', 'sap'],
                'useful_life': 3,
                'depreciation_method': 'Straight-Line',
                'description': 'Software and licenses'
            },
            'Office Furniture': {
                'keywords': ['furniture', 'desk', 'chair', 'cabinet', 'shelving', 'workstation',
                           'conference table', 'cubicle', 'fixture'],
                'useful_life': 7,
                'depreciation_method': 'MACRS',
                'description': 'Office furniture and fixtures'
            },
            'Machinery & Equipment': {
                'keywords': ['equipment', 'machinery', 'machine', 'generator', 'forklift',
                           'tool', 'industrial', 'manufacturing', 'pump', 'compressor'],
                'useful_life': 7,
                'depreciation_method': 'MACRS',
                'description': 'Industrial machinery and equipment'
            },
            'Recreation Equipment': {
                'keywords': ['recreation', 'playground', 'bleacher', 'gym', 'sports',
                           'fitness', 'exercise', 'park', 'athletic'],
                'useful_life': 10,
                'depreciation_method': 'Straight-Line',
                'description': 'Recreation and sports equipment'
            },
            'Infrastructure': {
                'keywords': ['infrastructure', 'road', 'bridge', 'parking lot', 'sidewalk',
                           'utility', 'water system', 'sewer', 'drainage'],
                'useful_life': 20,
                'depreciation_method': 'Straight-Line',
                'description': 'Infrastructure improvements'
            },
            'Telecommunications': {
                'keywords': ['telephone', 'phone system', 'voip', 'network', 'router',
                           'switch', 'wireless', 'antenna', 'communication'],
                'useful_life': 5,
                'depreciation_method': 'MACRS',
                'description': 'Telecommunications equipment'
            },
            'Medical Equipment': {
                'keywords': ['medical', 'healthcare', 'diagnostic', 'lab equipment',
                           'patient', 'clinical', 'hospital'],
                'useful_life': 5,
                'depreciation_method': 'MACRS',
                'description': 'Medical and healthcare equipment'
            },
            'Security Systems': {
                'keywords': ['security', 'camera', 'surveillance', 'alarm', 'access control',
                           'cctv', 'monitoring'],
                'useful_life': 7,
                'depreciation_method': 'MACRS',
                'description': 'Security and surveillance systems'
            },
            'Intangibles': {
                'keywords': ['patent', 'trademark', 'copyright', 'goodwill', 'franchise',
                           'intellectual property', 'brand'],
                'useful_life': 15,
                'depreciation_method': 'Straight-Line',
                'description': 'Intangible assets'
            },
            'Other': {
                'keywords': [],
                'useful_life': 10,
                'depreciation_method': 'Straight-Line',
                'description': 'Other capital assets'
            }
        }
        
        # GL code to category mapping
        self.gl_category_map = {
            '5065': 'Machinery & Equipment',
            '5181': 'HVAC Systems',
            '5326': 'Computer Equipment',
            '5410': 'Infrastructure',
            '5450': 'Building Improvements',
            '5660': 'Building Improvements',
            '5662': 'Building Improvements',
            '5700': 'Vehicles',
            '5800': 'Office Furniture',
            '8015': 'Recreation Equipment',
        }
    
    def categorize(self, transaction: Dict) -> Dict[str, Any]:
        """
        Categorize a capital asset
        
        Args:
            transaction: Transaction/asset data
        
        Returns:
            Category information with depreciation parameters
        """
        description = str(transaction.get('description', '')).lower()
        vendor = str(transaction.get('vendor', '')).lower()
        memo = str(transaction.get('memo', '')).lower()
        account = str(transaction.get('account', '')).lower()
        gl_code = str(transaction.get('gl_code', '') or transaction.get('assigned_gl_code', ''))
        amount = float(transaction.get('amount', 0) or 0)
        
        # Combine all text for analysis
        combined_text = f"{description} {vendor} {memo} {account}"
        
        # Step 1: Check GL code mapping first
        if gl_code:
            gl_prefix = gl_code[:4] if len(gl_code) >= 4 else gl_code
            if gl_prefix in self.gl_category_map:
                category_name = self.gl_category_map[gl_prefix]
                return self._build_result(category_name, amount, 'gl_code', 85)
        
        # Step 2: Keyword matching
        best_match = None
        best_score = 0
        
        for category_name, category_info in self.categories.items():
            if category_name == 'Other':
                continue
            
            score = 0
            matched_keywords = []
            
            for keyword in category_info['keywords']:
                if keyword in combined_text:
                    # Score based on keyword specificity
                    if len(keyword) > 10:
                        score += 30
                    elif len(keyword) > 5:
                        score += 20
                    else:
                        score += 10
                    matched_keywords.append(keyword)
            
            if score > best_score:
                best_score = score
                best_match = {
                    'category': category_name,
                    'matched_keywords': matched_keywords,
                    'score': score
                }
        
        # Return best match or default
        if best_match and best_match['score'] >= 20:
            return self._build_result(
                best_match['category'], 
                amount, 
                'keyword',
                min(best_match['score'] + 50, 95),
                best_match['matched_keywords']
            )
        
        # Default to "Other"
        return self._build_result('Other', amount, 'default', 30)
    
    def _build_result(self, category_name: str, amount: float, 
                     source: str, confidence: int, 
                     matched_keywords: list = None) -> Dict[str, Any]:
        """Build category result dictionary"""
        category_info = self.categories.get(category_name, self.categories['Other'])
        useful_life = category_info['useful_life']
        
        # Calculate annual depreciation
        if useful_life > 0:
            annual_depreciation = amount / useful_life
        else:
            annual_depreciation = 0
        
        return {
            'category': category_name,
            'useful_life': useful_life,
            'depreciation_method': category_info['depreciation_method'],
            'description': category_info['description'],
            'annual_depreciation': round(annual_depreciation, 2),
            'monthly_depreciation': round(annual_depreciation / 12, 2) if annual_depreciation else 0,
            'confidence': confidence,
            'source': source,
            'matched_keywords': matched_keywords or []
        }
    
    def get_all_categories(self) -> Dict[str, Dict]:
        """Get all category definitions"""
        return {
            name: {
                'useful_life': info['useful_life'],
                'depreciation_method': info['depreciation_method'],
                'description': info['description']
            }
            for name, info in self.categories.items()
        }
    
    def calculate_depreciation_schedule(self, asset: Dict, years: int = None) -> list:
        """
        Calculate depreciation schedule for an asset
        
        Args:
            asset: Asset with category, amount, date
            years: Number of years (defaults to useful life)
        
        Returns:
            List of yearly depreciation entries
        """
        category = asset.get('asset_category', 'Other')
        amount = float(asset.get('amount', 0) or 0)
        date_acquired = asset.get('date', '')
        
        category_info = self.categories.get(category, self.categories['Other'])
        useful_life = category_info['useful_life']
        method = category_info['depreciation_method']
        
        if useful_life == 0:
            return []  # Land - no depreciation
        
        years = years or useful_life
        annual = amount / useful_life
        
        schedule = []
        book_value = amount
        
        for year in range(1, years + 1):
            if method == 'Straight-Line':
                depreciation = annual
            elif method == 'MACRS':
                # Simplified MACRS (would need actual MACRS tables for accuracy)
                depreciation = annual * (1 if year <= useful_life else 0)
            else:
                depreciation = annual
            
            # Don't depreciate below zero
            depreciation = min(depreciation, book_value)
            book_value -= depreciation
            
            schedule.append({
                'year': year,
                'depreciation': round(depreciation, 2),
                'accumulated': round(amount - book_value, 2),
                'book_value': round(book_value, 2)
            })
        
        return schedule
    
    def suggest_category(self, description: str) -> list:
        """
        Suggest possible categories based on description
        
        Args:
            description: Asset description
        
        Returns:
            List of suggested categories with scores
        """
        desc_lower = description.lower()
        suggestions = []
        
        for category_name, category_info in self.categories.items():
            if category_name == 'Other':
                continue
            
            score = 0
            matches = []
            
            for keyword in category_info['keywords']:
                if keyword in desc_lower:
                    score += 1
                    matches.append(keyword)
            
            if score > 0:
                suggestions.append({
                    'category': category_name,
                    'score': score,
                    'useful_life': category_info['useful_life'],
                    'matched_keywords': matches
                })
        
        # Sort by score descending
        suggestions.sort(key=lambda x: x['score'], reverse=True)
        
        return suggestions[:5]  # Top 5 suggestions
