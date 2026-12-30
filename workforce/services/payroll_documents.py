import re
from datetime import date
from html import escape
from io import BytesIO
from pathlib import Path
from threading import Lock

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from workforce.database.payroll import COMPONENTS


PAYSLIP_COMPONENTS = {**COMPONENTS, 'gross': 'Gross salary', 'deductions': 'Total deductions', 'net': 'Net salary'}
DEVANAGARI = re.compile(r'([\u0900-\u097f\ua8e0-\ua8ff]+)')
_PDF_LOCK = Lock()


def amount(value):
    return f'INR {value / 100:,.2f}'


def payment_lines(row):
    if not row['paid_on']:
        return ['Pending payment']
    lines = [f"Completed · Paid on {date.fromisoformat(row['paid_on']):%d %b %Y}"]
    if row.get('payment_method'):
        lines.append(f"Method · {row['payment_method']}")
    if row.get('payment_reference'):
        lines.append(f"Reference · {row['payment_reference']}")
    return lines


def payslip_html(row):
    month = date.fromisoformat(row['period'] + '-01').strftime('%B %Y')
    breakdown = ''.join(f'<tr><th scope="row">{label}</th><td>{amount(row[key])}</td></tr>'
                        for key, label in PAYSLIP_COMPONENTS.items())
    payment = ''.join(f'<p>{escape(line)}</p>' for line in payment_lines(row))
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>WorkForce payslip · {month}</title>
<style>
body{{max-width:680px;margin:52px auto;padding:0 24px;font:16px system-ui;color:#17243a}}
h1{{margin:.35em 0}} p{{color:#485b77}} table{{width:100%;border-collapse:collapse;margin-top:24px}}
th,td{{text-align:left;border-bottom:1px solid #dce4ef;padding:11px}} td{{text-align:right}}
tr:last-child{{background:#eaf2ff;font-weight:bold}} @media print{{body{{margin:0 auto}}}}
</style></head>
<body><strong>WorkForce</strong><h1>Payslip for {month}</h1>
<p>{escape(row['employee_name'])} · WF-{row['employee_id']:04d} · {escape(row['department_name'])}</p>
{payment}<table><thead><tr><th>Component</th><th>Amount</th></tr></thead>
<tbody>{breakdown}</tbody></table></body></html>'''


def payslip_pdf(row):
    with _PDF_LOCK:
        return _build_payslip_pdf(row)


def _build_payslip_pdf(row):
    fonts = Path(reportlab.__file__).parent / 'fonts'
    assets = Path(__file__).resolve().parents[1] / 'ui' / 'assets'
    if 'WorkForceBody' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('WorkForceBody', str(fonts / 'Vera.ttf')))
    if 'WorkForceDevanagari' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('WorkForceDevanagari', str(assets / 'NotoSansDevanagari-Regular.ttf')))

    ink, blue, pale, line = [colors.HexColor(value) for value in ('#17243a', '#1965d3', '#eef5fe', '#dce4ef')]
    body = ParagraphStyle('PayslipBody', fontName='WorkForceBody', textColor=ink, fontSize=10, leading=15, shaping=True)
    heading = ParagraphStyle('PayslipHeading', fontName='Helvetica-Bold', fontSize=27, leading=34, textColor=ink)
    brand = ParagraphStyle('PayslipBrand', parent=body, fontName='Helvetica-Bold', fontSize=15, textColor=blue)
    amounts = ParagraphStyle('PayslipAmounts', parent=body, alignment=TA_RIGHT)
    header = ParagraphStyle('PayslipHeader', parent=body, fontName='Helvetica-Bold', textColor=colors.white)

    def paragraph(value, style=body):
        text = ''.join(f'<font name="WorkForceDevanagari">{escape(part)}</font>' if DEVANAGARI.fullmatch(part)
                       else escape(part) for part in DEVANAGARI.split(value))
        return Paragraph(text, style)

    month = date.fromisoformat(row['period'] + '-01').strftime('%B %Y')
    stream = BytesIO()
    document = SimpleDocTemplate(stream, pagesize=A4, title=f'WorkForce payslip {row["period"]}', author='WorkForce',
                                 leftMargin=48, rightMargin=48, topMargin=52, bottomMargin=45)
    entries = [[paragraph('Component', header), paragraph('Amount', header)]]
    entries.extend([paragraph(label), paragraph(amount(row[key]), amounts)] for key, label in PAYSLIP_COMPONENTS.items())
    grid = Table(entries, colWidths=[document.width - 130, 130], repeatRows=1)
    grid.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), blue), ('BACKGROUND', (0, -1), (-1, -1), pale),
        ('LINEBELOW', (0, 1), (-1, -1), .55, line), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 11), ('RIGHTPADDING', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    document.build([paragraph('WorkForce', brand), Spacer(1, 12), paragraph(f'Payslip for {month}', heading), Spacer(1, 12),
                    paragraph(row['employee_name']), paragraph(f"WF-{row['employee_id']:04d} · {row['department_name']}"),
                    Spacer(1, 9), *(paragraph(value) for value in payment_lines(row)), Spacer(1, 20), grid])
    return stream.getvalue()
