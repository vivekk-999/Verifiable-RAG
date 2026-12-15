import os
import re
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

import reportlab
from reportlab.lib.pagesizes import letter
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, FrameBreak, 
    NextPageTemplate, Table as RLTable, TableStyle as RLTableStyle, KeepTogether, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

def clean_inline_math(text):
    text = re.sub(r'\$N=50\$', '<i>N</i> = 50', text)
    text = re.sub(r'\$N=36\$', '<i>N</i> = 36', text)
    text = re.sub(r'\$N=14\$', '<i>N</i> = 14', text)
    text = re.sub(r'\$k=60\$', '<i>k</i> = 60', text)
    text = re.sub(r'\$K=8\$', '<i>K</i> = 8', text)
    text = re.sub(r'\$top-K\$', 'top-<i>K</i>', text)
    text = re.sub(r'\$top-8\$', 'top-8', text)
    text = re.sub(r'\$\\ge 0\.40\$', '≥ 0.40', text)
    text = re.sub(r'\$\\ge 75\\%\$', '≥ 75%', text)
    text = re.sub(r'\$\\ge 70\\%\$', '≥ 70%', text)
    text = re.sub(r'\$\\mathcal\{D\}\$', '<i>D</i>', text)
    text = re.sub(r'\$\\mathcal\{E\}\$', '<i>E</i>', text)
    text = re.sub(r'\$\\mathcal\{S\}\$', '<i>S</i>', text)
    text = re.sub(r'\$\\mathcal\{T\}\$', '<i>T</i>', text)
    text = re.sub(r'\$\\mathcal\{C\}_m\$', '<i>C</i><sub><i>m</i></sub>', text)
    text = re.sub(r'\$\\mathcal\{C\}_\{claims\}\$', '<i>C</i><sub>claims</sub>', text)
    text = re.sub(r'\$\\mathcal\{R\}_\{conflict\}\$', '<i>R</i><sub>conflict</sub>', text)
    text = re.sub(r'\$\\mathcal\{A\}_\{record\}\$', '<i>A</i><sub>record</sub>', text)
    text = re.sub(r'\$\\mathcal\{V\}_\{cite\}\$', '<i>V</i><sub>cite</sub>', text)
    text = re.sub(r'\$q\$', '<i>q</i>', text)
    text = re.sub(r'\$A\$', '<i>A</i>', text)
    text = re.sub(r'\$e_k\$', '<i>e</i><sub><i>k</i></sub>', text)
    text = re.sub(r'\$s_n\$', '<i>s</i><sub><i>n</i></sub>', text)
    text = re.sub(r'\$D_m\$', '<i>D</i><sub><i>m</i></sub>', text)
    text = re.sub(r'\$c_\{m,i,j\}\$', '<i>c</i><sub><i>m,i,j</i></sub>', text)
    text = re.sub(r'\$p_\{m,i\}\$', '<i>p</i><sub><i>m,i</i></sub>', text)
    # Generic math cleanup
    text = text.replace('$', '')
    return text

def parse_runs_for_docx(p, text):
    # Parses text with **bold**, *italic*, and `code` into docx runs
    tokens = re.split(r'(\*\*.*?\*\*|\*.*?\*|`.*?`|<i>.*?</i>|<sub>.*?</sub>)', text)
    for token in tokens:
        if not token:
            continue
        if token.startswith('**') and token.endswith('**'):
            run = p.add_run(token[2:-2])
            run.bold = True
        elif token.startswith('*') and token.endswith('*') and not token.startswith('**'):
            run = p.add_run(token[1:-1])
            run.italic = True
        elif token.startswith('`') and token.endswith('`'):
            run = p.add_run(token[1:-1])
            run.font.name = 'Consolas'
            run.font.size = Pt(9)
        elif token.startswith('<i>') and token.endswith('</i>'):
            run = p.add_run(token[3:-4])
            run.italic = True
        elif token.startswith('<sub>') and token.endswith('</sub>'):
            run = p.add_run(token[5:-6])
            run.font.subscript = True
        else:
            p.add_run(token)

print("Helper functions defined successfully")
