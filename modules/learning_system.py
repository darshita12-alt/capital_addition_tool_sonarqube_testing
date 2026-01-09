"""
Learning System Module
Learns from user corrections to improve matching over time

SOLVES: No learning from corrections
"""

import os
import json
from datetime import datetime
from typing import Dict, List, Any, Optional


class LearningSystem:
    """Store and learn from user corrections"""
    
    def __init__(self, storage_path: str = None):
        """
        Initialize learning system
        
        Args:
            storage_path: Path to store learning data (default: data/learning)
        """
        self.storage_path = storage_path or os.path.join(
            os.path.dirname(os.path.dirname(__file__)), 
            'data', 
            'learning'
        )
        os.makedirs(self.storage_path, exist_ok=True)
        
        # Initialize ChromaDB if available, otherwise use simple file storage
        self.use_chromadb = False
        self.collection = None
        
        try:
            import chromadb
            from chromadb.config import Settings
            
            chroma_path = os.path.join(self.storage_path, 'chroma')
            self.client = chromadb.Client(Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=chroma_path
            ))
            self.collection = self.client.get_or_create_collection(
                name="corrections",
                metadata={"hnsw:space": "cosine"}
            )
            self.use_chromadb = True
        except ImportError:
            # ChromaDB not installed, use simple JSON storage
            self.corrections_file = os.path.join(self.storage_path, 'corrections.json')
            self._load_corrections()
    
    def _load_corrections(self):
        """Load corrections from JSON file"""
        if os.path.exists(self.corrections_file):
            with open(self.corrections_file, 'r') as f:
                self.corrections = json.load(f)
        else:
            self.corrections = []
    
    def _save_corrections(self):
        """Save corrections to JSON file"""
        with open(self.corrections_file, 'w') as f:
            json.dump(self.corrections, f, indent=2, default=str)
    
    def store_correction(self, transaction: Dict, corrected_status: str, 
                        comment: str = None, user: str = None) -> bool:
        """
        Store a user correction for learning
        
        Args:
            transaction: Original transaction data
            corrected_status: User's correction (APPROVED, REJECTED, etc.)
            comment: User's comment explaining correction
            user: Username who made the correction
        
        Returns:
            True if stored successfully
        """
        correction = {
            'id': f"corr_{datetime.now().strftime('%Y%m%d%H%M%S')}_{transaction.get('trans_no', '')}",
            'timestamp': datetime.now().isoformat(),
            'user': user,
            'transaction': {
                'trans_no': transaction.get('trans_no', ''),
                'vendor': transaction.get('vendor', ''),
                'description': transaction.get('description', ''),
                'amount': transaction.get('amount', 0),
                'gl_code': transaction.get('gl_code', ''),
                'account': transaction.get('account', '')
            },
            'original_status': transaction.get('validation_status', ''),
            'corrected_status': corrected_status,
            'comment': comment,
            'features': self._extract_features(transaction)
        }
        
        if self.use_chromadb:
            # Store in ChromaDB for similarity search
            feature_text = self._get_feature_text(transaction)
            self.collection.add(
                documents=[feature_text],
                metadatas=[{
                    'original_status': correction['original_status'],
                    'corrected_status': corrected_status,
                    'amount': str(transaction.get('amount', 0)),
                    'vendor': transaction.get('vendor', '')
                }],
                ids=[correction['id']]
            )
        else:
            # Store in JSON file
            self.corrections.append(correction)
            self._save_corrections()
        
        return True
    
    def find_similar_corrections(self, transaction: Dict, top_k: int = 5) -> List[Dict]:
        """
        Find similar past corrections for a transaction
        
        Args:
            transaction: Transaction to find similar corrections for
            top_k: Number of similar corrections to return
        
        Returns:
            List of similar corrections
        """
        if self.use_chromadb:
            feature_text = self._get_feature_text(transaction)
            results = self.collection.query(
                query_texts=[feature_text],
                n_results=top_k
            )
            
            similar = []
            if results and results['documents']:
                for i, doc in enumerate(results['documents'][0]):
                    similar.append({
                        'document': doc,
                        'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                        'distance': results['distances'][0][i] if results['distances'] else None
                    })
            return similar
        else:
            # Simple text matching for JSON storage
            similar = []
            feature_text = self._get_feature_text(transaction).lower()
            
            for corr in self.corrections:
                corr_text = self._get_feature_text(corr['transaction']).lower()
                score = self._simple_similarity(feature_text, corr_text)
                if score > 0.3:
                    similar.append({
                        'correction': corr,
                        'similarity': score
                    })
            
            similar.sort(key=lambda x: x['similarity'], reverse=True)
            return similar[:top_k]
    
    def suggest_status(self, transaction: Dict) -> Optional[Dict]:
        """
        Suggest validation status based on past corrections
        
        Args:
            transaction: Transaction to get suggestion for
        
        Returns:
            Suggestion with confidence or None
        """
        similar = self.find_similar_corrections(transaction, top_k=5)
        
        if not similar:
            return None
        
        # Count corrected statuses
        status_counts = {}
        for item in similar:
            if self.use_chromadb:
                status = item.get('metadata', {}).get('corrected_status', '')
            else:
                status = item.get('correction', {}).get('corrected_status', '')
            
            if status:
                status_counts[status] = status_counts.get(status, 0) + 1
        
        if not status_counts:
            return None
        
        # Find most common status
        best_status = max(status_counts, key=status_counts.get)
        confidence = status_counts[best_status] / len(similar) * 100
        
        return {
            'suggested_status': best_status,
            'confidence': round(confidence, 1),
            'based_on_corrections': len(similar),
            'similar_corrections': similar[:3]
        }
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get learning system statistics"""
        if self.use_chromadb:
            total = self.collection.count()
        else:
            total = len(self.corrections)
        
        return {
            'total_corrections': total,
            'storage_method': 'chromadb' if self.use_chromadb else 'json',
            'storage_path': self.storage_path
        }
    
    def _extract_features(self, transaction: Dict) -> Dict:
        """Extract features from transaction for learning"""
        return {
            'vendor_normalized': self._normalize_text(transaction.get('vendor', '')),
            'description_normalized': self._normalize_text(transaction.get('description', '')),
            'amount_range': self._get_amount_range(transaction.get('amount', 0)),
            'gl_code_prefix': str(transaction.get('gl_code', ''))[:2],
            'has_invoice_match': transaction.get('invoice_match', False),
            'has_bank_match': transaction.get('bank_match', False)
        }
    
    def _get_feature_text(self, transaction: Dict) -> str:
        """Get feature text for similarity comparison"""
        parts = [
            str(transaction.get('vendor', '')),
            str(transaction.get('description', '')),
            str(transaction.get('account', '')),
            str(transaction.get('memo', ''))
        ]
        return ' '.join(p for p in parts if p)
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for comparison"""
        import re
        text = str(text).lower().strip()
        text = re.sub(r'[^a-z0-9\s]', '', text)
        return ' '.join(text.split())
    
    def _get_amount_range(self, amount: float) -> str:
        """Categorize amount into ranges"""
        amount = float(amount or 0)
        if amount < 5000:
            return 'under_5k'
        elif amount < 10000:
            return '5k_10k'
        elif amount < 25000:
            return '10k_25k'
        elif amount < 50000:
            return '25k_50k'
        elif amount < 100000:
            return '50k_100k'
        else:
            return 'over_100k'
    
    def _simple_similarity(self, text1: str, text2: str) -> float:
        """Simple word-based similarity"""
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        if not words1 or not words2:
            return 0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union)
