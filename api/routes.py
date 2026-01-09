"""
API Routes - REST API Endpoints
Capital Addition Tool - Harshwal Consulting Services
"""

import os
from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from datetime import datetime

from modules.database import (
    create_project, get_project, get_all_projects, update_project, delete_project,
    save_transactions, get_transactions, update_transaction,
    save_invoices, get_invoices, add_invoice,
    save_validation_results, get_validation_results,
    save_capital_assets, get_capital_assets,
    get_project_stats, log_action, get_audit_logs
)
from modules.gl_parser import GLParser
from modules.invoice_processor import InvoiceProcessor
from modules.validator import Validator

# Create Blueprint
api = Blueprint('api', __name__, url_prefix='/api')


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def success_response(data=None, message="Success"):
    """Return success response"""
    return jsonify({
        'success': True,
        'message': message,
        'data': data
    }), 200


def error_response(message="Error", status_code=400):
    """Return error response"""
    return jsonify({
        'success': False,
        'message': message,
        'data': None
    }), status_code


# =====================================================
# PROJECT ENDPOINTS
# =====================================================

@api.route('/projects', methods=['GET'])
def api_get_projects():
    """Get all projects"""
    try:
        projects = get_all_projects()
        return success_response(projects, f"Found {len(projects)} projects")
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects', methods=['POST'])
def api_create_project():
    """Create a new project"""
    try:
        data = request.get_json()
        
        if not data or not data.get('name'):
            return error_response("Project name is required")
        
        project_id = create_project(data)
        log_action(project_id, 'project_created', {'name': data.get('name')})
        
        return success_response({'project_id': project_id}, "Project created successfully")
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>', methods=['GET'])
def api_get_project(project_id):
    """Get project by ID"""
    try:
        project = get_project(project_id)
        
        if not project:
            return error_response("Project not found", 404)
        
        return success_response(project)
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>', methods=['PUT'])
def api_update_project(project_id):
    """Update project"""
    try:
        data = request.get_json()
        
        if update_project(project_id, data):
            log_action(project_id, 'project_updated', data)
            return success_response(message="Project updated successfully")
        else:
            return error_response("Project not found", 404)
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>', methods=['DELETE'])
def api_delete_project(project_id):
    """Delete project"""
    try:
        if delete_project(project_id):
            return success_response(message="Project deleted successfully")
        else:
            return error_response("Project not found", 404)
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>/stats', methods=['GET'])
def api_get_project_stats(project_id):
    """Get project statistics"""
    try:
        stats = get_project_stats(project_id)
        
        if not stats:
            return error_response("Project not found", 404)
        
        return success_response(stats)
    except Exception as e:
        return error_response(str(e), 500)


# =====================================================
# GL UPLOAD ENDPOINTS
# =====================================================

@api.route('/projects/<project_id>/upload-gl', methods=['POST'])
def api_upload_gl(project_id):
    """Upload GL file and parse transactions"""
    try:
        if 'file' not in request.files:
            return error_response("No file provided")
        
        file = request.files['file']
        
        if file.filename == '':
            return error_response("No file selected")
        
        # Check file extension
        allowed_extensions = {'.xlsx', '.xls', '.csv'}
        ext = os.path.splitext(file.filename)[1].lower()
        
        if ext not in allowed_extensions:
            return error_response(f"Invalid file type. Allowed: {allowed_extensions}")
        
        # Save file temporarily
        filename = secure_filename(file.filename)
        upload_folder = os.path.join('uploads', project_id)
        os.makedirs(upload_folder, exist_ok=True)
        filepath = os.path.join(upload_folder, filename)
        file.save(filepath)
        
        # Parse GL file
        parser = GLParser()
        transactions = parser.parse(filepath)
        
        if not transactions:
            return error_response("No transactions found in file")
        
        # Save to database
        save_transactions(project_id, transactions)
        update_project(project_id, {'gl_file': filename})
        log_action(project_id, 'gl_uploaded', {'filename': filename, 'count': len(transactions)})
        
        return success_response({
            'filename': filename,
            'transaction_count': len(transactions),
            'transactions': transactions[:10]  # Return first 10 for preview
        }, "GL file uploaded and parsed successfully")
        
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>/transactions', methods=['GET'])
def api_get_transactions(project_id):
    """Get transactions for a project"""
    try:
        transactions = get_transactions(project_id)
        return success_response({
            'count': len(transactions),
            'transactions': transactions
        })
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>/transactions/<int:trans_index>', methods=['PUT'])
def api_update_transaction(project_id, trans_index):
    """Update a single transaction"""
    try:
        data = request.get_json()
        
        if update_transaction(project_id, trans_index, data):
            log_action(project_id, 'transaction_updated', {'index': trans_index})
            return success_response(message="Transaction updated successfully")
        else:
            return error_response("Transaction not found", 404)
    except Exception as e:
        return error_response(str(e), 500)


# =====================================================
# INVOICE ENDPOINTS
# =====================================================

