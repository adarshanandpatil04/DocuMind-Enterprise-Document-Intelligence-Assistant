from docx import Document
from documind.store import DocumentStore, _tokens


def test_unicode_tokenization_keeps_indic_words():
    tokens = _tokens("ಕನ್ನಡ ಕೃಷಿ हिंदी दस्तावेज़")
    assert "ಕನ್ನಡ" in tokens
    assert "ಕೃಷಿ" in tokens
    assert "हिंदी" in tokens
    assert "दस्तावेज़" in tokens


def test_docx_extracts_paragraphs_and_tables_in_order(tmp_path):
    path = tmp_path / "sample.docx"
    doc = Document()
    doc.add_paragraph("Policy introduction")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Role"
    table.cell(0, 1).text = "Permission"
    table.cell(1, 0).text = "Nurse"
    table.cell(1, 1).text = "Read patient notes"
    doc.add_paragraph("Policy conclusion")
    doc.save(path)

    store = DocumentStore(tmp_path / "store")
    pages = store._extract(path, "docx")
    extracted = "\\n".join(text for _, text in pages)
    assert extracted.index("Policy introduction") < extracted.index("[TABLE]")
    assert "Role | Permission" in extracted
    assert "Nurse | Read patient notes" in extracted
    assert extracted.index("[/TABLE]") < extracted.index("Policy conclusion")


def test_pdf_table_extraction_preserves_rows(tmp_path):
    import fitz
    path = tmp_path / "table.pdf"
    pdf = fitz.open(); page = pdf.new_page()
    for x in [50, 200, 350]: page.draw_line((x, 50), (x, 150), width=1)
    for y in [50, 100, 150]: page.draw_line((50, y), (350, y), width=1)
    page.insert_text((60, 80), "Role"); page.insert_text((210, 80), "Access")
    page.insert_text((60, 130), "Nurse"); page.insert_text((210, 130), "Read")
    pdf.save(path); pdf.close()
    store = DocumentStore(tmp_path / "pdf-store")
    extracted = store._extract(path, "pdf")[0][1]
    assert "[PDF TABLE]" in extracted
    assert "Role | Access" in extracted
    assert "Nurse | Read" in extracted


def test_pdf_embedded_image_ocr_when_tesseract_available(tmp_path):
    import shutil
    import pytest
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract binary is not installed")
    Image = pytest.importorskip("PIL.Image")
    ImageDraw = pytest.importorskip("PIL.ImageDraw")
    import fitz
    import io
    image = Image.new("RGB", (700, 180), "white")
    ImageDraw.Draw(image).text((20, 60), "HELLO POLICY DOCUMENT", fill="black")
    buf = io.BytesIO(); image.save(buf, format="PNG")
    path = tmp_path / "image.pdf"
    pdf = fitz.open(); page = pdf.new_page(); page.insert_image(fitz.Rect(40, 40, 540, 180), stream=buf.getvalue()); pdf.save(path); pdf.close()
    store = DocumentStore(tmp_path / "ocr-store")
    extracted = store._extract(path, "pdf")[0][1]
    assert "[IMAGE OCR]" in extracted
    assert "POLICY" in extracted.upper()
