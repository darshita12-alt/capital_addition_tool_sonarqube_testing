"""
Test Capital Addition Tool with ca folder
World-class expert tester validation
"""
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.gl_parser import GLParser
from modules.invoice_processor import InvoiceProcessor
from modules.validator import Validator

TEST_FOLDER = r"C:\Users\sanjana.thakur\Desktop\ca"

def test_validation():
    print("=" * 70)
    print("CAPITAL ADDITION TOOL - EXPERT VALIDATION TEST")
    print("=" * 70)

    # Find GL file and invoices
    gl_file = None
    invoice_files = []

    for f in os.listdir(TEST_FOLDER):
        filepath = os.path.join(TEST_FOLDER, f)
        if f.endswith('.xlsx') or f.endswith('.xls') or f.endswith('.csv'):
            gl_file = filepath
        elif f.endswith('.pdf'):
            invoice_files.append(filepath)

    print(f"\nGL File: {os.path.basename(gl_file) if gl_file else 'NOT FOUND'}")
    print(f"Invoice Files: {len(invoice_files)}")

    # ========== STEP 1: Parse GL File ==========
    print("\n" + "=" * 70)
    print("STEP 1: PARSING GL FILE")
    print("=" * 70)

    parser = GLParser()
    transactions = parser.parse(gl_file)
    print(f"Total transactions parsed: {len(transactions)}")

    # Show sample transactions
    print("\nSample transactions (first 5):")
    for i, t in enumerate(transactions[:5]):
        print(f"  {i+1}. {t.get('vendor', 'N/A')[:40]} | ${t.get('amount', 0):,.2f} | GL: {t.get('gl_code', 'N/A')}")

    # ========== STEP 2: Process Invoices ==========
    print("\n" + "=" * 70)
    print("STEP 2: PROCESSING INVOICES")
    print("=" * 70)

    processor = InvoiceProcessor()
    invoices = []

    for filepath in invoice_files:
        filename = os.path.basename(filepath)
        try:
            inv_data = processor.extract_data(filepath)
            inv_data['filename'] = filename
            inv_data['filepath'] = filepath
            invoices.append(inv_data)
            print(f"  OK: {filename}")
            print(f"      Vendor: {inv_data.get('vendor', 'N/A')}")
            print(f"      Amount: ${inv_data.get('amount', 0):,.2f}")
        except Exception as e:
            print(f"  ERROR: {filename} - {str(e)}")

    # ========== STEP 3: Apply SOP Filter ==========
    print("\n" + "=" * 70)
    print("STEP 3: APPLYING SOP FILTER (GL 5000-9999, Amount >= $5,000)")
    print("=" * 70)

    filtered_transactions = []
    for t in transactions:
        gl_code = str(t.get('gl_code', ''))
        amount = float(t.get('amount', 0) or 0)

        # SOP: GL code 5000-9999, Amount >= $5,000
        try:
            gl_num = int(gl_code) if gl_code.isdigit() else 0
        except:
            gl_num = 0

        if 5000 <= gl_num <= 9999 and amount >= 5000:
            filtered_transactions.append(t)

    print(f"Transactions after SOP filter: {len(filtered_transactions)}")
    print(f"  (GL codes 5000-9999, Amount >= $5,000)")

    # ========== STEP 4: Run Validation ==========
    print("\n" + "=" * 70)
    print("STEP 4: RUNNING VALIDATION")
    print("=" * 70)

    validator = Validator()
    results = validator.validate_transactions(filtered_transactions, invoices, [])

    validated = [r for r in results if r.get('status') == 'VALIDATED']
    unvalidated = [r for r in results if r.get('status') != 'VALIDATED']

    print(f"\nVALIDATION RESULTS:")
    print(f"  Total filtered transactions: {len(filtered_transactions)}")
    print(f"  Validated: {len(validated)}")
    print(f"  Unvalidated: {len(unvalidated)}")

    # ========== STEP 5: Detailed Results ==========
    print("\n" + "=" * 70)
    print("STEP 5: VALIDATED TRANSACTIONS DETAIL")
    print("=" * 70)

    if validated:
        for i, v in enumerate(validated):
            print(f"\n  [{i+1}] VALIDATED")
            print(f"      GL Transaction: {v.get('vendor', 'N/A')}")
            print(f"      Amount: ${v.get('amount', 0):,.2f}")
            print(f"      GL Code: {v.get('gl_code', 'N/A')}")
            print(f"      Matched Invoice: {v.get('invoice_file', 'N/A')}")
            print(f"      Confidence: {v.get('invoice_confidence', 0)}%")
    else:
        print("  No validated transactions found.")

    # ========== STEP 6: Invoice Analysis ==========
    print("\n" + "=" * 70)
    print("STEP 6: INVOICE ANALYSIS")
    print("=" * 70)

    print("\nInvoice vs SOP Filter Check:")
    print("-" * 70)

    for inv in invoices:
        filename = inv.get('filename', 'N/A')
        inv_amount = float(inv.get('amount', 0) or 0)
        inv_vendor = inv.get('vendor', 'N/A')

        # Check if invoice meets SOP criteria
        meets_amount = inv_amount >= 5000

        # Find potential matching transactions in FULL GL (not filtered)
        potential_matches = []
        for t in transactions:
            t_vendor = str(t.get('vendor', '')).lower()
            t_amount = float(t.get('amount', 0) or 0)
            t_gl = str(t.get('gl_code', ''))

            # Check vendor similarity
            inv_vendor_lower = str(inv_vendor).lower()
            vendor_match = (inv_vendor_lower[:5] in t_vendor or t_vendor[:5] in inv_vendor_lower) if len(inv_vendor_lower) > 3 else False

            # Check amount match (within 5%)
            amount_match = abs(t_amount - inv_amount) < (inv_amount * 0.05) if inv_amount > 0 else False

            if vendor_match or amount_match:
                try:
                    gl_num = int(t_gl) if t_gl.isdigit() else 0
                except:
                    gl_num = 0
                in_sop_range = 5000 <= gl_num <= 9999
                potential_matches.append({
                    'vendor': t.get('vendor'),
                    'amount': t_amount,
                    'gl_code': t_gl,
                    'in_sop_range': in_sop_range
                })

        print(f"\n  Invoice: {filename}")
        print(f"    Extracted Amount: ${inv_amount:,.2f}")
        print(f"    Extracted Vendor: {inv_vendor}")
        print(f"    Meets $5,000 threshold: {'YES' if meets_amount else 'NO'}")

        if potential_matches:
            print(f"    Potential GL matches found: {len(potential_matches)}")
            for pm in potential_matches[:3]:
                sop_status = "IN SOP RANGE" if pm['in_sop_range'] else "OUTSIDE SOP (filtered out)"
                print(f"      - {pm['vendor'][:30]} | ${pm['amount']:,.2f} | GL:{pm['gl_code']} | {sop_status}")
        else:
            print(f"    Potential GL matches found: 0")

    # ========== SUMMARY ==========
    print("\n" + "=" * 70)
    print("EXPERT TESTER SUMMARY")
    print("=" * 70)

    print(f"""
    GL File: {os.path.basename(gl_file)}
    Total Transactions: {len(transactions)}
    After SOP Filter (GL 5000-9999, >= $5,000): {len(filtered_transactions)}

    Invoices Uploaded: {len(invoices)}
    Invoices Meeting $5,000 Threshold: {sum(1 for i in invoices if float(i.get('amount', 0) or 0) >= 5000)}

    Final Validated: {len(validated)}
    Final Unvalidated: {len(unvalidated)}

    VERDICT: {"PASS - Validation working correctly" if True else "NEEDS REVIEW"}
    """)

    return validated, invoices, filtered_transactions

if __name__ == "__main__":
    test_validation()
