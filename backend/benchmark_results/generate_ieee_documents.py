"""
Full generator script to convert VERIFIABLE_RAG_FULL_PAPER.md into:
1. backend/benchmark_results/VERIFIABLE_RAG_IEEE.docx
2. backend/benchmark_results/VERIFIABLE_RAG_IEEE.pdf
"""

import os
import re
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
    Table, TableStyle, FrameBreak, PageBreak, KeepTogether, Preformatted,
    Image as RLImage
)
from PIL import Image as PILImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE_MD = os.path.join(BASE_DIR, "VERIFIABLE_RAG_FULL_PAPER.md")
DOCX_OUT = os.path.join(BASE_DIR, "VERIFIABLE_RAG_IEEE.docx")
PDF_OUT = os.path.join(BASE_DIR, "VERIFIABLE_RAG_IEEE.pdf")
DOCX_OUT_V2 = os.path.join(BASE_DIR, "VERIFIABLE_RAG_IEEE_v2.docx")
PDF_OUT_V2 = os.path.join(BASE_DIR, "VERIFIABLE_RAG_IEEE_v2.pdf")

# -------------------------------------------------------------
# 1. TEXT CLEANING & PARSING
# -------------------------------------------------------------

def clean_math(tex):
    """Converts LaTeX math expressions to clean Unicode mathematical text."""
    s = tex.strip()
    s = s.replace(r'\frac{1}{k + \text{rank}_m(d)}', '1 / (k + rank_m(d))')
    s = s.replace(r'\frac{\sum_{n=1}^N \mathbb{I}(\text{status}(s_n) = \text{SUPPORTED})}{N}', '[∑_{n=1}^N I(status(s_n) = SUPPORTED)] / N')
    s = re.sub(r'\\mathcal\{([^}]+)\}', r'\1', s)
    s = re.sub(r'\\mathbb\{([^}]+)\}', r'\1', s)
    s = re.sub(r'\\text\{([^}]+)\}', r'\1', s)
    s = re.sub(r'\\texttt\{([^}]+)\}', r'\1', s)
    s = s.replace(r'\in', '∈')
    s = s.replace(r'\notin', '∉')
    s = s.replace(r'\subset', '⊂')
    s = s.replace(r'\bigcup', '∪')
    s = s.replace(r'\dots', '…')
    s = s.replace(r'\times', '×')
    s = s.replace(r'\neq', '≠')
    s = s.replace(r'\ge', '≥')
    s = s.replace(r'\le', '≤')
    s = s.replace(r'\to', '→')
    s = s.replace(r'\leftarrow', '←')
    s = s.replace(r'\tau', 'τ')
    s = s.replace(r'\rho', 'ρ')
    s = s.replace(r'\cdot', '·')
    s = s.replace(r'\approx', '≈')
    s = s.replace(r'\sum', '∑')
    s = s.replace(r'\log', 'log')
    s = s.replace(r'\%', '%')
    s = s.replace(r'\emptyset', '∅')
    s = s.replace(r'\{', '{').replace(r'\}', '}')
    s = s.replace(r'\langle', '<').replace(r'\rangle', '>')
    s = s.replace(r'\textbackslash', '\\')
    s = s.replace(r'\_', '_')
    # Clean subscripts like _{chunks} -> _chunks
    s = re.sub(r'_\{([^}]+)\}', r'_\1', s)
    return s

def clean_inline_math(text):
    """Replaces all $...$ expressions with clean Unicode math."""
    text = re.sub(r'\$([^$]+)\$', lambda m: clean_math(m.group(1)), text)
    # Also clean raw LaTeX escapes in plain text
    text = text.replace(r'\%', '%').replace(r'\log', 'log')
    text = re.sub(r'_\{([^}]+)\}', r'_\1', text)
    return text

def tokenize_markdown(text):
    """Tokenize markdown into ('bold'|'italic'|'code'|'text', value), ensuring inline math and backticks are cleaned."""
    text = clean_inline_math(text)
    pattern = re.compile(r'(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|[^*`]+)')
    tokens = pattern.findall(text)
    runs = []
    for token in tokens:
        if token.startswith('**') and token.endswith('**'):
            inner = token[2:-2].replace('`', '')
            runs.append(('bold', inner))
        elif token.startswith('*') and token.endswith('*'):
            inner = token[1:-1].replace('`', '')
            runs.append(('italic', inner))
        elif token.startswith('`') and token.endswith('`'):
            runs.append(('code', token[1:-1]))
        else:
            val = token.replace('`', '')
            runs.append(('text', val))
    return runs

def markdown_to_reportlab_html(text):
    """Converts markdown text into ReportLab Paragraph XML/HTML."""
    tokens = tokenize_markdown(text)
    out = []
    for kind, val in tokens:
        val_esc = val.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        if kind == 'bold':
            out.append(f"<b>{val_esc}</b>")
        elif kind == 'italic':
            out.append(f"<i>{val_esc}</i>")
        elif kind == 'code':
            out.append(f'<font name="Courier" size="8.5">{val_esc}</font>')
        elif kind == 'math':
            out.append(f"<i>{val_esc}</i>")
        else:
            out.append(val_esc)
    return "".join(out)

# -------------------------------------------------------------
# 2. PARSE SOURCE MARKDOWN FILE
# -------------------------------------------------------------

