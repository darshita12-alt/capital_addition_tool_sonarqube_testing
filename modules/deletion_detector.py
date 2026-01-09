"""
Deletion Detector Module
Detects asset sales, retirements, and write-offs

SOLVES: No deletion detection capability
"""

import re
from typing import Dict, List, Any


class DeletionDetector:
    """Detect capital asset deletions (sales, retirements, disposals)"""
    
    def __init__(self):
        """Initialize with deletion keywords"""
        
        # Deletion type keywords
        self.deletion_keywords = {
            'sale': {
                'keywords': ['sale of', 'sold', 'selling', 'proceeds from sale', 
                            'sale proceeds', 'asset sale', 'disposal sale'],
                'description': 'Asset sold'
            },
            'disposal': {
                'keywords': ['disposal', 'dispose', 'disposed', 'disposition',
                            'discarded', 'discard', 'removed', 'removal'],
                'description': 'Asset disposed'
            },
            'retirement': {
                'keywords': ['retire', 'retired', 'retirement', 'decommission',
                            'decommissioned', 'end of life', 'obsolete'],
                'description': 'Asset retired'
            },
            'write_off': {
                'keywords': ['write-off', 'writeoff', 'write off', 'written off',
                            'impairment', 'impaired', 'loss on disposal'],
                'description': 'Asset written off'
            },
            'scrap': {
                'keywords': ['scrap', 'scrapped', 'junk', 'junked', 'salvage',
                            'salvaged', 'scrap value'],
                'description': 'Asset scrapped'
            },
            'trade_in': {
                'keywords': ['trade-in', 'trade in', 'traded', 'exchange',
                            'exchanged', 'swap', 'swapped'],
                'description': 'Asset traded in'
            },
            'theft_loss': {
                'keywords': ['theft', 'stolen', 'loss', 'casualty', 'damaged',
                            'destroyed', 'insurance claim'],
                'description': 'Asset lost/stolen'
            },
            'donation': {
                'keywords': ['donate', 'donated', 'donation', 'gifted', 'gift',
                            'charitable', 'contribution'],
                'description': 'Asset donated'
            }
        }
        
        # GL codes typically associated with deletions
        self.deletion_gl_codes = [
            '4900',  # Gain on disposal
            '4910',  # Loss on disposal
            '6900',  # Asset disposal
            '6910',  # Write-off expense
            '7900',  # Gain/Loss accounts
        ]
    
    def detect(self, transactions: List[Dict]) -> List[Dict]:
        """
        Detect potential asset deletions from transactions
        
        Args:
            transactions: List of GL transactions
        
        Returns:
            List of transactions identified as deletions
        """
        deletions = []
        
        for trans in transactions:
            deletion_info = self._check_for_deletion(trans)
            
            if deletion_info['is_deletion']:
                trans_copy = trans.copy()
                trans_copy['is_deletion'] = True
                trans_copy['deletion_type'] = deletion_info['deletion_type']
                trans_copy['deletion_keywords_found'] = deletion_info['keywords_found']
                trans_copy['deletion_confidence'] = deletion_info['confidence']
                trans_copy['deletion_description'] = deletion_info['description']
                deletions.append(trans_copy)
        
        return deletions
    
    def _check_for_deletion(self, transaction: Dict) -> Dict[str, Any]:
        """Check if a transaction is a deletion"""
        description = str(transaction.get('description', '')).lower()
        memo = str(transaction.get('memo', '')).lower()
        account = str(transaction.get('account', '')).lower()
        vendor = str(transaction.get('vendor', '')).lower()
        gl_code = str(transaction.get('gl_code', '') or transaction.get('assigned_gl_code', ''))
        
        combined_text = f"{description} {memo} {account} {vendor}"
        
        result = {
            'is_deletion': False,
            'deletion_type': None,
            'keywords_found': [],
            'confidence': 0,
            'description': None
        }
        
        # Check GL code first
        if gl_code:
            gl_prefix = gl_code[:4] if len(gl_code) >= 4 else gl_code
            if gl_prefix in self.deletion_gl_codes:
                result['confidence'] += 30
        
        # Check keywords
        for deletion_type, type_info in self.deletion_keywords.items():
            for keyword in type_info['keywords']:
                if keyword in combined_text:
                    result['is_deletion'] = True
                    result['deletion_type'] = deletion_type
                    result['keywords_found'].append(keyword)
                    result['description'] = type_info['description']
                    result['confidence'] += 40
                    break
            
            if result['is_deletion']:
                break
        
        # Check for credit entries in fixed asset accounts (could indicate disposal)
        amount = float(transaction.get('amount', 0) or 0)
        credit = float(transaction.get('credit', 0) or 0)
        
        if credit > 0 and any(kw in account for kw in ['asset', 'equipment', 'vehicle', 'building']):
            if not result['is_deletion']:
                result['is_deletion'] = True
                result['deletion_type'] = 'disposal'
                result['description'] = 'Credit to asset account'
                result['confidence'] = 50
        
        # Cap confidence at 100
        result['confidence'] = min(result['confidence'], 100)
        
        return result
    
    def get_deletion_summary(self, deletions: List[Dict]) -> Dict[str, Any]:
        """Get summary of detected deletions"""
        summary = {
            'total_deletions': len(deletions),
            'total_value': sum(abs(float(d.get('amount', 0) or 0)) for d in deletions),
            'by_type': {},
            'by_confidence': {
                'high': [],
                'medium': [],
                'low': []
            }
        }
        
        for deletion in deletions:
            # Count by type
            del_type = deletion.get('deletion_type', 'unknown')
            if del_type not in summary['by_type']:
                summary['by_type'][del_type] = {
                    'count': 0,
                    'value': 0,
                    'items': []
                }
            summary['by_type'][del_type]['count'] += 1
            summary['by_type'][del_type]['value'] += abs(float(deletion.get('amount', 0) or 0))
            summary['by_type'][del_type]['items'].append(deletion)
            
            # Group by confidence
            confidence = deletion.get('deletion_confidence', 0)
            if confidence >= 70:
                summary['by_confidence']['high'].append(deletion)
            elif confidence >= 40:
                summary['by_confidence']['medium'].append(deletion)
            else:
                summary['by_confidence']['low'].append(deletion)
        
        return summary
    
    def format_deletion_report(self, deletions: List[Dict]) -> List[Dict]:
        """Format deletions for reporting"""
        report = []
        
        for i, deletion in enumerate(deletions, 1):
            report.append({
                'deletion_id': f"DEL-{i:03d}",
                'trans_no': deletion.get('trans_no', ''),
                'date': deletion.get('date', ''),
                'vendor': deletion.get('vendor', ''),
                'description': deletion.get('description', '') or deletion.get('memo', ''),
                'amount': abs(float(deletion.get('amount', 0) or 0)),
                'deletion_type': deletion.get('deletion_type', 'unknown'),
                'deletion_description': deletion.get('deletion_description', ''),
                'confidence': deletion.get('deletion_confidence', 0),
                'keywords_found': deletion.get('deletion_keywords_found', [])
            })
        
        return report
