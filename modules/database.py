"""
Database Module - MongoDB Integration
Capital Addition Tool - Harshwal Consulting Services
"""

import os
from datetime import datetime
from pymongo import MongoClient
from bson import ObjectId
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# MongoDB connection
MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
DATABASE_NAME = os.getenv('DATABASE_NAME', 'capital_addition_tool')

# Initialize MongoDB client
client = None
db = None


def get_database():
    """Get MongoDB database connection"""
    global client, db
    
    if db is None:
        try:
            client = MongoClient(MONGODB_URI)
            db = client[DATABASE_NAME]
            # Test connection
            client.admin.command('ping')
            print(f"[OK] Connected to MongoDB: {DATABASE_NAME}")
        except Exception as e:
            print(f"[ERROR] MongoDB connection error: {e}")
            raise e
    
    return db


def close_connection():
    """Close MongoDB connection"""
    global client
    if client:
        client.close()
        print("MongoDB connection closed")


# =====================================================
# PROJECT OPERATIONS
# =====================================================

def create_project(project_data):
    """Create a new project"""
    db = get_database()
    
    project = {
        'name': project_data.get('name', 'Untitled Project'),
        'client': project_data.get('client', ''),
        'description': project_data.get('description', ''),
        'status': 'active',
        'created_at': datetime.utcnow(),
        'updated_at': datetime.utcnow(),
        'gl_file': None,
        'transactions': [],
        'invoices': [],
        'bank_statements': [],
        'validation_results': [],
        'capital_assets': []
    }
    
    result = db.projects.insert_one(project)
    return str(result.inserted_id)


def get_project(project_id):
    """Get project by ID"""
    db = get_database()
    
    try:
        project = db.projects.find_one({'_id': ObjectId(project_id)})
        if project:
            project['_id'] = str(project['_id'])
        return project
    except:
        return None


def get_all_projects():
    """Get all projects"""
    db = get_database()
    
    projects = list(db.projects.find().sort('created_at', -1))
    for project in projects:
        project['_id'] = str(project['_id'])
    
    return projects


def update_project(project_id, update_data):
    """Update project"""
    db = get_database()
    
    update_data['updated_at'] = datetime.utcnow()
    
    result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {'$set': update_data}
    )
    
    return result.modified_count > 0


def delete_project(project_id):
    """Delete project"""
    db = get_database()
    
    result = db.projects.delete_one({'_id': ObjectId(project_id)})
    return result.deleted_count > 0


# =====================================================
# TRANSACTION OPERATIONS
# =====================================================

def save_transactions(project_id, transactions):
    """Save transactions to project"""
    db = get_database()
    
    # Add metadata to each transaction
    for i, trans in enumerate(transactions):
        trans['_index'] = i
        trans['created_at'] = datetime.utcnow()
    
    result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {
            '$set': {
                'transactions': transactions,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    return result.modified_count > 0


def get_transactions(project_id):
    """Get transactions for a project"""
    project = get_project(project_id)
    if project:
        return project.get('transactions', [])
    return []


def update_transaction(project_id, trans_index, update_data):
    """Update a single transaction"""
    db = get_database()
    
    result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {
            '$set': {
                f'transactions.{trans_index}': update_data,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    return result.modified_count > 0


# =====================================================
# INVOICE OPERATIONS
# =====================================================

def save_invoices(project_id, invoices):
    """Save invoices to project"""
    db = get_database()
    
    for inv in invoices:
        inv['uploaded_at'] = datetime.utcnow()
    
    result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {
            '$set': {
                'invoices': invoices,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    return result.modified_count > 0


def get_invoices(project_id):
    """Get invoices for a project"""
    project = get_project(project_id)
    if project:
        return project.get('invoices', [])
    return []


def add_invoice(project_id, invoice_data):
    """Add a single invoice to project"""
    db = get_database()
    
    invoice_data['uploaded_at'] = datetime.utcnow()
    
    result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {
            '$push': {'invoices': invoice_data},
            '$set': {'updated_at': datetime.utcnow()}
        }
    )
    
    return result.modified_count > 0


# =====================================================
# VALIDATION RESULTS OPERATIONS
# =====================================================

def save_validation_results(project_id, results):
    """Save validation results to project"""
    db = get_database()
    
    for result in results:
        result['validated_at'] = datetime.utcnow()
    
    update_result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {
            '$set': {
                'validation_results': results,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    return update_result.modified_count > 0


def get_validation_results(project_id):
    """Get validation results for a project"""
    project = get_project(project_id)
    if project:
        return project.get('validation_results', [])
    return []


# =====================================================
# CAPITAL ASSETS OPERATIONS
# =====================================================

def save_capital_assets(project_id, assets):
    """Save capital assets to project"""
    db = get_database()
    
    for asset in assets:
        asset['approved_at'] = datetime.utcnow()
    
    result = db.projects.update_one(
        {'_id': ObjectId(project_id)},
        {
            '$set': {
                'capital_assets': assets,
                'updated_at': datetime.utcnow()
            }
        }
    )
    
    return result.modified_count > 0


def get_capital_assets(project_id):
    """Get capital assets for a project"""
    project = get_project(project_id)
    if project:
        return project.get('capital_assets', [])
    return []


# =====================================================
# STATISTICS
# =====================================================

def get_project_stats(project_id):
    """Get statistics for a project"""
    project = get_project(project_id)
    
    if not project:
        return None
    
    transactions = project.get('transactions', [])
    validation_results = project.get('validation_results', [])
    capital_assets = project.get('capital_assets', [])
    
    stats = {
        'total_transactions': len(transactions),
        'total_invoices': len(project.get('invoices', [])),
        'validated': len([r for r in validation_results if r.get('status') == 'VALIDATED']),
        'unvalidated': len([r for r in validation_results if r.get('status') == 'UNVALIDATED']),
        'total_capital_assets': len(capital_assets),
        'total_value': sum(float(a.get('amount', 0) or 0) for a in capital_assets)
    }
    
    return stats


# =====================================================
# AUDIT LOG
# =====================================================

def log_action(project_id, action, details=None, user=None):
    """Log an action for audit trail"""
    db = get_database()
    
    log_entry = {
        'project_id': project_id,
        'action': action,
        'details': details or {},
        'user': user or 'system',
        'timestamp': datetime.utcnow()
    }
    
    db.audit_logs.insert_one(log_entry)


def get_audit_logs(project_id, limit=100):
    """Get audit logs for a project"""
    db = get_database()
    
    logs = list(db.audit_logs.find(
        {'project_id': project_id}
    ).sort('timestamp', -1).limit(limit))
    
    for log in logs:
        log['_id'] = str(log['_id'])
    
    return logs