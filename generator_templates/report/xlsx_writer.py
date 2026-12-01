# report/xlsx_writer.py
import openpyxl
from openpyxl.styles import Font, Alignment


def write_xlsx(rows: list[dict], errors: list[dict], path: str):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "results"
    headers = ['bank', 'contract_id', 'phones', 'emails',
               'source_files', 'confidence', 'warnings']
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([r.get(h, '') for h in headers])
        # многострочные ячейки
        ws.cell(row=ws.max_row, column=5).alignment = Alignment(wrap_text=True, vertical='top')

    ws2 = wb.create_sheet("errors")
    ws2.append(['file', 'reason', 'bank', 'detail'])
    for c in ws2[1]:
        c.font = Font(bold=True)
    for e in errors:
        ws2.append([e.get('file', ''), e.get('reason', ''),
                    e.get('bank', ''), e.get('detail', '')])

    for sheet in (ws, ws2):
        for col in sheet.columns:
            m = max((len(str(c.value or '')) for c in col), default=10)
            sheet.column_dimensions[col[0].column_letter].width = min(m + 2, 60)

    wb.save(path)