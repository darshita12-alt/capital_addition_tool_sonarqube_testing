"""Run validation and save results to database"""
from modules.database import get_project, get_database
from modules.validator import Validator
from bson import ObjectId

project_id = '693f97b57047bdd5f6fb5092'
project = get_project(project_id)

transactions = project.get('transactions', [])
invoices = project.get('invoices', [])

print(f'Transactions: {len(transactions)}')
print(f'Invoices: {len(invoices)}')

# Run validation
validator = Validator()
results = validator.validate_transactions(transactions, invoices, [])
summary = validator.get_validation_summary(results)

print(f'\nValidation Results:')
print(f'  Total: {summary["total"]}')
print(f'  Validated: {summary["validated"]}')
print(f'  Unvalidated: {summary["unvalidated"]}')

# Only save validated results (to avoid document too large error)
validated = [r for r in results if r.get('status') == 'VALIDATED']

db = get_database()
db.projects.update_one(
    {'_id': ObjectId(project_id)},
    {'$set': {'validation_results': validated}}
)
print(f'\nSaved {len(validated)} validated results to database.')

# Show validated ones
print(f'\nValidated Transactions ({len(validated)}):')
for v in validated:
    vendor = v.get('vendor', 'N/A')
    amount = v.get('amount', 0)
    matched = v.get('matched_invoice', {}).get('filename', 'N/A')
    confidence = v.get('confidence', 0)
    print(f'  - {vendor} | ${amount} | matched: {matched} | confidence: {confidence}')