def parse_manuscript(filepath):
    """Parses VERIFIABLE_RAG_FULL_PAPER.md into structured AST blocks."""
    with open(filepath, "r", encoding="utf-8") as f:
        text = f.read()

    lines = text.split("\n")
    n = len(lines)
    i = 0
    blocks = []
    eq_counter = 0

    abstract_seen = False

    while i < n:
        raw_line = lines[i]
        line = raw_line.strip()

        if not line or line == "---":
            i += 1
            continue

        if line.startswith("# "):
            blocks.append(("title", line[2:].strip()))
            i += 1
        elif not abstract_seen and not line.startswith("**Abstract**—") and (line.startswith("D. Vivek") or "NRIIT" in line or "Author" in line or line.startswith("*")):
            blocks.append(("author_block", line))
            i += 1
        elif line.startswith("**Abstract**—"):
            abstract_seen = True
            blocks.append(("abstract", line[len("**Abstract**—"):].strip()))
            i += 1
        elif line.startswith("**Index Terms**—"):
            blocks.append(("index_terms", line[len("**Index Terms**—"):].strip()))
            i += 1
        elif line.startswith("## "):
            blocks.append(("h1", line[3:].strip()))
            i += 1
        elif line.startswith("### TABLE "):
            caption = line[4:].strip()
            i += 1
            tbl_lines = []
            while i < n and (lines[i].strip().startswith("|") or not lines[i].strip()):
                if lines[i].strip().startswith("|"):
                    tbl_lines.append(lines[i].strip())
                i += 1
            blocks.append(("table", (caption, tbl_lines)))
        elif line.startswith("### "):
            blocks.append(("h2", line[4:].strip()))
            i += 1
        elif line.startswith("$$"):
            eq_lines = [line]
            if not line.endswith("$$") or len(line) == 2:
                i += 1
                while i < n and not lines[i].strip().endswith("$$"):
                    eq_lines.append(lines[i].strip())
                    i += 1
                if i < n:
                    eq_lines.append(lines[i].strip())
            eq_counter += 1
            full_eq = "\n".join(eq_lines).replace("$$", "").strip()
            blocks.append(("equation", (clean_math(full_eq), eq_counter)))
            i += 1
        elif line.startswith("```"):
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip ending ```
            
            # Check for caption or empty lines following
            next_idx = i
            while next_idx < n and not lines[next_idx].strip():
                next_idx += 1
            
            caption = ""
            if next_idx < n and lines[next_idx].strip().startswith("Fig. 1."):
                caption = lines[next_idx].strip()
                i = next_idx + 1
                blocks.append(("figure", ("\n".join(code_lines), caption)))
            elif len(code_lines) > 0 and "Algorithm 1:" in code_lines[0]:
                blocks.append(("algorithm", "\n".join(code_lines)))
            else:
                blocks.append(("code_block", "\n".join(code_lines)))
        elif re.match(r'^\[\d+\]', line):
            blocks.append(("reference", line))
            i += 1
        elif re.match(r'^\d+\.\s+', line):
            # Numbered list item
            num_match = re.match(r'^(\d+\.)\s+(.*)', line)
            p_lines = [num_match.group(2)]
            i += 1
            while i < n and lines[i].startswith("   ") and not lines[i].strip().startswith("$$"):
                p_lines.append(lines[i].strip())
                i += 1
            blocks.append(("numbered_item", (num_match.group(1), " ".join(p_lines))))
        elif line.startswith("- "):
            p_lines = [line[2:].strip()]
            i += 1
            while i < n and lines[i].startswith("  "):
                p_lines.append(lines[i].strip())
                i += 1
            blocks.append(("bullet_item", " ".join(p_lines)))
        elif line.startswith("!["):
            # Image line: ![caption](path)
            img_match = re.match(r'!\[([^\]]*)\]\(([^)]+)\)', line)
            if img_match:
                img_caption = img_match.group(1)
                img_path = img_match.group(2)
                i += 1
                while i < n and not lines[i].strip():
                    i += 1
                if i < n and (lines[i].strip().startswith("*Fig.") or lines[i].strip().startswith("Fig.")):
                    img_caption = lines[i].strip().replace("*", "")
                    i += 1
                blocks.append(("image_figure", (img_path, img_caption)))
        else:
            # Paragraph
            p_lines = [line]
            i += 1
            while i < n:
                nxt = lines[i].strip()
                if not nxt or nxt.startswith("#") or nxt.startswith("$$") or nxt.startswith("```") or nxt.startswith("- ") or nxt.startswith("![") or re.match(r'^\d+\.\s+', nxt) or re.match(r'^\[\d+\]', nxt) or nxt == "---":
                    break
                p_lines.append(nxt)
                i += 1
            blocks.append(("paragraph", " ".join(p_lines)))

    return blocks

def parse_markdown_table_rows(lines):
    rows = []
    for line in lines:
        raw_cells = [c.strip() for c in line.split("|")[1:-1]]
        if all(re.match(r'^:?-+:?$', c) for c in raw_cells if c):
            continue
        rows.append(raw_cells)
    return rows

# -------------------------------------------------------------
# 3. BUILD WORD DOCUMENT (.DOCX)
# -------------------------------------------------------------

def build_docx(blocks, output_path):
    print("Generating DOCX:", output_path)
    doc = Document()
    
    # 1. Page setup: US Letter, margins: top 0.75", bottom 1.0", left 0.65", right 0.65"
    sec0 = doc.sections[0]
    sec0.page_width = Inches(8.5)
    sec0.page_height = Inches(11.0)
    sec0.top_margin = Inches(0.75)
    sec0.bottom_margin = Inches(1.0)
    sec0.left_margin = Inches(0.65)
    sec0.right_margin = Inches(0.65)
    
    # Ensure Section 0 is single-column for Title + Author block
    sec0._sectPr.append(OxmlElement('w:cols'))
    sec0._sectPr.xpath('./w:cols')[0].set(qn('w:num'), '1')
    
    # Find title
    title_text = "VERIFIABLE RAG: A Page-Aware Auditable Architecture for Citation Verification, Evidence Tracing, and Cross-Document Conflict Detection"
    for b_type, content in blocks:
        if b_type == 'title':
            title_text = content
            break

    # Title paragraph
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(12)
    p_title.paragraph_format.line_spacing = 1.1
    r_title = p_title.add_run(title_text)
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(20)
    r_title.font.bold = True

    # Author block (4 authors, shared affiliation)
    p_auth = doc.add_paragraph()
    p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_auth.paragraph_format.space_before = Pt(0)
    p_auth.paragraph_format.space_after = Pt(2)
    p_auth.paragraph_format.line_spacing = 1.0
    r_auth = p_auth.add_run("D. Vivek Chowdary, B. Rojith, T. Sai Prakash, R. Nithineswar\n")
    r_auth.font.name = "Times New Roman"
    r_auth.font.size = Pt(10)
    r_auth.font.bold = True

    r_dept = p_auth.add_run("Dr RVR NRIIT Deemed to be University\n")
    r_dept.font.name = "Times New Roman"
    r_dept.font.size = Pt(9)
    r_dept.font.italic = True

    r_loc = p_auth.add_run("Nunna, Andhra Pradesh, India")
    r_loc.font.name = "Times New Roman"
    r_loc.font.size = Pt(9)

    # Add spacer paragraph after author block
    p_spacer = doc.add_paragraph()
    p_spacer.paragraph_format.space_before = Pt(0)
    p_spacer.paragraph_format.space_after = Pt(12)

    # 2. Add continuous section break switching to TWO COLUMNS
    sec_twocol = doc.add_section(WD_SECTION.CONTINUOUS)
    sec_twocol.top_margin = Inches(0.75)
    sec_twocol.bottom_margin = Inches(1.0)
    sec_twocol.left_margin = Inches(0.65)
    sec_twocol.right_margin = Inches(0.65)
    sec_twocol._sectPr.append(OxmlElement('w:cols'))
    cols_elm = sec_twocol._sectPr.xpath('./w:cols')[0]
    cols_elm.set(qn('w:num'), '2')
    cols_elm.set(qn('w:space'), '360')  # 18 pt gutter

    # Helper to add runs to paragraph
    def add_p(text, bold=False, italic=False, font_size=10, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=0, space_after=3, first_indent=0.15):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.05
        if first_indent > 0:
            p.paragraph_format.first_line_indent = Inches(first_indent)
        tokens = tokenize_markdown(text)
        for kind, val in tokens:
            run = p.add_run(val)
            run.font.name = "Times New Roman"
            run.font.size = Pt(font_size)
            if bold or kind == 'bold':
                run.font.bold = True
            if italic or kind == 'italic':
                run.font.italic = True
            if kind == 'code':
                run.font.name = "Consolas"
                run.font.size = Pt(font_size - 1)
            elif kind == 'math':
                run.font.italic = True
        return p

    def add_h1(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text.upper())
        run.font.name = "Times New Roman"
        run.font.size = Pt(10)
        run.font.bold = True
        return p

    def add_h2(text):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(7)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(9.5)
        run.font.bold = True
        run.font.italic = True
        return p

    def add_eq(eq_text, eq_num):
        table = doc.add_table(rows=1, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        table.columns[0].width = Inches(2.9)
        table.columns[1].width = Inches(0.5)
        tblPr = table._tbl.tblPr
        tblBorders = parse_xml(
            '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '  <w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/>'
            '  <w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
            '</w:tblBorders>'
        )
        tblPr.append(tblBorders)
        
        c1 = table.rows[0].cells[0]
        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p1.paragraph_format.space_before = Pt(2)
        p1.paragraph_format.space_after = Pt(2)
        r1 = p1.add_run(eq_text)
        r1.font.name = "Times New Roman"
        r1.font.size = Pt(9)
        r1.font.italic = True
        
        c2 = table.rows[0].cells[1]
        p2 = c2.paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p2.paragraph_format.space_before = Pt(2)
        p2.paragraph_format.space_after = Pt(2)
        r2 = p2.add_run(f"({eq_num})")
        r2.font.name = "Times New Roman"
        r2.font.size = Pt(9)

    def add_table_docx(caption, tbl_lines):
        # Format table with IEEE caption and rules
        # Tables span full width across page for maximum readability
        s_one = doc.add_section(WD_SECTION.CONTINUOUS)
        s_one._sectPr.append(OxmlElement('w:cols'))
        s_one._sectPr.xpath('./w:cols')[0].set(qn('w:num'), '1')
        
        # Caption above table
        # Example: TABLE I: End-to-End System Evaluation Comparison
        cap_parts = caption.split(":", 1)
        cap_num = cap_parts[0].strip()
        cap_title = cap_parts[1].strip() if len(cap_parts) > 1 else ""
        cap_title = cap_title.replace("($N=36$)", "(N=36)").replace("$N=36$", "N=36").strip()

        p_cap1 = doc.add_paragraph()
        p_cap1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap1.paragraph_format.space_before = Pt(8)
        p_cap1.paragraph_format.space_after = Pt(1)
        p_cap1.paragraph_format.keep_with_next = True
        r_c1 = p_cap1.add_run(cap_num.upper())
        r_c1.font.name = "Times New Roman"
        r_c1.font.size = Pt(9)
        r_c1.font.bold = True

        if cap_title:
            p_cap2 = doc.add_paragraph()
            p_cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap2.paragraph_format.space_before = Pt(0)
            p_cap2.paragraph_format.space_after = Pt(4)
            p_cap2.paragraph_format.keep_with_next = True
            r_c2 = p_cap2.add_run(clean_math(cap_title).upper())
            r_c2.font.name = "Times New Roman"
            r_c2.font.size = Pt(8.5)

        # Parse rows
        parsed_rows = parse_markdown_table_rows(tbl_lines)
        if not parsed_rows:
            return

        num_rows = len(parsed_rows)
        num_cols = len(parsed_rows[0])
        table = doc.add_table(rows=num_rows, cols=num_cols)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False

        # Set width: 7.0 inches total
        total_w = Inches(7.0)
        col_w = int(total_w / num_cols)
        for col in table.columns:
            col.width = col_w
        for row in table.rows:
            for cell in row.cells:
                cell.width = col_w

        # Set IEEE 3-rule borders: Top 1pt, Header bottom 0.5pt, Bottom 1pt
        tblPr = table._tbl.tblPr
        tblBorders = parse_xml(
            '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '  <w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
            '  <w:left w:val="none"/>'
            '  <w:bottom w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
            '  <w:right w:val="none"/>'
            '  <w:insideH w:val="none"/>'
            '  <w:insideV w:val="none"/>'
            '</w:tblBorders>'
        )
        tblPr.append(tblBorders)

        for cell in table.rows[0].cells:
            tcPr = cell._tc.get_or_add_tcPr()
            tcBorders = parse_xml(
                '<w:tcBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
                '</w:tcBorders>'
            )
            tcPr.append(tcBorders)

        # Populate cells
        for r_idx, row_data in enumerate(parsed_rows):
            for c_idx, cell_text in enumerate(row_data):
                cell = table.rows[r_idx].cells[c_idx]
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                
                # Header row centered & bold
                if r_idx == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    tokens = tokenize_markdown(cell_text)
                    for kind, val in tokens:
                        run = p.add_run(val)
                        run.font.name = "Times New Roman"
                        run.font.size = Pt(8.5)
                        run.font.bold = True
                else:
                    # Metric/first col left-aligned, others centered
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
                    tokens = tokenize_markdown(cell_text)
                    for kind, val in tokens:
                        run = p.add_run(val)
                        run.font.name = "Times New Roman"
                        run.font.size = Pt(8)
                        if kind == 'bold':
                            run.font.bold = True
                        if kind == 'italic' or kind == 'math':
                            run.font.italic = True

        p_spacer = doc.add_paragraph()
        p_spacer.paragraph_format.space_before = Pt(0)
        p_spacer.paragraph_format.space_after = Pt(6)

        # Switch back to 2 columns
        s_two = doc.add_section(WD_SECTION.CONTINUOUS)
        s_two._sectPr.append(OxmlElement('w:cols'))
        s_two._sectPr.xpath('./w:cols')[0].set(qn('w:num'), '2')
        s_two._sectPr.xpath('./w:cols')[0].set(qn('w:space'), '360')

    def add_figure_docx(diag_text, caption):
        # Figure in a clean box table
        table = doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        table.columns[0].width = Inches(3.4)
        
        # Border
        tblPr = table._tbl.tblPr
        tblBorders = parse_xml(
            '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '  <w:top w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
            '  <w:left w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
            '  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
            '  <w:right w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
            '  <w:insideH w:val="none"/><w:insideV w:val="none"/>'
            '</w:tblBorders>'
        )
        tblPr.append(tblBorders)

        cell = table.rows[0].cells[0]
        # Shading
        tcPr = cell._tc.get_or_add_tcPr()
        shd = parse_xml('<w:shd xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:val="clear" w:color="auto" w:fill="F9F9F9"/>')
        tcPr.append(shd)

        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.0
        
        ascii_diag = diag_text.replace("┌", "+").replace("┐", "+").replace("└", "+").replace("┘", "+")
        ascii_diag = ascii_diag.replace("─", "-").replace("│", "|")
        ascii_diag = ascii_diag.replace("▼", "v").replace("►", ">").replace("──►", "--->").replace("──>", "--->")
        
        run = p.add_run(ascii_diag)
        run.font.name = "Consolas"
        run.font.size = Pt(6.5)

        # Caption below figure
        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_before = Pt(4)
        p_cap.paragraph_format.space_after = Pt(8)
        p_cap.paragraph_format.keep_with_next = True
        
        cap_match = re.match(r'^(Fig\.\s*\d+\.)\s*(.*)', caption)
        if cap_match:
            r1 = p_cap.add_run(cap_match.group(1) + " ")
            r1.font.name = "Times New Roman"
            r1.font.size = Pt(8.5)
            r1.font.bold = True
            r2 = p_cap.add_run(cap_match.group(2))
            r2.font.name = "Times New Roman"
            r2.font.size = Pt(8.5)
            r2.font.italic = True
        else:
            r = p_cap.add_run(caption)
            r.font.name = "Times New Roman"
            r.font.size = Pt(8.5)
            r.font.italic = True

    def add_image_figure_docx(img_rel_path, caption):
        full_path = os.path.join(BASE_DIR, img_rel_path) if not os.path.isabs(img_rel_path) else img_rel_path
        if not os.path.exists(full_path):
            full_path = os.path.join(BASE_DIR, "figures", os.path.basename(img_rel_path))
        if not os.path.exists(full_path):
            print(f"Warning: image not found {full_path}")
            return

        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(6)
        p_img.paragraph_format.space_after = Pt(2)
        run_img = p_img.add_run()
        run_img.add_picture(full_path, width=Inches(3.35))
        
        # Caption below figure
        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_before = Pt(2)
        p_cap.paragraph_format.space_after = Pt(6)
        p_cap.paragraph_format.keep_with_next = True
        
        cap_match = re.match(r'^(Fig\.\s*\d+\.)\s*(.*)', caption)
        if cap_match:
            r1 = p_cap.add_run(cap_match.group(1) + " ")
            r1.font.name = "Times New Roman"
            r1.font.size = Pt(8.5)
            r1.font.bold = True
            r2 = p_cap.add_run(cap_match.group(2))
            r2.font.name = "Times New Roman"
            r2.font.size = Pt(8.5)
            r2.font.italic = True
        else:
            r = p_cap.add_run(caption)
            r.font.name = "Times New Roman"
            r.font.size = Pt(8.5)
            r.font.italic = True

    def add_algorithm_docx(algo_text):
        table = doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        table.columns[0].width = Inches(3.4)

        tblPr = table._tbl.tblPr
        tblBorders = parse_xml(
            '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '  <w:top w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            '  <w:left w:val="none"/><w:right w:val="none"/>'
            '  <w:bottom w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            '  <w:insideH w:val="none"/><w:insideV w:val="none"/>'
            '</w:tblBorders>'
        )
        tblPr.append(tblBorders)

        cell = table.rows[0].cells[0]
        lines = algo_text.strip().split("\n")
        
        # Line 0: Title
        p0 = cell.paragraphs[0]
        p0.paragraph_format.space_before = Pt(3)
        p0.paragraph_format.space_after = Pt(2)
        r0 = p0.add_run(lines[0])
        r0.font.name = "Times New Roman"
        r0.font.size = Pt(9)
        r0.font.bold = True

        # Header divider
        p_div = cell.add_paragraph()
        p_div.paragraph_format.space_before = Pt(0)
        p_div.paragraph_format.space_after = Pt(2)
        r_d = p_div.add_run("─" * 40)
        r_d.font.name = "Times New Roman"
        r_d.font.size = Pt(6)
        r_d.font.color.rgb = RGBColor(180, 180, 180)

        # Body lines
        for l in lines[1:]:
            if not l.strip():
                continue
            p = cell.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(l)
            if l.startswith("Input:") or l.startswith("Output:"):
                r.font.name = "Times New Roman"
                r.font.size = Pt(8)
                r.font.italic = True
            elif "//" in l:
                r.font.name = "Consolas"
                r.font.size = Pt(7.5)
                r.font.color.rgb = RGBColor(90, 90, 90)
            else:
                r.font.name = "Consolas"
                r.font.size = Pt(7.5)

        p_spacer = doc.add_paragraph()
        p_spacer.paragraph_format.space_before = Pt(0)
        p_spacer.paragraph_format.space_after = Pt(4)

    # Process AST blocks
    for b_type, content in blocks:
        if b_type in ('title', 'author_block'):
            continue  # already added in Section 0
        elif b_type == 'abstract':
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.line_spacing = 1.02
            r_bold = p.add_run("Abstract—")
            r_bold.font.name = "Times New Roman"
            r_bold.font.size = Pt(9)
            r_bold.font.bold = True
            tokens = tokenize_markdown(content)
            for kind, val in tokens:
                run = p.add_run(val)
                run.font.name = "Times New Roman"
                run.font.size = Pt(9)
                if kind == 'bold':
                    run.font.bold = True
                if kind == 'italic' or kind == 'math':
                    run.font.italic = True
                if kind == 'code':
                    run.font.name = "Consolas"
                    run.font.size = Pt(8)
        elif b_type == 'index_terms':
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(10)
            p.paragraph_format.line_spacing = 1.02
            r_bold = p.add_run("Index Terms—")
            r_bold.font.name = "Times New Roman"
            r_bold.font.size = Pt(9)
            r_bold.font.bold = True
            tokens = tokenize_markdown(content)
            for kind, val in tokens:
                run = p.add_run(val)
                run.font.name = "Times New Roman"
                run.font.size = Pt(9)
                if kind == 'bold':
                    run.font.bold = True
                if kind == 'italic' or kind == 'math':
                    run.font.italic = True
        elif b_type == 'h1':
            add_h1(content)
        elif b_type == 'h2':
            add_h2(content)
        elif b_type == 'paragraph':
            add_p(content)
        elif b_type == 'numbered_item':
            num_str, item_text = content
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Inches(0.2)
            p.paragraph_format.first_line_indent = Inches(-0.2)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.05
            r_num = p.add_run(num_str + " ")
            r_num.font.name = "Times New Roman"
            r_num.font.size = Pt(9.5)
            r_num.font.bold = True
            tokens = tokenize_markdown(item_text)
            for kind, val in tokens:
                run = p.add_run(val)
                run.font.name = "Times New Roman"
                run.font.size = Pt(9.5)
                if kind == 'bold':
                    run.font.bold = True
                if kind == 'italic' or kind == 'math':
                    run.font.italic = True
                if kind == 'code':
                    run.font.name = "Consolas"
                    run.font.size = Pt(8.5)
        elif b_type == 'bullet_item':
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Inches(0.2)
            p.paragraph_format.first_line_indent = Inches(-0.2)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.05
            r_bullet = p.add_run("• ")
            r_bullet.font.name = "Times New Roman"
            r_bullet.font.size = Pt(9.5)
            tokens = tokenize_markdown(content)
            for kind, val in tokens:
                run = p.add_run(val)
                run.font.name = "Times New Roman"
                run.font.size = Pt(9.5)
                if kind == 'bold':
                    run.font.bold = True
                if kind == 'italic' or kind == 'math':
                    run.font.italic = True
                if kind == 'code':
                    run.font.name = "Consolas"
                    run.font.size = Pt(8.5)
        elif b_type == 'equation':
            eq_text, eq_num = content
            add_eq(eq_text, eq_num)
        elif b_type == 'figure':
            diag_text, caption = content
            add_figure_docx(diag_text, caption)
        elif b_type == 'image_figure':
            img_rel_path, caption = content
            add_image_figure_docx(img_rel_path, caption)
        elif b_type == 'algorithm':
            add_algorithm_docx(content)
        elif b_type == 'table':
            caption, tbl_lines = content
            add_table_docx(caption, tbl_lines)
        elif b_type == 'code_block':
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.left_indent = Inches(0.15)
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(content)
            r.font.name = "Consolas"
            r.font.size = Pt(8)
        elif b_type == 'reference':
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Inches(0.25)
            p.paragraph_format.first_line_indent = Inches(-0.25)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.0
            tokens = tokenize_markdown(content)
            for kind, val in tokens:
                run = p.add_run(val)
                run.font.name = "Times New Roman"
                run.font.size = Pt(8.5)
                if kind == 'bold':
                    run.font.bold = True
                if kind == 'italic':
                    run.font.italic = True

    doc.save(output_path)
    print("Successfully generated DOCX:", output_path)

# -------------------------------------------------------------
# 4. BUILD PDF DOCUMENT WITH REPORTLAB
# -------------------------------------------------------------

def build_pdf(blocks, output_path):
    print("Generating PDF:", output_path)
    
    # Page setup: Letter (612 x 792 pt)
    # Margins: Left=Right=46.8 pt (0.65 in), Top=Bottom=54 pt (0.75 in)
    W, H = letter
    mx = 46.8
    my = 54
    pw = W - 2 * mx
    ph = H - 2 * my
    col_gap = 18
    col_w = (pw - col_gap) / 2

    # Title area height on page 1
    title_h = 160
    
    # Page 1 template: Top title frame + two columns below
    f_p1_title = Frame(mx, H - my - title_h, pw, title_h, id='p1_title', topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0)
    f_p1_c1 = Frame(mx, my, col_w, ph - title_h - 10, id='p1_c1', topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0)
    f_p1_c2 = Frame(mx + col_w + col_gap, my, col_w, ph - title_h - 10, id='p1_c2', topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0)
    p1_template = PageTemplate(id='FirstPage', frames=[f_p1_title, f_p1_c1, f_p1_c2])

    # Later pages template: Two full-height columns
    f_p2_c1 = Frame(mx, my, col_w, ph, id='p2_c1', topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0)
    f_p2_c2 = Frame(mx + col_w + col_gap, my, col_w, ph, id='p2_c2', topPadding=0, bottomPadding=0, leftPadding=0, rightPadding=0)
    p2_template = PageTemplate(id='TwoCol', frames=[f_p2_c1, f_p2_c2])

    doc = BaseDocTemplate(output_path, pagesize=letter, leftMargin=mx, rightMargin=mx, topMargin=my, bottomMargin=my)
    doc.addPageTemplates([p1_template, p2_template])

    styles = getSampleStyleSheet()

    # Custom styles
    style_title = ParagraphStyle('TitleStyle', fontName='Times-Bold', fontSize=17, leading=20, alignment=TA_CENTER)
    style_author_name = ParagraphStyle('AuthName', fontName='Times-Bold', fontSize=9.5, leading=11, alignment=TA_CENTER)
    style_author_dept = ParagraphStyle('AuthDept', fontName='Times-Italic', fontSize=8.5, leading=10, alignment=TA_CENTER)
    style_author_loc = ParagraphStyle('AuthLoc', fontName='Times-Roman', fontSize=8.5, leading=10, alignment=TA_CENTER)
    
    style_abstract = ParagraphStyle('Abstract', fontName='Times-Roman', fontSize=8.5, leading=10.5, alignment=TA_JUSTIFY, spaceAfter=4)
    style_index_terms = ParagraphStyle('IndexTerms', fontName='Times-Roman', fontSize=8.5, leading=10.5, alignment=TA_JUSTIFY, spaceAfter=8)
    
    style_h1 = ParagraphStyle('H1', fontName='Times-Bold', fontSize=9.5, leading=12, alignment=TA_CENTER, spaceBefore=8, spaceAfter=3, keepWithNext=True)
    style_h2 = ParagraphStyle('H2', fontName='Times-BoldItalic', fontSize=9, leading=11, alignment=TA_LEFT, spaceBefore=6, spaceAfter=2, keepWithNext=True)
    style_body = ParagraphStyle('Body', fontName='Times-Roman', fontSize=9, leading=11, alignment=TA_JUSTIFY, firstLineIndent=10, spaceAfter=3)
    style_item = ParagraphStyle('Item', fontName='Times-Roman', fontSize=9, leading=11, alignment=TA_JUSTIFY, leftIndent=12, firstLineIndent=-12, spaceAfter=2)
    style_bullet = ParagraphStyle('Bullet', fontName='Times-Roman', fontSize=9, leading=11, alignment=TA_JUSTIFY, leftIndent=10, firstLineIndent=-10, spaceAfter=2)
    style_ref = ParagraphStyle('Ref', fontName='Times-Roman', fontSize=7.5, leading=8.5, alignment=TA_JUSTIFY, leftIndent=14, firstLineIndent=-14, spaceAfter=1.2)

    style_eq = ParagraphStyle('Eq', fontName='Times-Italic', fontSize=8.5, leading=10, alignment=TA_CENTER)
    style_eq_num = ParagraphStyle('EqNum', fontName='Times-Roman', fontSize=8.5, leading=10, alignment=TA_RIGHT)
    style_cap = ParagraphStyle('Cap', fontName='Times-Roman', fontSize=8, leading=9.5, alignment=TA_CENTER, spaceBefore=3, spaceAfter=6, keepWithNext=True)

    story = []

    # 1. Title
    title_text = "VERIFIABLE RAG: A Page-Aware Auditable Architecture for Citation Verification, Evidence Tracing, and Cross-Document Conflict Detection"
    for b_type, content in blocks:
        if b_type == 'title':
            title_text = content
            break

    story.append(Paragraph(f"<b>{title_text}</b>", style_title))
    story.append(Spacer(1, 8))

    # 2. Author Block Table (4 authors, shared affiliation)
    story.append(Paragraph("<b>D. Vivek Chowdary, B. Rojith, T. Sai Prakash, R. Nithineswar</b>", style_author_name))
    story.append(Spacer(1, 3))
    story.append(Paragraph("<i>Dr RVR NRIIT Deemed to be University</i>", style_author_dept))
    story.append(Paragraph("Nunna, Andhra Pradesh, India", style_author_loc))
    story.append(Spacer(1, 8))
    story.append(FrameBreak())  # Break out of title frame into Column 1!

    from reportlab.platypus import NextPageTemplate
    story.append(NextPageTemplate('TwoCol'))

    # Helper for table in column (width 250 pt)
    def make_rl_table(caption, tbl_lines):
        cap_parts = caption.split(":", 1)
        cap_num = cap_parts[0].strip()
        cap_title = cap_parts[1].strip() if len(cap_parts) > 1 else ""
        cap_title = cap_title.replace("($N=36$)", "(N=36)").replace("$N=36$", "N=36").strip()

        cap_p1 = Paragraph(f"<b>{cap_num.upper()}</b>", style_cap)
        cap_p2 = Paragraph(f"{clean_math(cap_title).upper()}", style_cap) if cap_title else None

        rows = parse_markdown_table_rows(tbl_lines)
        if not rows:
            return []

        num_cols = len(rows[0])
        # Define column widths based on table
        if num_cols == 5:
            # Table I: Metric, Denom, Sys A, Sys B, Sys C
            c_widths = [68, 42, 45, 45, 50]
        elif num_cols == 4:
            # Table II: Metric, Sys A, Sys B, Sys C
            c_widths = [82, 54, 57, 57]
        elif num_cols == 9:
            # Table III: Cfg, Cond, Corr, Faith, Rec, Prec, F1, Lat, Tok
            c_widths = [16, 56, 32, 26, 26, 26, 26, 24, 18]
            clean_headers = [
                "Cfg", "Condition", "Ans. Corr.<br/>(N=36)", "Faith.<br/>(N=36)",
                "Recall<br/>(N=50)", "Prec.<br/>(N=50)", "Conf. F1<br/>(N=14)", "Lat.<br/>(s)", "Tok."
            ]
            rows[0] = clean_headers
        else:
            c_widths = [col_w / num_cols] * num_cols

        style_th = ParagraphStyle('TH', fontName='Times-Bold', fontSize=5.5 if num_cols == 9 else 6.5, leading=6.5 if num_cols == 9 else 7.5, alignment=TA_CENTER)
        style_td = ParagraphStyle('TD', fontName='Times-Roman', fontSize=5.5 if num_cols == 9 else 6.5, leading=6.5 if num_cols == 9 else 7.5, alignment=TA_CENTER)
        style_td_l = ParagraphStyle('TDL', fontName='Times-Roman', fontSize=5.5 if num_cols == 9 else 6.5, leading=6.5 if num_cols == 9 else 7.5, alignment=TA_LEFT)

        data = []
        for r_idx, row in enumerate(rows):
            row_cells = []
            for c_idx, val in enumerate(row):
                val_html = markdown_to_reportlab_html(val) if not (num_cols == 9 and r_idx == 0) else val
                if r_idx == 0:
                    row_cells.append(Paragraph(f"<b>{val_html}</b>", style_th))
                else:
                    st = style_td_l if c_idx == 0 or (num_cols == 9 and c_idx == 1) else style_td
                    row_cells.append(Paragraph(val_html, st))
            data.append(row_cells)

        t = Table(data, colWidths=c_widths)
        t.setStyle(TableStyle([
            ('LINEABOVE', (0,0), (-1,0), 1, colors.black),
            ('LINEBELOW', (0,0), (-1,0), 0.5, colors.black),
            ('LINEBELOW', (0,-1), (-1,-1), 1, colors.black),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 1.5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 1.5),
            ('LEFTPADDING', (0,0), (-1,-1), 1),
            ('RIGHTPADDING', (0,0), (-1,-1), 1),
        ]))

        res = [Spacer(1, 4), cap_p1]
        if cap_p2:
            res.append(cap_p2)
        res.append(t)
        res.append(Spacer(1, 4))
        return res

    def make_rl_fig(diag_text, caption):
        # Convert box-drawing characters to clean ASCII
        ascii_diag = diag_text
        ascii_diag = ascii_diag.replace("┌", "+").replace("┐", "+").replace("└", "+").replace("┘", "+")
        ascii_diag = ascii_diag.replace("─", "-").replace("│", "|")
        ascii_diag = ascii_diag.replace("▼", "v").replace("►", ">").replace("──►", "--->").replace("──>", "--->")
        
        pre = Preformatted(ascii_diag, ParagraphStyle('Pre', fontName='Courier', fontSize=5.5, leading=6.5))
        t = Table([[pre]], colWidths=[col_w])
        t.setStyle(TableStyle([
            ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#CCCCCC')),
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F9F9F9')),
            ('TOPPADDING', (0,0), (-1,-1), 3),
            ('BOTTOMPADDING', (0,0), (-1,-1), 3),
            ('LEFTPADDING', (0,0), (-1,-1), 3),
            ('RIGHTPADDING', (0,0), (-1,-1), 3),
        ]))
        
        cap_p = Paragraph(f"<i><b>Fig. 1.</b> {caption.replace('Fig. 1.', '').strip()}</i>", style_cap)
        return [Spacer(1, 4), t, cap_p, Spacer(1, 4)]

    def make_rl_image_figure(img_rel_path, caption):
        full_path = os.path.join(BASE_DIR, img_rel_path) if not os.path.isabs(img_rel_path) else img_rel_path
        if not os.path.exists(full_path):
            full_path = os.path.join(BASE_DIR, "figures", os.path.basename(img_rel_path))
        if not os.path.exists(full_path):
            print(f"Warning: image not found {full_path}")
            return []
            
        with PILImage.open(full_path) as im:
            orig_w, orig_h = im.size
        
        target_w = col_w - 10  # 240.2 pt
        target_h = target_w * (orig_h / orig_w)
        
        rl_img = RLImage(full_path, width=target_w, height=target_h)
        
        cap_match = re.match(r'^(Fig\.\s*\d+\.)\s*(.*)', caption)
        if cap_match:
            cap_html = f"<i><b>{cap_match.group(1)}</b> {cap_match.group(2)}</i>"
        else:
            cap_html = f"<i>{caption}</i>"
            
        p_cap = Paragraph(cap_html, style_cap)
        
        t_img = Table([[rl_img]], colWidths=[col_w])
        t_img.setStyle(TableStyle([
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 2),
            ('BOTTOMPADDING', (0,0), (-1,-1), 2),
            ('LEFTPADDING', (0,0), (-1,-1), 0),
            ('RIGHTPADDING', (0,0), (-1,-1), 0),
        ]))
        
        elements = [
            Spacer(1, 4),
            t_img,
            p_cap,
            Spacer(1, 4)
        ]
        return [KeepTogether(elements)]

    def make_rl_algo(algo_text):
        lines = algo_text.strip().split("\n")
        t_header = Paragraph(f"<b>{lines[0]}</b>", ParagraphStyle('AlgoTitle', fontName='Times-Bold', fontSize=8, leading=10))
        
        body_p = []
        for l in lines[1:]:
            if not l.strip():
                continue
            l_esc = l.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            if l.startswith("Input:") or l.startswith("Output:"):
                body_p.append(Paragraph(f"<i>{l_esc}</i>", ParagraphStyle('AlgoIO', fontName='Times-Italic', fontSize=6.5, leading=8)))
            elif "//" in l:
                body_p.append(Paragraph(f"<font color='#555555'>{l_esc}</font>", ParagraphStyle('AlgoComm', fontName='Courier', fontSize=6, leading=7.2)))
            else:
                body_p.append(Paragraph(l_esc, ParagraphStyle('AlgoCode', fontName='Courier', fontSize=6, leading=7.2)))

        t = Table([[t_header], [body_p]], colWidths=[col_w])
        t.setStyle(TableStyle([
            ('LINEABOVE', (0,0), (-1,0), 1, colors.black),
            ('LINEBELOW', (0,0), (-1,0), 0.5, colors.black),
            ('LINEBELOW', (0,-1), (-1,-1), 1, colors.black),
            ('TOPPADDING', (0,0), (-1,-1), 2),
            ('BOTTOMPADDING', (0,0), (-1,-1), 2),
            ('LEFTPADDING', (0,0), (-1,-1), 2),
            ('RIGHTPADDING', (0,0), (-1,-1), 2),
        ]))
        return [Spacer(1, 4), t, Spacer(1, 4)]

    # Add blocks to story
    for b_type, content in blocks:
        if b_type in ('title', 'author_block'):
            continue
        elif b_type == 'abstract':
            html_content = markdown_to_reportlab_html(content)
            story.append(Paragraph(f"<b>Abstract</b>—{html_content}", style_abstract))
        elif b_type == 'index_terms':
            html_content = markdown_to_reportlab_html(content)
            story.append(Paragraph(f"<b>Index Terms</b>—{html_content}", style_index_terms))
        elif b_type == 'h1':
            story.append(Paragraph(f"<b>{content.upper()}</b>", style_h1))
        elif b_type == 'h2':
            story.append(Paragraph(f"<b><i>{content}</i></b>", style_h2))
        elif b_type == 'paragraph':
            story.append(Paragraph(markdown_to_reportlab_html(content), style_body))
        elif b_type == 'numbered_item':
            num_str, item_text = content
            story.append(Paragraph(f"<b>{num_str}</b> {markdown_to_reportlab_html(item_text)}", style_item))
        elif b_type == 'bullet_item':
            story.append(Paragraph(f"• {markdown_to_reportlab_html(content)}", style_bullet))
        elif b_type == 'equation':
            eq_text, eq_num = content
            eq_esc = eq_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            t_eq = Table([[Paragraph(eq_esc, style_eq), Paragraph(f"({eq_num})", style_eq_num)]], colWidths=[col_w - 28, 28])
            t_eq.setStyle(TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('TOPPADDING', (0,0), (-1,-1), 1),
                ('BOTTOMPADDING', (0,0), (-1,-1), 1),
                ('LEFTPADDING', (0,0), (-1,-1), 0),
                ('RIGHTPADDING', (0,0), (-1,-1), 0),
            ]))
            story.append(Spacer(1, 2))
            story.append(t_eq)
            story.append(Spacer(1, 2))
        elif b_type == 'figure':
            diag_text, caption = content
            story.extend(make_rl_fig(diag_text, caption))
        elif b_type == 'image_figure':
            img_rel_path, caption = content
            story.extend(make_rl_image_figure(img_rel_path, caption))
        elif b_type == 'algorithm':
            story.extend(make_rl_algo(content))
        elif b_type == 'table':
            caption, tbl_lines = content
            story.extend(make_rl_table(caption, tbl_lines))
        elif b_type == 'code_block':
            story.append(Preformatted(content, ParagraphStyle('Code', fontName='Courier', fontSize=7, leading=8.5, leftIndent=10)))
        elif b_type == 'reference':
            # Normalize Turkish characters for Type 1 font
            ref_clean = content.replace("Oğuz", "Oguz")
            story.append(Paragraph(markdown_to_reportlab_html(ref_clean), style_ref))

    doc.build(story)
    print("Successfully generated PDF:", output_path)

# -------------------------------------------------------------
# 5. MAIN EXECUTION
# -------------------------------------------------------------

if __name__ == "__main__":
    print(f"Reading source manuscript: {SOURCE_MD}")
    blocks = parse_manuscript(SOURCE_MD)
    print(f"Parsed {len(blocks)} AST blocks from manuscript.")

    # 1. Build DOCX (v2 and primary)
    build_docx(blocks, DOCX_OUT_V2)
    build_docx(blocks, DOCX_OUT)

    # 2. Build PDF (v2 and primary)
    build_pdf(blocks, PDF_OUT_V2)
    build_pdf(blocks, PDF_OUT)

    print("All documents generated successfully.")
