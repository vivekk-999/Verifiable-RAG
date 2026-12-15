import os
import re
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

def set_cell_border(cell, **kwargs):
    """
    kwargs: top, bottom, left, right
    values: dict(sz=12, val='single', color='000000')
    """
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

def set_table_margins(table, top=100, bottom=100, left=150, right=150):
    tblPr = table._tbl.tblPr
    tblCellMar = OxmlElement('w:tblCellMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tblCellMar.append(node)
    tblPr.append(tblCellMar)

def format_run_math(text):
    # Convert math markdown patterns to clean readable unicode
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

def add_styled_paragraph(doc, text, style_name='Normal', align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=0, space_after=3, line_spacing=1.05, bold_prefix=None, italic_prefix=None):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing

    if bold_prefix:
        r_bp = p.add_run(bold_prefix)
        r_bp.bold = True
        r_bp.font.name = 'Times New Roman'
        r_bp.font.size = Pt(9 if 'Abstract' in bold_prefix or 'Index' in bold_prefix else 10)
    
    if italic_prefix:
        r_ip = p.add_run(italic_prefix)
        r_ip.italic = True
        r_ip.font.name = 'Times New Roman'
        r_ip.font.size = Pt(9 if 'Abstract' in italic_prefix or 'Index' in italic_prefix else 10)

    clean_text = format_run_math(text)
    
    # Tokenize bold and italic
    tokens = re.split(r'(\*\*.*?\*\*|\*.*?\*|`.*?`)', clean_text)
    for token in tokens:
        if not token:
            continue
        if token.startswith('**') and token.endswith('**'):
            run = p.add_run(token[2:-2])
            run.bold = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(9 if ('Abstract' in str(bold_prefix) or 'Index' in str(bold_prefix)) else 10)
        elif token.startswith('*') and token.endswith('*') and not token.startswith('**'):
            run = p.add_run(token[1:-1])
            run.italic = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(9 if ('Abstract' in str(bold_prefix) or 'Index' in str(bold_prefix)) else 10)
        elif token.startswith('`') and token.endswith('`'):
            run = p.add_run(token[1:-1])
            run.font.name = 'Consolas'
            run.font.size = Pt(8.5)
        else:
            run = p.add_run(token)
            run.font.name = 'Times New Roman'
            run.font.size = Pt(9 if ('Abstract' in str(bold_prefix) or 'Index' in str(bold_prefix)) else 10)
    return p

print("generate_docx helper setup complete")
