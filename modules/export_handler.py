"""
Export Handler Module
Generates Excel reports and exports for capital assets
Harshwal Consulting Services
"""

import os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
import pandas as pd


class ExportHandler:
    """Handle exports for capital asset reports - Enhanced for compliance"""

    # Asset categories with useful life per IRS Publication 946 and GASB standards
    # GL Code -> Category mapping with depreciation parameters
    ASSET_CATEGORIES = {
        # Fixed Asset Balance Sheet Accounts (15xx-17xx)
        '1500': {'category': 'Land', 'useful_life': 'N/A (Non-depreciable)', 'method': 'None'},
        '1510': {'category': 'Buildings', 'useful_life': '39 years', 'method': 'Straight-Line'},
        '1520': {'category': 'Equipment', 'useful_life': '7 years', 'method': 'MACRS'},
        '1530': {'category': 'Vehicles', 'useful_life': '5 years', 'method': 'MACRS'},
        '1540': {'category': 'Furniture & Fixtures', 'useful_life': '7 years', 'method': 'MACRS'},

        # Capital Expense Accounts (50xx-58xx)
        '5065': {'category': 'Capital Outlay - Equipment', 'useful_life': '7 years', 'method': 'MACRS'},
        '5181': {'category': 'HVAC Systems', 'useful_life': '15 years', 'method': 'Straight-Line'},
        '5320': {'category': 'IT Equipment', 'useful_life': '5 years', 'method': 'MACRS'},
        '5415': {'category': 'Grounds Improvement', 'useful_life': '15 years', 'method': 'Straight-Line'},
        '5450': {'category': 'Building Improvements', 'useful_life': '15 years', 'method': 'Straight-Line'},
        '5500': {'category': 'Land', 'useful_life': 'N/A (Non-depreciable)', 'method': 'None'},
        '5660': {'category': 'Housing Rehabilitation', 'useful_life': '15 years', 'method': 'Straight-Line'},
        '5662': {'category': 'Emergency Rehabilitation', 'useful_life': '15 years', 'method': 'Straight-Line'},
        '5700': {'category': 'Vehicles', 'useful_life': '5 years', 'method': 'MACRS'},
        '5800': {'category': 'Furniture & Fixtures', 'useful_life': '7 years', 'method': 'MACRS'},
        '5900': {'category': 'Software (Perpetual)', 'useful_life': '3 years', 'method': 'Straight-Line'},

        # Recreation and Culture
        '8015': {'category': 'Recreation Equipment', 'useful_life': '10 years', 'method': 'Straight-Line'},

        # Default categories by type (for GL codes not explicitly mapped)
        'DEFAULT_EQUIPMENT': {'category': 'Equipment', 'useful_life': '7 years', 'method': 'MACRS'},
        'DEFAULT_VEHICLE': {'category': 'Vehicles', 'useful_life': '5 years', 'method': 'MACRS'},
        'DEFAULT_BUILDING': {'category': 'Building Improvements', 'useful_life': '15 years', 'method': 'Straight-Line'},
        'DEFAULT_FURNITURE': {'category': 'Furniture & Fixtures', 'useful_life': '7 years', 'method': 'MACRS'},
        'DEFAULT_TECHNOLOGY': {'category': 'Technology Equipment', 'useful_life': '5 years', 'method': 'MACRS'},
        'DEFAULT_OTHER': {'category': 'Other Capital Assets', 'useful_life': '10 years', 'method': 'Straight-Line'},
    }
    
    def __init__(self, output_folder):
        self.output_folder = output_folder
        os.makedirs(output_folder, exist_ok=True)
        
        # Styles
        self.header_fill = PatternFill(start_color="1e3a5f", end_color="1e3a5f", fill_type="solid")
        self.header_font = Font(bold=True, color="FFFFFF", size=11)
        self.validated_fill = PatternFill(start_color="c6efce", end_color="c6efce", fill_type="solid")
        self.partial_fill = PatternFill(start_color="ffeb9c", end_color="ffeb9c", fill_type="solid")
        self.unvalidated_fill = PatternFill(start_color="ffc7ce", end_color="ffc7ce", fill_type="solid")
        self.border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
    
    def _get_category_info(self, gl_code):
        """Get category and useful life for a GL code"""
        gl_str = str(gl_code).strip()
        if gl_str in self.ASSET_CATEGORIES:
            return self.ASSET_CATEGORIES[gl_str]
        return {'category': 'Other', 'useful_life': '10 years'}
    
    def _apply_header_style(self, ws, row, headers):
        """Apply header styling to a row"""
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.fill = self.header_fill
            cell.font = self.header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = self.border
    
    def export_review_excel(self, results, session_folder):
        """Export review Excel with all transactions and validation status"""
        wb = Workbook()
        ws = wb.active
        ws.title = "Capital Asset Review"

        # Headers (SOP Compliant - Invoice validation only, with Match Confidence)
        headers = [
            'Trans #', 'Date', 'Vendor', 'Description', 'GL Code', 'Account',
            'Amount', 'Invoice Match', 'Match Confidence', 'Invoice File',
            'Validation Status', 'Match Details', 'Reviewer Comments'
        ]

        self._apply_header_style(ws, 1, headers)

        # Data rows (SOP Compliant - Invoice validation only)
        for row_idx, result in enumerate(results, 2):
            ws.cell(row=row_idx, column=1, value=result.get('trans_no', '')).border = self.border
            ws.cell(row=row_idx, column=2, value=result.get('date', '')).border = self.border
            ws.cell(row=row_idx, column=3, value=result.get('vendor', '')).border = self.border
            ws.cell(row=row_idx, column=4, value=result.get('description', '') or result.get('memo', '')).border = self.border
            ws.cell(row=row_idx, column=5, value=result.get('gl_code', '')).border = self.border
            ws.cell(row=row_idx, column=6, value=result.get('account', '')).border = self.border

            amount_cell = ws.cell(row=row_idx, column=7, value=float(result.get('amount', 0) or 0))
            amount_cell.number_format = '$#,##0.00'
            amount_cell.border = self.border

            ws.cell(row=row_idx, column=8, value='Yes' if result.get('invoice_match') else 'No').border = self.border

            # Match Confidence column with color coding
            confidence = result.get('invoice_confidence', 0)
            confidence_cell = ws.cell(row=row_idx, column=9, value=f"{confidence}%")
            confidence_cell.border = self.border
            if confidence >= 75:
                confidence_cell.fill = self.validated_fill  # Green - high confidence
            elif confidence >= 55:
                confidence_cell.fill = self.partial_fill    # Yellow - medium confidence
            elif confidence > 0:
                confidence_cell.fill = self.unvalidated_fill  # Red - low confidence

            ws.cell(row=row_idx, column=10, value=result.get('invoice_file', '')).border = self.border

            status = result.get('manual_status') or result.get('status', 'UNVALIDATED')
            status_cell = ws.cell(row=row_idx, column=11, value=status)
            status_cell.border = self.border

            if status in ['VALIDATED', 'APPROVED']:
                status_cell.fill = self.validated_fill
            else:
                status_cell.fill = self.unvalidated_fill

            # Match Details column - shows scoring breakdown
            match_details = result.get('match_details', [])
            details_str = '; '.join(match_details[:3]) if match_details else ''  # Show top 3 details
            ws.cell(row=row_idx, column=12, value=details_str).border = self.border

            ws.cell(row=row_idx, column=13, value=result.get('reviewer_comment', '')).border = self.border

        # Adjust column widths
        column_widths = [12, 12, 30, 40, 10, 35, 15, 12, 15, 35, 15, 50, 30]
        for col, width in enumerate(column_widths, 1):
            ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width
        
        # Save
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"Capital_Asset_Review_{timestamp}.xlsx"
        filepath = os.path.join(session_folder, filename)
        wb.save(filepath)
        
        return filepath
    
    def export_capital_assets(self, assets, session_folder):
        """Export final capital asset list matching expected output format"""
        wb = Workbook()
        ws = wb.active
        ws.title = "Capital Assets"
        
        # Title
        ws.merge_cells('A1:H1')
        title_cell = ws.cell(row=1, column=1, value="CAPITAL ASSET ADDITIONS - Harshwal Consulting Services")
        title_cell.font = Font(bold=True, size=16, color="1e3a5f")
        title_cell.alignment = Alignment(horizontal='center')
        
        ws.merge_cells('A2:H2')
        ws.cell(row=2, column=1, value=f"Generated: {datetime.now().strftime('%B %d, %Y')}").alignment = Alignment(horizontal='center')
        
        # Headers matching expected output
        headers = ['Trans No', 'Vendor', 'Description', 'Amount', 'GL Code', 'Category', 'Useful Life', 'Expected Status']
        
        self._apply_header_style(ws, 4, headers)
        
        # Data rows
        for row_idx, asset in enumerate(assets, 5):
            trans_no = asset.get('trans_no', f"JV-{row_idx-4:03d}")
            gl_code = str(asset.get('gl_code', '')).strip()
            category_info = self._get_category_info(gl_code)
            
            ws.cell(row=row_idx, column=1, value=trans_no).border = self.border
            ws.cell(row=row_idx, column=2, value=asset.get('vendor', '')).border = self.border
            
            desc = asset.get('description', '') or asset.get('memo', '')
            if len(desc) > 30:
                desc = desc[:30] + '...'
            ws.cell(row=row_idx, column=3, value=desc).border = self.border
            
            amount_cell = ws.cell(row=row_idx, column=4, value=float(asset.get('amount', 0) or 0))
            amount_cell.number_format = '$#,##0.00'
            amount_cell.border = self.border
            
            ws.cell(row=row_idx, column=5, value=gl_code).border = self.border
            ws.cell(row=row_idx, column=6, value=category_info['category']).border = self.border
            ws.cell(row=row_idx, column=7, value=category_info['useful_life']).border = self.border
            
            status_cell = ws.cell(row=row_idx, column=8, value='VALIDATED')
            status_cell.border = self.border
            status_cell.fill = self.validated_fill
        
        # Totals row
        total_row = len(assets) + 5
        ws.cell(row=total_row, column=1, value="TOTAL").font = Font(bold=True)
        ws.cell(row=total_row, column=2, value=f"{len(assets)} Assets").font = Font(bold=True)
        
        total_amount = sum(float(a.get('amount', 0) or 0) for a in assets)
        total_cell = ws.cell(row=total_row, column=4, value=total_amount)
        total_cell.number_format = '$#,##0.00'
        total_cell.font = Font(bold=True)
        
        # Adjust column widths
        column_widths = [12, 30, 35, 15, 10, 25, 12, 15]
        for col, width in enumerate(column_widths, 1):
            ws.column_dimensions[ws.cell(row=4, column=col).column_letter].width = width
        
        # Save
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"Capital_Assets_Final_{timestamp}.xlsx"
        filepath = os.path.join(session_folder, filename)
        wb.save(filepath)
        
        return filepath
    
    def export_full_report(self, session_data, session_folder):
        """Export complete report matching expected output format with multiple sheets"""
        wb = Workbook()
        
        # Get data
        all_transactions = session_data.get('gl_transactions', [])
        filtered_transactions = session_data.get('filtered_transactions', [])
        validation_results = session_data.get('validation_results', [])
        capital_assets = session_data.get('capital_assets', [])
        filter_settings = session_data.get('filter_settings', {})
        min_amount = float(filter_settings.get('min_amount', 5000) or 5000)
        gl_code_start = int(filter_settings.get('gl_code_start', 5000) or 5000)
        gl_code_end = int(filter_settings.get('gl_code_end', 9999) or 9999)
        
        # ============================
        # Sheet 1: Capital Assets (Validated)
        # ============================
        ws_assets = wb.active
        ws_assets.title = "Capital Assets"
        
        headers = ['Trans No', 'Vendor', 'Description', 'Amount', 'GL Code', 'Category', 'Useful Life', 'Status']
        self._apply_header_style(ws_assets, 1, headers)
        
        for row_idx, asset in enumerate(capital_assets, 2):
            gl_code = str(asset.get('gl_code', '')).strip()
            category_info = self._get_category_info(gl_code)
            
            ws_assets.cell(row=row_idx, column=1, value=asset.get('trans_no', '')).border = self.border
            ws_assets.cell(row=row_idx, column=2, value=asset.get('vendor', '')).border = self.border
            
            desc = asset.get('description', '') or asset.get('memo', '')
            if len(desc) > 35:
                desc = desc[:35] + '...'
            ws_assets.cell(row=row_idx, column=3, value=desc).border = self.border
            
            amount_cell = ws_assets.cell(row=row_idx, column=4, value=float(asset.get('amount', 0) or 0))
            amount_cell.number_format = '$#,##0.00'
            amount_cell.border = self.border
            
            ws_assets.cell(row=row_idx, column=5, value=gl_code).border = self.border
            ws_assets.cell(row=row_idx, column=6, value=category_info['category']).border = self.border
            ws_assets.cell(row=row_idx, column=7, value=category_info['useful_life']).border = self.border
            
            status_cell = ws_assets.cell(row=row_idx, column=8, value='VALIDATED')
            status_cell.border = self.border
            status_cell.fill = self.validated_fill
        
        for col, width in enumerate([12, 30, 40, 15, 10, 25, 12, 12], 1):
            ws_assets.column_dimensions[ws_assets.cell(row=1, column=col).column_letter].width = width
        
        # ============================
        # Sheet 2: Aggregated Transactions
        # ============================
        ws_agg = wb.create_sheet("Aggregated Transactions")
        
        headers = ['Group', 'Transactions', 'Combined Amount', 'Status']
        self._apply_header_style(ws_agg, 1, headers)
        
        aggregated_groups = session_data.get('aggregated_groups', [])
        
        if aggregated_groups:
            for row_idx, group in enumerate(aggregated_groups, 2):
                ws_agg.cell(row=row_idx, column=1, value=group.get('group_key', '')).border = self.border
                
                trans_list = ', '.join([t.get('trans_no', '') for t in group.get('transactions', [])])
                ws_agg.cell(row=row_idx, column=2, value=trans_list).border = self.border
                
                amount_cell = ws_agg.cell(row=row_idx, column=3, value=float(group.get('total_amount', 0)))
                amount_cell.number_format = '$#,##0.00'
                amount_cell.border = self.border
                
                status_cell = ws_agg.cell(row=row_idx, column=4, value='VALIDATED (Aggregated)')
                status_cell.border = self.border
                status_cell.fill = self.validated_fill
        else:
            ws_agg.cell(row=2, column=1, value="No aggregated transactions")
        
        for col, width in enumerate([35, 30, 18, 25], 1):
            ws_agg.column_dimensions[ws_agg.cell(row=1, column=col).column_letter].width = width
        
        # ============================
        # Sheet 3: Rejected Transactions
        # ============================
        ws_rejected = wb.create_sheet("Rejected Transactions")
        
        headers = ['Trans No', 'Vendor', 'Amount', 'Reason']
        self._apply_header_style(ws_rejected, 1, headers)
        
        rejected = []
        for trans in all_transactions:
            amount = float(trans.get('amount', 0) or 0)
            gl_code = str(trans.get('gl_code', '')).strip()
            
            try:
                gl_num = int(gl_code) if gl_code else 0
            except:
                gl_num = 0
            
            reason = None
            if amount < min_amount:
                reason = f"Below ${min_amount:,.0f} threshold"
            elif gl_num < gl_code_start or gl_num > gl_code_end:
                reason = f"GL Code outside {gl_code_start}-{gl_code_end}"
            
            if reason:
                rejected.append({
                    'trans_no': trans.get('trans_no', ''),
                    'vendor': trans.get('vendor', ''),
                    'amount': amount,
                    'reason': reason
                })
        
        for row_idx, rej in enumerate(rejected, 2):
            ws_rejected.cell(row=row_idx, column=1, value=rej['trans_no']).border = self.border
            ws_rejected.cell(row=row_idx, column=2, value=rej['vendor']).border = self.border
            
            amount_cell = ws_rejected.cell(row=row_idx, column=3, value=rej['amount'])
            amount_cell.number_format = '$#,##0.00'
            amount_cell.border = self.border
            
            reason_cell = ws_rejected.cell(row=row_idx, column=4, value=rej['reason'])
            reason_cell.border = self.border
            reason_cell.fill = self.unvalidated_fill
        
        for col, width in enumerate([12, 30, 15, 30], 1):
            ws_rejected.column_dimensions[ws_rejected.cell(row=1, column=col).column_letter].width = width
        
        # ============================
        # Sheet 4: Detected Deletions
        # ============================
        ws_del = wb.create_sheet("Detected Deletions")
        
        headers = ['Trans No', 'Vendor', 'Description', 'Amount', 'Type', 'Status']
        self._apply_header_style(ws_del, 1, headers)
        
        deletions = session_data.get('deletions', [])
        
        if deletions:
            for row_idx, deletion in enumerate(deletions, 2):
                ws_del.cell(row=row_idx, column=1, value=deletion.get('trans_no', '')).border = self.border
                ws_del.cell(row=row_idx, column=2, value=deletion.get('vendor', '')).border = self.border
                ws_del.cell(row=row_idx, column=3, value=deletion.get('description', '')).border = self.border
                
                amount_cell = ws_del.cell(row=row_idx, column=4, value=float(deletion.get('amount', 0) or 0))
                amount_cell.number_format = '$#,##0.00'
                amount_cell.border = self.border
                
                ws_del.cell(row=row_idx, column=5, value=deletion.get('deletion_type', 'Asset Sale')).border = self.border
                
                status_cell = ws_del.cell(row=row_idx, column=6, value='DELETION DETECTED')
                status_cell.border = self.border
                status_cell.fill = PatternFill(start_color="ffc7ce", end_color="ffc7ce", fill_type="solid")
        else:
            ws_del.cell(row=2, column=1, value="No deletions detected")
        
        for col, width in enumerate([12, 25, 35, 15, 15, 20], 1):
            ws_del.column_dimensions[ws_del.cell(row=1, column=col).column_letter].width = width
        
        # ============================
        # Sheet 5: Summary
        # ============================
        ws_summary = wb.create_sheet("Summary")
        
        ws_summary.merge_cells('A1:B1')
        title_cell = ws_summary.cell(row=1, column=1, value="CAPITAL ADDITION TOOL - SUMMARY REPORT")
        title_cell.font = Font(bold=True, size=14, color="1e3a5f")
        
        ws_summary.cell(row=2, column=1, value=f"Generated: {datetime.now().strftime('%B %d, %Y %H:%M')}")
        ws_summary.cell(row=3, column=1, value=f"GL File: {session_data.get('gl_file', 'N/A')}")
        
        headers = ['Metric', 'Value']
        self._apply_header_style(ws_summary, 5, headers)
        
        total_value = sum(float(a.get('amount', 0) or 0) for a in capital_assets)
        
        metrics = [
            ('Total GL Transactions', len(all_transactions)),
            ('Capital Assets Detected', len(capital_assets)),
            ('Aggregated Groups', len(aggregated_groups)),
            ('Rejected (Below Threshold)', len(rejected)),
            ('Deletions Detected', len(deletions)),
            ('Total Capital Asset Value', f"${total_value:,.2f}"),
        ]
        
        for row_idx, (metric, value) in enumerate(metrics, 6):
            ws_summary.cell(row=row_idx, column=1, value=metric).border = self.border
            
            value_cell = ws_summary.cell(row=row_idx, column=2, value=value)
            value_cell.border = self.border
            value_cell.font = Font(bold=True)
        
        ws_summary.column_dimensions['A'].width = 30
        ws_summary.column_dimensions['B'].width = 20
        
        # Save
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"Capital_Addition_Full_Report_{timestamp}.xlsx"
        filepath = os.path.join(session_folder, filename)
        wb.save(filepath)
        
        return filepath
    
    def export_deletions(self, deletions, session_folder):
        """Export deletions report"""
        wb = Workbook()
        ws = wb.active
        ws.title = "Detected Deletions"
        
        headers = ['Trans No', 'Date', 'Vendor', 'Description', 'Amount', 'Deletion Type', 'Confidence', 'Status']
        self._apply_header_style(ws, 1, headers)
        
        for row_idx, deletion in enumerate(deletions, 2):
            ws.cell(row=row_idx, column=1, value=deletion.get('trans_no', '')).border = self.border
            ws.cell(row=row_idx, column=2, value=deletion.get('date', '')).border = self.border
            ws.cell(row=row_idx, column=3, value=deletion.get('vendor', '')).border = self.border
            ws.cell(row=row_idx, column=4, value=deletion.get('description', '')).border = self.border
            
            amount_cell = ws.cell(row=row_idx, column=5, value=float(deletion.get('amount', 0) or 0))
            amount_cell.number_format = '$#,##0.00'
            amount_cell.border = self.border
            
            ws.cell(row=row_idx, column=6, value=deletion.get('deletion_type', '')).border = self.border
            ws.cell(row=row_idx, column=7, value=f"{deletion.get('confidence', 0)}%").border = self.border
            
            status_cell = ws.cell(row=row_idx, column=8, value='DELETION DETECTED')
            status_cell.border = self.border
            status_cell.fill = self.unvalidated_fill
        
        for col, width in enumerate([12, 12, 25, 40, 15, 15, 12, 18], 1):
            ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"Deletions_Report_{timestamp}.xlsx"
        filepath = os.path.join(session_folder, filename)
        wb.save(filepath)
        
        return filepath