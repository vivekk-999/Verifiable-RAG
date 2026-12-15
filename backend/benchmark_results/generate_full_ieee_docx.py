import os
import re
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

def create_document():
    doc = docx.Document()
    
    # Page setup: Standard US Letter
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)

    # Read markdown
    with open('backend/benchmark_results/VERIFIABLE_RAG_FULL_PAPER.md', 'r') as f:
        md_text = f.read()

    # --- Title & Authors (Single Column) ---
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(12)
    p_title.paragraph_format.line_spacing = 1.1
    r_title = p_title.add_run("VERIFIABLE RAG: A Page-Aware Auditable Architecture for Citation Verification, Evidence Tracing, and Cross-Document Conflict Detection")
    r_title.bold = True
    r_title.font.name = 'Times New Roman'
    r_title.font.size = Pt(20)

    # Author Block Table (3 placeholder columns, borderless)
    table_auth = doc.add_table(rows=1, cols=3)
    table_auth.alignment = WD_TABLE_ALIGNMENT.CENTER
    col_w = Inches(2.4)
    for c in table_auth.rows[0].cells:
        c.width = col_w

    authors = [
        ("[Author 1 Name]", "[Department / Institution]", "[City, Country]", "[Email]"),
        ("[Author 2 Name]", "[Department / Institution]", "[City, Country]", "[Email]"),
        ("[Author 3 Name]", "[Department / Institution]", "[City, Country]", "[Email]")
    ]

    for idx, (name, dept, loc, email) in enumerate(authors):
        cell = table_auth.rows[0].cells[idx]
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        r_n = p.add_run(name + "\n")
        r_n.bold = True
        r_n.font.name = 'Times New Roman'
        r_n.font.size = Pt(10)
        
        r_d = p.add_run(dept + "\n" + loc + "\n")
        r_d.font.name = 'Times New Roman'
        r_d.font.size = Pt(9)

        r_e = p.add_run(email)
        r_e.italic = True
        r_e.font.name = 'Times New Roman'
        r_e.font.size = Pt(9)

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # --- Switch to Two-Column Layout ---
    sec_2col = doc.add_section(WD_SECTION.CONTINUOUS)
    sectPr = sec_2col._sectPr
    cols = OxmlElement('w:cols')
    cols.set(qn('w:num'), '2')
    cols.set(qn('w:space'), '360') # 18 pt = 0.25 inch gutter
    sectPr.append(cols)

    return doc

print("Init test passed")
