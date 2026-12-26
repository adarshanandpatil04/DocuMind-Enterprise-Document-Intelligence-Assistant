import pytest
from documind.visual_analysis import analyse_pdf_figures


def test_visual_analysis_requires_gemini_key(monkeypatch, tmp_path):
    from documind import visual_analysis
    monkeypatch.setattr(visual_analysis.settings, "gemini_key", "")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        analyse_pdf_figures({"kind": "pdf", "path": str(tmp_path / "x.pdf"), "name": "x.pdf"})


def test_visual_analysis_rejects_non_pdf(monkeypatch):
    from documind import visual_analysis
    monkeypatch.setattr(visual_analysis.settings, "gemini_key", "test")
    with pytest.raises(ValueError, match="PDF"):
        analyse_pdf_figures({"kind": "docx", "path": "x.docx", "name": "x.docx"})
