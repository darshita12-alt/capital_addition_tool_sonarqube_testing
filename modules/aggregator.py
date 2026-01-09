"""
Transaction Aggregator Module
Combines multiple payments for the same asset into single capital asset

SOLVES: Multiple payments totaling > $5,000 for same vendor/project
"""

from collections import defaultdict
from fuzzywuzzy import fuzz
import re
from datetime import datetime, timedelta


class TransactionAggregator:
    """Aggregate related transactions that together exceed threshold"""
    
    def __init__(self, vendor_match_threshold=80, date_range_days=90):
        """
        Initialize aggregator
        
        Args:
            vendor_match_threshold: Minimum fuzzy match score for vendor names
            date_range_days: Maximum days between transactions to group
        """
        self.vendor_match_threshold = vendor_match_threshold
        self.date_range_days = date_range_days
    
    def aggregate(self, transactions, min_amount=5000):
        """
        Find and group related transactions
        
        Args:
            transactions: List of all transactions
            min_amount: Minimum total for group to qualify
        
        Returns:
            List of aggregated groups
        """
        # Step 1: Group by normalized vendor name
        vendor_groups = self._group_by_vendor(transactions)
        
        # Step 2: Within each vendor, group by project/description
        project_groups = []
        for vendor, trans_list in vendor_groups.items():
            sub_groups = self._group_by_project(trans_list)
            for group_key, group_trans in sub_groups.items():
                project_groups.append({
                    'vendor': vendor,
                    'group_key': group_key,
                    'transactions': group_trans,
                    'total_amount': sum(float(t.get('amount', 0) or 0) for t in group_trans),
                    'transaction_count': len(group_trans),
                    'date_range': self._get_date_range(group_trans)
                })
        
        # Step 3: Filter groups that meet threshold
        qualifying_groups = [
            g for g in project_groups 
            if g['total_amount'] >= min_amount and g['transaction_count'] > 1
        ]
        
        # Step 4: Sort by total amount descending
        qualifying_groups.sort(key=lambda x: x['total_amount'], reverse=True)
        
        return qualifying_groups
    
    def _group_by_vendor(self, transactions):
        """Group transactions by vendor using fuzzy matching"""
        vendor_groups = defaultdict(list)
        vendor_canonical = {}  # Map variations to canonical name
        
        for trans in transactions:
            vendor = self._normalize_vendor(trans.get('vendor', ''))
            if not vendor:
                continue
            
            # Find matching canonical vendor
            matched = False
            for canonical in vendor_canonical.keys():
                if fuzz.ratio(vendor, canonical) >= self.vendor_match_threshold:
                    vendor_groups[canonical].append(trans)
                    matched = True
                    break
            
            if not matched:
                vendor_canonical[vendor] = vendor
                vendor_groups[vendor].append(trans)
        
        return vendor_groups
    
    def _group_by_project(self, transactions):
        """Group vendor transactions by project/description"""
        project_groups = defaultdict(list)
        
        for trans in transactions:
            # Extract project identifier from description/memo/class
            project_key = self._extract_project_key(trans)
            project_groups[project_key].append(trans)
        
        return project_groups
    
    def _normalize_vendor(self, vendor):
        """Normalize vendor name for matching - Enhanced with more normalizations"""
        if not vendor:
            return ''

        vendor = str(vendor).lower().strip()

        # Replace common variations BEFORE removing suffixes
        # Handle ampersand variations: "ABC & Co" vs "ABC And Co" vs "ABC + Co"
        vendor = re.sub(r'\s*&\s*', ' and ', vendor)
        vendor = re.sub(r'\s*\+\s*', ' and ', vendor)

        # Handle apostrophe variations: "Johnson's" vs "Johnsons"
        vendor = vendor.replace("'", "").replace("'", "").replace("`", "")

        # Handle dash/hyphen variations: "ABC - LLC" vs "ABC LLC"
        vendor = re.sub(r'\s*[\-–—]\s*', ' ', vendor)

        # Handle "The" prefix: "The Home Depot" vs "Home Depot"
        vendor = re.sub(r'^the\s+', '', vendor)

        # Remove common suffixes (expanded list)
        suffixes = [
            'inc', 'incorporated', 'llc', 'l.l.c', 'ltd', 'limited',
            'corp', 'corporation', 'co', 'company', 'companies',
            'services', 'service', 'solutions', 'enterprises', 'enterprise',
            'group', 'holdings', 'partners', 'partnership', 'associates',
            'international', 'intl', 'usa', 'us', 'america', 'global',
            'plc', 'gmbh', 'pvt', 'private', 'limited', 'pty'
        ]
        for suffix in suffixes:
            vendor = re.sub(rf'\b{suffix}\b\.?', '', vendor)

        # Remove special characters except alphanumeric and spaces
        vendor = re.sub(r'[^\w\s]', ' ', vendor)

        # Remove extra whitespace
        vendor = ' '.join(vendor.split())

        return vendor
    
    def _extract_project_key(self, trans):
        """Extract project identifier from transaction"""
        # Combine relevant fields
        description = str(trans.get('description', '')).lower()
        memo = str(trans.get('memo', '')).lower()
        class_field = str(trans.get('class', '')).lower()
        account = str(trans.get('account', '')).lower()
        
        combined = f"{description} {memo} {class_field} {account}"
        
        # Look for project identifiers
        # Pattern 1: "Project X" or "Phase X"
        project_match = re.search(r'(project|phase|job|po|order)\s*#?\s*(\w+)', combined)
        if project_match:
            return f"{project_match.group(1)}_{project_match.group(2)}"
        
        # Pattern 2: Address patterns (for construction)
        address_match = re.search(r'(\d+\s+\w+\s+(st|street|ave|avenue|rd|road|dr|drive|ln|lane|way|blvd))', combined)
        if address_match:
            return address_match.group(1)
        
        # Pattern 3: Location names (e.g., "Tomahawk Meadows")
        location_match = re.search(r'(\d+\s+)?([a-z]+\s+(meadows|village|center|building|facility|hall))', combined)
        if location_match:
            return location_match.group(0)
        
        # Pattern 4: GL Account as fallback
        gl_match = re.search(r'(\d{4})\s*[·\-]', account)
        if gl_match:
            return f"gl_{gl_match.group(1)}"
        
        # Default: Use first significant words from description
        words = combined.split()[:3]
        return '_'.join(w for w in words if len(w) > 2)
    
    def _get_date_range(self, transactions):
        """Get date range for a group of transactions"""
        dates = []
        for trans in transactions:
            date_str = trans.get('date', '')
            if date_str:
                try:
                    if isinstance(date_str, str):
                        date = datetime.strptime(date_str, '%Y-%m-%d')
                    else:
                        date = date_str
                    dates.append(date)
                except:
                    pass
        
        if dates:
            return {
                'start': min(dates).strftime('%Y-%m-%d'),
                'end': max(dates).strftime('%Y-%m-%d'),
                'days': (max(dates) - min(dates)).days
            }
        
        return {'start': None, 'end': None, 'days': 0}
    
    def get_aggregation_summary(self, groups):
        """Get summary of aggregation results"""
        return {
            'total_groups': len(groups),
            'total_transactions': sum(g['transaction_count'] for g in groups),
            'total_value': sum(g['total_amount'] for g in groups),
            'largest_group': max(groups, key=lambda x: x['total_amount']) if groups else None,
            'groups_by_vendor': self._count_by_vendor(groups)
        }
    
    def _count_by_vendor(self, groups):
        """Count groups by vendor"""
        vendor_counts = defaultdict(int)
        for g in groups:
            vendor_counts[g['vendor']] += 1
        return dict(vendor_counts)
    
    def format_aggregation_report(self, groups):
        """Format aggregation groups for display"""
        report = []
        
        for i, group in enumerate(groups, 1):
            report.append({
                'group_id': f"AGG-{i:03d}",
                'vendor': group['vendor'],
                'project': group['group_key'],
                'total_amount': group['total_amount'],
                'transaction_count': group['transaction_count'],
                'date_range': group['date_range'],
                'transactions': [
                    {
                        'trans_no': t.get('trans_no', ''),
                        'date': t.get('date', ''),
                        'amount': t.get('amount', 0),
                        'description': t.get('description', '') or t.get('memo', '')
                    }
                    for t in group['transactions']
                ]
            })
        
        return report
