"""Debug KIA invoice extraction"""
from modules.invoice_processor import InvoiceProcessor
import re

filepath = r'C:\Users\sanjana.thakur\Desktop\ca\AP-2024KIASportage EPAOutreach-30000.pdf'
processor = InvoiceProcessor()
result = processor.extract_data(filepath)

raw = result.get('raw_text', '')

print('Looking for amounts in PDF:')
print('=' * 60)

# Find all dollar amounts
amounts = re.findall(r'\$[\d,]+\.?\d*|\b\d{1,3}(?:,\d{3})+(?:\.\d{2})?\b', raw)
print(f'\nAll amounts found:')
for amt in amounts[:30]:
    print(f'  {amt}')

# Look for 30000
print('\n' + '=' * 60)
if '30000' in raw or '30,000' in raw:
    print('Found 30000 in text!')
    idx = raw.find('30000') if '30000' in raw else raw.find('30,000')
    print(f'Context: ...{raw[max(0,idx-100):idx+100]}...')
else:
    print('30000 NOT found in extracted text')

# Print full text
print('\n' + '=' * 60)
print('FULL EXTRACTED TEXT:')
print('=' * 60)
print(raw)
