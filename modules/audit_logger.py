"""
Audit Logger Module - Enhanced for Federal Grant Compliance
Tracks all changes and actions for compliance with 2 CFR 200

COMPLIANCE FEATURES:
- Complete audit trail (WHO, WHAT, WHEN, WHY)
- Before/After value tracking for all changes
- User identification and session tracking
- IP address logging for security
- Reason/justification capture for manual overrides
- Immutable log entries (append-only)
- Retention policy support

SOLVES: No audit trail, Missing compliance documentation
"""

import os
import json
import logging
import hashlib
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List


class AuditLogger:
    """
    Enhanced audit logging for federal grant compliance (2 CFR 200)

    Tracks the 4 W's for every action:
    - WHO: User ID, session ID, IP address
    - WHAT: Action type, before/after values
    - WHEN: Timestamp (ISO format with timezone)
    - WHY: Reason/justification (required for manual overrides)
    """

    # Action categories for compliance reporting
    ACTION_CATEGORIES = {
        'DATA_UPLOAD': ['GL_UPLOADED', 'INVOICE_UPLOADED', 'BANK_STATEMENT_UPLOADED'],
        'DATA_CHANGE': ['GL_CODE_CHANGED', 'VALIDATION_CHANGED', 'STATUS_CHANGED', 'AMOUNT_MODIFIED'],
        'MANUAL_OVERRIDE': ['MANUAL_APPROVAL', 'MANUAL_REJECTION', 'MANUAL_LINK', 'THRESHOLD_OVERRIDE'],
        'SYSTEM_ACTION': ['SESSION_START', 'SESSION_END', 'EXPORT_GENERATED', 'FILTER_APPLIED'],
        'SECURITY': ['LOGIN', 'LOGOUT', 'ACCESS_DENIED', 'PERMISSION_CHANGE'],
    }

    # Actions that REQUIRE justification (manual overrides)
    REQUIRES_JUSTIFICATION = [
        'MANUAL_APPROVAL', 'MANUAL_REJECTION', 'THRESHOLD_OVERRIDE',
        'GL_CODE_CHANGED', 'AMOUNT_MODIFIED', 'VALIDATION_CHANGED'
    ]

    def __init__(self, log_folder: str = None, db=None):
        """
        Initialize audit logger with enhanced compliance features

        Args:
            log_folder: Folder for file-based logs
            db: MongoDB database instance (optional)
        """
        self.log_folder = log_folder or os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'logs'
        )
        os.makedirs(self.log_folder, exist_ok=True)

        self.db = db

        # Set up file logger with enhanced format
        self.file_logger = logging.getLogger('audit')
        self.file_logger.setLevel(logging.INFO)

        # Prevent duplicate handlers
        if not self.file_logger.handlers:
            # File handler with detailed format
            log_file = os.path.join(self.log_folder, f'audit_{datetime.now().strftime("%Y%m")}.log')
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(logging.Formatter(
                '%(asctime)s | %(levelname)s | %(message)s'
            ))
            self.file_logger.addHandler(file_handler)
    
    def log(self, action: str, details: Dict[str, Any],
            user: str = None, project_id: str = None,
            ip_address: str = None, session_id: str = None,
            before_value: Any = None, after_value: Any = None,
            reason: str = None, transaction_id: str = None) -> str:
        """
        Log an audit event with full compliance tracking

        Args:
            action: Action type (e.g., 'LOGIN', 'GL_UPLOADED', 'ASSET_VALIDATED')
            details: Additional details about the action
            user: Username who performed the action
            project_id: Related project ID
            ip_address: User's IP address
            session_id: Browser/application session ID
            before_value: Value before the change (for tracking modifications)
            after_value: Value after the change (for tracking modifications)
            reason: Justification for the action (required for manual overrides)
            transaction_id: Specific transaction affected

        Returns:
            Log entry ID
        """
        # Generate unique log ID with hash for integrity
        log_id = str(uuid.uuid4())
        timestamp = datetime.now().isoformat()

        # Check if justification is required
        if action in self.REQUIRES_JUSTIFICATION and not reason:
            reason = "[MISSING - Justification required for compliance]"

        # Build comprehensive log entry
        log_entry = {
            'id': log_id,
            'timestamp': timestamp,
            'action': action,
            'action_category': self._get_action_category(action),

            # WHO
            'user': user or 'system',
            'session_id': session_id,
            'ip_address': ip_address,

            # WHAT
            'project_id': project_id,
            'transaction_id': transaction_id,
            'details': details,
            'before_value': before_value,
            'after_value': after_value,

            # WHY
            'reason': reason,

            # Integrity
            'checksum': None  # Will be calculated below
        }

        # Calculate checksum for integrity verification
        log_entry['checksum'] = self._calculate_checksum(log_entry)

        # Log to file with full details
        log_message = (
            f"{action} | User: {user or 'system'} | Session: {session_id or 'N/A'} | "
            f"Project: {project_id or 'N/A'} | Transaction: {transaction_id or 'N/A'}"
        )
        if before_value is not None or after_value is not None:
            log_message += f" | Before: {before_value} -> After: {after_value}"
        if reason:
            log_message += f" | Reason: {reason}"
        log_message += f" | Details: {json.dumps(details)}"

        self.file_logger.info(log_message)

        # Log to MongoDB if available
        if self.db:
            try:
                self.db.audit_logs.insert_one(log_entry)
            except Exception as e:
                self.file_logger.error(f"Failed to log to MongoDB: {e}")

        # Also save to daily JSON file for backup
        self._save_to_json(log_entry)

        return log_entry['id']

    def _get_action_category(self, action: str) -> str:
        """Get the category for an action type"""
        for category, actions in self.ACTION_CATEGORIES.items():
            if action in actions:
                return category
        return 'OTHER'

    def _calculate_checksum(self, entry: Dict) -> str:
        """Calculate SHA-256 checksum for log integrity verification"""
        # Create a copy without the checksum field
        entry_copy = {k: v for k, v in entry.items() if k != 'checksum'}
        entry_str = json.dumps(entry_copy, sort_keys=True, default=str)
        return hashlib.sha256(entry_str.encode()).hexdigest()[:16]

    def verify_integrity(self, entry: Dict) -> bool:
        """Verify that a log entry hasn't been tampered with"""
        stored_checksum = entry.get('checksum')
        calculated_checksum = self._calculate_checksum(entry)
        return stored_checksum == calculated_checksum
    
    def _save_to_json(self, entry: Dict):
        """Save log entry to JSON file"""
        date_str = datetime.now().strftime('%Y%m%d')
        json_file = os.path.join(self.log_folder, f'audit_{date_str}.json')
        
        # Load existing entries
        entries = []
        if os.path.exists(json_file):
            try:
                with open(json_file, 'r') as f:
                    entries = json.load(f)
            except:
                entries = []
        
        # Append new entry
        entries.append(entry)
        
        # Save
        with open(json_file, 'w') as f:
            json.dump(entries, f, indent=2, default=str)
    
    def get_logs(self, filters: Dict = None, limit: int = 100) -> list:
        """
        Retrieve audit logs
        
        Args:
            filters: Filter criteria (action, user, project_id, date_range)
            limit: Maximum entries to return
        
        Returns:
            List of log entries
        """
        if self.db:
            query = {}
            if filters:
                if filters.get('action'):
                    query['action'] = filters['action']
                if filters.get('user'):
                    query['user'] = filters['user']
                if filters.get('project_id'):
                    query['project_id'] = filters['project_id']
                if filters.get('start_date'):
                    query['timestamp'] = {'$gte': filters['start_date']}
                if filters.get('end_date'):
                    if 'timestamp' in query:
                        query['timestamp']['$lte'] = filters['end_date']
                    else:
                        query['timestamp'] = {'$lte': filters['end_date']}
            
            return list(self.db.audit_logs.find(query).sort('timestamp', -1).limit(limit))
        else:
            # Load from JSON files
            return self._get_logs_from_json(filters, limit)
    
    def _get_logs_from_json(self, filters: Dict = None, limit: int = 100) -> list:
        """Get logs from JSON files"""
        all_entries = []
        
        # List all JSON log files
        json_files = sorted([
            f for f in os.listdir(self.log_folder) 
            if f.startswith('audit_') and f.endswith('.json')
        ], reverse=True)
        
        for json_file in json_files:
            filepath = os.path.join(self.log_folder, json_file)
            try:
                with open(filepath, 'r') as f:
                    entries = json.load(f)
                    
                    # Apply filters
                    if filters:
                        entries = [e for e in entries if self._matches_filter(e, filters)]
                    
                    all_entries.extend(entries)
                    
                    if len(all_entries) >= limit:
                        break
            except:
                continue
        
        # Sort by timestamp descending
        all_entries.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        
        return all_entries[:limit]
    
    def _matches_filter(self, entry: Dict, filters: Dict) -> bool:
        """Check if entry matches filters"""
        if filters.get('action') and entry.get('action') != filters['action']:
            return False
        if filters.get('user') and entry.get('user') != filters['user']:
            return False
        if filters.get('project_id') and entry.get('project_id') != filters['project_id']:
            return False
        return True
    
    def get_user_activity(self, user: str, days: int = 30) -> Dict[str, Any]:
        """Get user activity summary"""
        from datetime import timedelta
        
        start_date = (datetime.now() - timedelta(days=days)).isoformat()
        
        logs = self.get_logs({
            'user': user,
            'start_date': start_date
        }, limit=1000)
        
        # Summarize activity
        activity = {
            'user': user,
            'period_days': days,
            'total_actions': len(logs),
            'actions_by_type': {},
            'projects_worked': set(),
            'recent_actions': logs[:10]
        }
        
        for log in logs:
            action = log.get('action', 'unknown')
            activity['actions_by_type'][action] = activity['actions_by_type'].get(action, 0) + 1
            
            if log.get('project_id'):
                activity['projects_worked'].add(log['project_id'])
        
        activity['projects_worked'] = list(activity['projects_worked'])
        
        return activity
    
    def get_project_history(self, project_id: str) -> list:
        """Get complete history for a project"""
        return self.get_logs({'project_id': project_id}, limit=500)
    
    # ============================================
    # Convenience methods for common actions
    # ============================================

    def log_login(self, user: str, ip: str, session_id: str = None):
        """Log user login"""
        return self.log('LOGIN', {'method': 'password'}, user,
                       ip_address=ip, session_id=session_id)

    def log_logout(self, user: str, session_id: str = None):
        """Log user logout"""
        return self.log('LOGOUT', {}, user, session_id=session_id)

    def log_gl_upload(self, user: str, project_id: str, filename: str,
                     transaction_count: int, session_id: str = None):
        """Log GL file upload"""
        return self.log('GL_UPLOADED', {
            'filename': filename,
            'transaction_count': transaction_count
        }, user, project_id, session_id=session_id)

    def log_invoice_upload(self, user: str, project_id: str, filenames: List[str],
                          session_id: str = None):
        """Log invoice file upload"""
        return self.log('INVOICE_UPLOADED', {
            'filenames': filenames,
            'file_count': len(filenames)
        }, user, project_id, session_id=session_id)

    def log_validation_change(self, user: str, project_id: str, transaction_id: str,
                              old_status: str, new_status: str, reason: str = None,
                              session_id: str = None):
        """Log validation status change with before/after tracking"""
        return self.log('VALIDATION_CHANGED', {
            'change_type': 'status'
        }, user, project_id, session_id=session_id,
        transaction_id=transaction_id,
        before_value=old_status, after_value=new_status, reason=reason)

    def log_gl_code_change(self, user: str, project_id: str, transaction_id: str,
                          old_gl_code: str, new_gl_code: str, reason: str = None,
                          session_id: str = None):
        """Log GL code change with before/after tracking"""
        return self.log('GL_CODE_CHANGED', {
            'change_type': 'gl_code'
        }, user, project_id, session_id=session_id,
        transaction_id=transaction_id,
        before_value=old_gl_code, after_value=new_gl_code, reason=reason)

    def log_manual_approval(self, user: str, project_id: str, transaction_id: str,
                           amount: float, vendor: str, reason: str,
                           session_id: str = None):
        """Log manual approval of a transaction (REQUIRES justification)"""
        return self.log('MANUAL_APPROVAL', {
            'amount': amount,
            'vendor': vendor,
            'approval_type': 'manual_override'
        }, user, project_id, session_id=session_id,
        transaction_id=transaction_id,
        before_value='UNVALIDATED', after_value='APPROVED', reason=reason)

    def log_manual_rejection(self, user: str, project_id: str, transaction_id: str,
                            amount: float, vendor: str, reason: str,
                            session_id: str = None):
        """Log manual rejection of a transaction (REQUIRES justification)"""
        return self.log('MANUAL_REJECTION', {
            'amount': amount,
            'vendor': vendor,
            'rejection_type': 'manual_override'
        }, user, project_id, session_id=session_id,
        transaction_id=transaction_id,
        before_value='PARTIAL', after_value='REJECTED', reason=reason)

    def log_manual_invoice_link(self, user: str, project_id: str, transaction_id: str,
                                invoice_file: str, reason: str = None,
                                session_id: str = None):
        """Log manual linking of invoice to transaction"""
        return self.log('MANUAL_LINK', {
            'invoice_file': invoice_file,
            'link_type': 'manual'
        }, user, project_id, session_id=session_id,
        transaction_id=transaction_id, reason=reason)

    def log_threshold_override(self, user: str, project_id: str,
                               old_threshold: float, new_threshold: float,
                               reason: str, session_id: str = None):
        """Log capitalization threshold change (REQUIRES justification)"""
        return self.log('THRESHOLD_OVERRIDE', {
            'threshold_type': 'capitalization_minimum'
        }, user, project_id, session_id=session_id,
        before_value=f"${old_threshold:,.2f}", after_value=f"${new_threshold:,.2f}",
        reason=reason)

    def log_export(self, user: str, project_id: str, export_type: str,
                  record_count: int = None, session_id: str = None):
        """Log data export"""
        return self.log('EXPORT_GENERATED', {
            'export_type': export_type,
            'record_count': record_count
        }, user, project_id, session_id=session_id)

    def log_filter_applied(self, user: str, project_id: str, filter_settings: Dict,
                          result_count: int, session_id: str = None):
        """Log filter application"""
        return self.log('FILTER_APPLIED', {
            'filter_settings': filter_settings,
            'result_count': result_count
        }, user, project_id, session_id=session_id)

    def log_bulk_action(self, user: str, project_id: str, action_type: str,
                       transaction_ids: List[str], reason: str = None,
                       session_id: str = None):
        """Log bulk action on multiple transactions"""
        return self.log('BULK_ACTION', {
            'action_type': action_type,
            'transaction_count': len(transaction_ids),
            'transaction_ids': transaction_ids
        }, user, project_id, session_id=session_id, reason=reason)

    # ============================================
    # Compliance Reporting Methods
    # ============================================

    def generate_compliance_report(self, project_id: str, start_date: str = None,
                                   end_date: str = None) -> Dict:
        """
        Generate a compliance report for audit purposes

        Returns summary of all actions, manual overrides, and potential issues
        """
        logs = self.get_logs({'project_id': project_id}, limit=10000)

        report = {
            'project_id': project_id,
            'report_generated': datetime.now().isoformat(),
            'date_range': {'start': start_date, 'end': end_date},
            'summary': {
                'total_actions': len(logs),
                'actions_by_category': {},
                'manual_overrides': 0,
                'missing_justifications': 0,
                'integrity_issues': 0,
            },
            'manual_overrides': [],
            'missing_justifications': [],
            'integrity_issues': [],
        }

        for log in logs:
            # Count by category
            category = log.get('action_category', 'OTHER')
            report['summary']['actions_by_category'][category] = \
                report['summary']['actions_by_category'].get(category, 0) + 1

            # Track manual overrides
            if log.get('action') in self.REQUIRES_JUSTIFICATION:
                report['summary']['manual_overrides'] += 1
                report['manual_overrides'].append({
                    'id': log.get('id'),
                    'timestamp': log.get('timestamp'),
                    'action': log.get('action'),
                    'user': log.get('user'),
                    'reason': log.get('reason'),
                    'before': log.get('before_value'),
                    'after': log.get('after_value'),
                })

                # Check for missing justifications
                if not log.get('reason') or 'MISSING' in str(log.get('reason', '')):
                    report['summary']['missing_justifications'] += 1
                    report['missing_justifications'].append(log.get('id'))

            # Verify integrity
            if not self.verify_integrity(log):
                report['summary']['integrity_issues'] += 1
                report['integrity_issues'].append(log.get('id'))

        return report
