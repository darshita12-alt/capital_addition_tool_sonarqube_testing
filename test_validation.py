import sys
sys.path.append('.')
from modules.gl_parser import GLParser
from modules.invoice_processor import InvoiceProcessor
from modules.validator import Validator
import os

# Parse GL
gl_parser = GLParser()
gl_filepath = r'C:\Users\sanjana.thakur\Desktop\ca test\Spokane GL 24-25_12.10.2025_Final (1).xlsx'
transactions = gl_parser.parse(gl_filepath)

# Process invoices
invoice_processor = InvoiceProcessor()
test_folder = r'C:\Users\sanjana.thakur\Desktop\ca test'
invoices = []
for f in os.listdir(test_folder):
    if f.endswith('.pdf'):
        filepath = os.path.join(test_folder, f)
        data = invoice_processor.extract_data(filepath)
        invoices.append(data)

print('=' * 60)
print('INVOICES LOADED:')
print('=' * 60)
for inv in invoices:
    print(f'  {inv.get("filename")}: vendor="{inv.get("vendor", "")}" amount=${inv.get("amount", 0):,.2f}')

# Run validation
validator = Validator()
results = validator.validate_transactions(transactions, invoices, [])

validated = [r for r in results if r.get('status') == 'VALIDATED']

print('=' * 60)
print('VALIDATION RESULTS:')
print('=' * 60)
print(f'Total transactions: {len(transactions)}')
print(f'Total validated: {len(validated)}')

print()
print('VALIDATED TRANSACTIONS:')
print('-' * 60)
for r in validated:
    print(f'  Transaction: {r.get("vendor", "N/A")} | ${r.get("amount", 0):,.2f} | {r.get("date", "N/A")}')
    print(f'  Matched to:  {r.get("invoice_file")} | {r.get("invoice_vendor")} | ${r.get("invoice_amount", 0):,.2f}')
    print(f'  Confidence:  {r.get("invoice_confidence")}')
    print()
