import os
import re
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

def set_cell_border(cell, **kwargs):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.first_child_found_in("w:tcBorders")
    if tcBorders is None:
        tcBorders = OxmlElement('w:tcBorders')
        tcPr.append(tcBorders)
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = 'w:{}'.format(edge)
            element = tcBorders.find(qn(tag))
            if element is None:
                element = OxmlElement(tag)
                tcBorders.append(element)
            for key, val in edge_data.items():
                element.set(qn('w:{}'.format(key)), str(val))

def set_cell_shading(cell, color_hex):
    shading_xml = f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>'
    cell._tc.get_or_add_tcPr().append(parse_xml(shading_xml))

def format_math_symbols(text):
    text = re.sub(r'\$N=50\$', 'N = 50', text)
    text = re.sub(r'\$N=36\$', 'N = 36', text)
    text = re.sub(r'\$N=14\$', 'N = 14', text)
    text = re.sub(r'\$k=60\$', 'k = 60', text)
    text = re.sub(r'\$K=8\$', 'K = 8', text)
    text = re.sub(r'\$top-K\$', 'top-K', text)
    text = re.sub(r'\$top-8\$', 'top-8', text)
    text = re.sub(r'\$\\ge 0\.40\$', '≥ 0.40', text)
    text = re.sub(r'\$\\ge 75\\%\$', '≥ 75%', text)
    text = re.sub(r'\$\\ge 70\\%\$', '≥ 70%', text)
    text = re.sub(r'\$\\mathcal\{D\}\$', 'D', text)
    text = re.sub(r'\$\\mathcal\{E\}\$', 'E', text)
    text = re.sub(r'\$\\mathcal\{S\}\$', 'S', text)
    text = re.sub(r'\$\\mathcal\{T\}\$', 'T', text)
    text = re.sub(r'\$\\mathcal\{C\}_m\$', 'C_m', text)
    text = re.sub(r'\$\\mathcal\{C\}_\{claims\}\$', 'C_claims', text)
    text = re.sub(r'\$\\mathcal\{R\}_\{conflict\}\$', 'R_conflict', text)
    text = re.sub(r'\$\\mathcal\{A\}_\{record\}\$', 'A_record', text)
    text = re.sub(r'\$\\mathcal\{V\}_\{cite\}\$', 'V_cite', text)
    text = re.sub(r'\$q\$', 'q', text)
    text = re.sub(r'\$A\$', 'A', text)
    text = re.sub(r'\$e_k\$', 'e_k', text)
    text = re.sub(r'\$s_n\$', 's_n', text)
    text = re.sub(r'\$D_m\$', 'D_m', text)
    text = re.sub(r'\$c_\{m,i,j\}\$', 'c_m,i,j', text)
    text = re.sub(r'\$p_\{m,i\}\$', 'p_m,i', text)
    text = text.replace('$', '')
    return text

def add_runs(p, text, font_size=10, is_abstract=False):
    clean_text = format_math_symbols(text)
    tokens = re.split(r'(\*\*.*?\*\*|\*.*?\*|`.*?`)', clean_text)
    for token in tokens:
        if not token:
            continue
        if token.startswith('**') and token.endswith('**'):
            run = p.add_run(token[2:-2])
            run.bold = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(font_size)
        elif token.startswith('*') and token.endswith('*') and not token.startswith('**'):
            run = p.add_run(token[1:-1])
            run.italic = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(font_size)
        elif token.startswith('`') and token.endswith('`'):
            run = p.add_run(token[1:-1])
            run.font.name = 'Consolas'
            run.font.size = Pt(font_size - 1)
        else:
            run = p.add_run(token)
            run.font.name = 'Times New Roman'
            run.font.size = Pt(font_size)

def add_p(doc, text, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=0, space_after=3, line_spacing=1.05, font_size=10, bold_prefix=None, italic_prefix=None):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing

    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
        r.font.name = 'Times New Roman'
        r.font.size = Pt(font_size)

    if italic_prefix:
        r = p.add_run(italic_prefix)
        r.italic = True
        r.font.name = 'Times New Roman'
        r.font.size = Pt(font_size)

    add_runs(p, text, font_size=font_size)
    return p

def add_heading1(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text.upper())
    run.bold = True
    run.font.name = 'Times New Roman'
    run.font.size = Pt(10)
    return p

def add_heading2(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    run.italic = True
    run.font.name = 'Times New Roman'
    run.font.size = Pt(10)
    return p

def add_equation(doc, eq_text, eq_num_str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    run_eq = p.add_run(eq_text)
    run_eq.font.name = 'Times New Roman'
    run_eq.font.size = Pt(10)
    run_eq.italic = True
    
    # Add spacing and equation number
    p.add_run(f"    ({eq_num_str})")
    return p

def create_table_docx(doc, title, headers, rows, col_widths, center_cols=None):
    # Table title paragraph
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(8)
    p_title.paragraph_format.space_after = Pt(4)
    p_title.paragraph_format.keep_with_next = True
    r = p_title.add_run(title)
    r.bold = True
    r.font.name = 'Times New Roman'
    r.font.size = Pt(9)

    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_margins(table, top=60, bottom=60, left=80, right=80)

    # Format header
    hdr_cells = table.rows[0].cells
    for i, header_text in enumerate(headers):
        hdr_cells[i].text = header_text
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        for run in p.runs:
            run.font.name = 'Times New Roman'
            run.font.size = Pt(8.5)
            run.bold = True
        set_cell_shading(hdr_cells[i], 'F2F2F2')
        set_cell_border(hdr_cells[i], top=dict(sz=12, val='single', color='000000'),
                                     bottom=dict(sz=8, val='single', color='000000'))

    # Format rows
    for r_idx, row_data in enumerate(rows):
        row_cells = table.rows[r_idx + 1].cells
        is_last = (r_idx == len(rows) - 1)
        for c_idx, cell_value in enumerate(row_data):
            row_cells[c_idx].text = str(cell_value)
            p = row_cells[c_idx].paragraphs[0]
            if center_cols and c_idx in center_cols:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            for run in p.runs:
                run.font.name = 'Times New Roman'
                run.font.size = Pt(8.5)
                # Bold high-priority or best numbers in System C column
                if '72.3%' in cell_value or '91.7%' in cell_value or '96.0%' in cell_value or '100.0%' in cell_value or '5.49s' in cell_value or '517' in cell_value or '86.1%' in cell_value:
                    if c_idx >= 2:
                        run.bold = True
            if is_last:
                set_cell_border(row_cells[c_idx], bottom=dict(sz=12, val='single', color='000000'))
            else:
                set_cell_border(row_cells[c_idx], bottom=dict(sz=4, val='single', color='E0E0E0'))

    # Set column widths
    for row in table.rows:
        for idx, width in enumerate(col_widths):
            row.cells[idx].width = width

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

print("Table helper defined")
