"""Check filter settings and matching transactions"""
import json

# Load the most recent session
with open('uploads/2116b9b5-8069-4bbc-b839-aa20ced46ec9/session_data.json', 'r') as f:
    data = json.load(f)

# Check filter settings
filter_settings = data.get('filter_settings', {})
print('Filter Settings:')
print(f'  Min Amount: {filter_settings.get("min_amount", "N/A")}')
print(f'  GL Codes: {filter_settings.get("gl_codes", "N/A")}')

# Check validation results
validation_results = data.get('validation_results', [])
validated = [v for v in validation_results if v.get('status') == 'VALIDATED']

print(f'\nTotal validated: {len(validated)}')
print('\nValidated transactions:')
for v in validated:
    print(f'  - {v.get("vendor")} | ${v.get("amount")} | Invoice: {v.get("invoice_file", "N/A")}')

# Find transactions that match our target invoices
filtered = data.get('filtered_transactions', [])
print(f'\nFiltered Transactions: {len(filtered)}')

# Look for Spokane Comfort and Architects West in filtered
spokane_matches = [t for t in filtered if 'spokane' in str(t.get('vendor', '')).lower()]
architects_matches = [t for t in filtered if 'architect' in str(t.get('vendor', '')).lower()]

print(f'\nSpokane matches in filtered: {len(spokane_matches)}')
for t in spokane_matches[:5]:
    print(f'  - {t.get("vendor")} | ${t.get("amount")}')

print(f'\nArchitects matches in filtered: {len(architects_matches)}')
for t in architects_matches[:5]:
    print(f'  - {t.get("vendor")} | ${t.get("amount")}')

# Check which amounts are in filtered for the exact amounts we're looking for
target_amounts = [7577.5, 7588.89, 7626.48, 32316.64]
print('\nTransactions with target amounts in filtered:')
for t in filtered:
    amt = float(t.get('amount', 0) or 0)
    if any(abs(amt - target) < 1 for target in target_amounts):
        print(f'  - {t.get("vendor")} | ${amt} | GL: {t.get("gl_code")}')

# Check the full GL transactions for $7577.50 amount
gl_trans = data.get('gl_transactions', [])
print(f'\n\nTransactions with $7577.50 in full GL:')
for t in gl_trans:
    amt = float(t.get('amount', 0) or 0)
    if abs(amt - 7577.5) < 1:
        print(f'  - {t.get("vendor")} | ${amt} | GL: {t.get("gl_code")}')
