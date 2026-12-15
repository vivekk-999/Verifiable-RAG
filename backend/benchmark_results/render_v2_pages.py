import os
import pypdfium2 as pdfium

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(BASE_DIR, "VERIFIABLE_RAG_IEEE_v2.pdf")
# Use a temporary directory so this script works on any machine.
import tempfile
SCRATCH_DIR = tempfile.mkdtemp(prefix="verifiable_rag_pages_")

pdf = pdfium.PdfDocument(PDF_PATH)
n_pages = len(pdf)
print(f"Total pages in VERIFIABLE_RAG_IEEE_v2.pdf: {n_pages}")

for i in range(n_pages):
    page = pdf[i]
    # Render at 144 DPI (scale = 2)
    image = page.render(scale=2.0).to_pil()
    out_img = os.path.join(SCRATCH_DIR, f"page_{i+1}.png")
    image.save(out_img)
    print(f"Saved: {out_img}")

print("Done rendering all pages.")