@api.route('/projects/<project_id>/upload-invoices', methods=['POST'])
def api_upload_invoices(project_id):
    """Upload invoice files"""
    try:
        if 'files' not in request.files:
            return error_response("No files provided")
        
        files = request.files.getlist('files')
        
        if not files:
            return error_response("No files selected")
        
        # Create upload folder
        upload_folder = os.path.join('uploads', project_id, 'invoices')
        os.makedirs(upload_folder, exist_ok=True)
        
        processor = InvoiceProcessor()
        invoices = []
        
        for file in files:
            if file.filename:
                filename = secure_filename(file.filename)
                filepath = os.path.join(upload_folder, filename)
                file.save(filepath)
                
                # Extract invoice data
                invoice_data = processor.extract_data(filepath)
                invoices.append(invoice_data)
        
        # Save to database
        save_invoices(project_id, invoices)
        log_action(project_id, 'invoices_uploaded', {'count': len(invoices)})
        
        return success_response({
            'count': len(invoices),
            'invoices': invoices
        }, f"Uploaded {len(invoices)} invoices successfully")
        
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>/invoices', methods=['GET'])
def api_get_invoices(project_id):
    """Get invoices for a project"""
    try:
        invoices = get_invoices(project_id)
        return success_response({
            'count': len(invoices),
            'invoices': invoices
        })
    except Exception as e:
        return error_response(str(e), 500)


# =====================================================
# VALIDATION ENDPOINTS
# =====================================================

@api.route('/projects/<project_id>/validate', methods=['POST'])
def api_validate_transactions(project_id):
    """Run validation on transactions"""
    try:
        project = get_project(project_id)
        
        if not project:
            return error_response("Project not found", 404)
        
        transactions = project.get('transactions', [])
        invoices = project.get('invoices', [])
        bank_statements = project.get('bank_statements', [])
        
        if not transactions:
            return error_response("No transactions to validate")
        
        # Run validation
        validator = Validator()
        results = validator.validate_transactions(transactions, invoices, bank_statements)
        summary = validator.get_validation_summary(results)

        # Only save validated results (to avoid MongoDB document too large error)
        validated_results = [r for r in results if r.get('status') == 'VALIDATED']
        save_validation_results(project_id, validated_results)
        log_action(project_id, 'validation_completed', summary)

        return success_response({
            'summary': summary,
            'results': validated_results
        }, "Validation completed successfully")
        
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>/validation-results', methods=['GET'])
def api_get_validation_results(project_id):
    """Get validation results"""
    try:
        results = get_validation_results(project_id)
        
        # Calculate summary
        summary = {
            'total': len(results),
            'validated': len([r for r in results if r.get('status') == 'VALIDATED']),
            'partial': len([r for r in results if r.get('status') == 'PARTIAL']),
            'unvalidated': len([r for r in results if r.get('status') == 'UNVALIDATED'])
        }
        
        return success_response({
            'summary': summary,
            'results': results
        })
    except Exception as e:
        return error_response(str(e), 500)


@api.route('/projects/<project_id>/approve-assets', methods=['POST'])
def api_approve_assets(project_id):
    """Approve selected assets as capital assets"""
    try:
        data = request.get_json()
        approved_indices = data.get('approved_indices', [])
        
        results = get_validation_results(project_id)
        
        if not results:
            return error_response("No validation results found")
        
        # Get approved assets
        capital_assets = []
        for idx in approved_indices:
            if 0 <= idx < len(results):
                asset = results[idx].copy()
                asset['approved'] = True
                capital_assets.append(asset)
        
        # Save capital assets
        save_capital_assets(project_id, capital_assets)
        log_action(project_id, 'assets_approved', {'count': len(capital_assets)})
        
        return success_response({
            'count': len(capital_assets),
            'capital_assets': capital_assets
        }, f"Approved {len(capital_assets)} capital assets")
        
    except Exception as e:
        return error_response(str(e), 500)


# =====================================================
# CAPITAL ASSETS ENDPOINTS
# =====================================================

@api.route('/projects/<project_id>/capital-assets', methods=['GET'])
def api_get_capital_assets(project_id):
    """Get capital assets"""
    try:
        assets = get_capital_assets(project_id)
        
        total_value = sum(float(a.get('amount', 0) or 0) for a in assets)
        
        return success_response({
            'count': len(assets),
            'total_value': total_value,
            'assets': assets
        })
    except Exception as e:
        return error_response(str(e), 500)


# =====================================================
# AUDIT LOG ENDPOINTS
# =====================================================

@api.route('/projects/<project_id>/audit-logs', methods=['GET'])
def api_get_audit_logs(project_id):
    """Get audit logs for a project"""
    try:
        limit = request.args.get('limit', 100, type=int)
        logs = get_audit_logs(project_id, limit)
        
        return success_response({
            'count': len(logs),
            'logs': logs
        })
    except Exception as e:
        return error_response(str(e), 500)


# =====================================================
# HEALTH CHECK
# =====================================================

@api.route('/health', methods=['GET'])
def api_health_check():
    """API health check"""
    return success_response({
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat()
    }, "API is running")