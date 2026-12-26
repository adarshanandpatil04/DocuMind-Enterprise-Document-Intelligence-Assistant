"""Opt-in multimodal analysis of charts and figures embedded in PDF pages."""
from __future__ import annotations

import io
from pathlib import Path

from .config import settings


FIGURE_PROMPT = """Inspect this PDF page image for charts, plots, diagrams, tables or other figures.
Describe only information visibly supported by the image. For charts, identify the chart type,
axis labels and units, legend/series, visible trends, approximate values only when readable,
and any caveats caused by low resolution. For diagrams, explain the visible components and
connections. Do not infer missing values or invent labels. If there is no meaningful figure,
say so. Return concise structured Markdown."""


def analyse_pdf_figures(document: dict, max_pages: int = 8) -> dict:
    """Analyse selected PDF pages with configured Gemini vision after explicit user action.

    This sends rendered page images to the configured Gemini endpoint. The caller/UI must
    clearly disclose this and require opt-in before invoking the function.
    """
    if not settings.gemini_key:
        raise RuntimeError("Configure GEMINI_API_KEY to use optional visual analysis.")
    if document.get("kind") != "pdf":
        raise ValueError("Visual chart analysis currently supports PDF documents only.")
    path = Path(document.get("path", ""))
    if not path.is_file():
        raise FileNotFoundError("The original PDF file is not available in this workspace.")
    try:
        import fitz
        import google.generativeai as genai
    except ImportError as exc:
        raise RuntimeError("Install the core PDF and Gemini dependencies first.") from exc

    genai.configure(api_key=settings.gemini_key)
    model = genai.GenerativeModel(settings.gemini_model)
    results = []
    with fitz.open(path) as pdf:
        candidates = []
        for index, page in enumerate(pdf):
            # Include image-bearing or vector-drawing pages; avoid sending text-only pages.
            if page.get_images(full=True) or page.get_drawings():
                candidates.append((index + 1, page))
            if len(candidates) >= max(1, min(int(max_pages), 12)):
                break
        for page_no, page in candidates:
            pix = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
            image_bytes = pix.tobytes("png")
            response = model.generate_content([
                FIGURE_PROMPT,
                {"mime_type": "image/png", "data": image_bytes},
            ])
            results.append({
                "document": document["name"],
                "page": page_no,
                "analysis": getattr(response, "text", "") or "No readable analysis returned.",
            })
    return {
        "document": document["name"],
        "pages_examined": len(results),
        "results": results,
        "privacy_note": "Selected PDF page images were sent to the configured Gemini service for analysis.",
        "limitations": "Descriptions and approximate chart values must be checked against the original figure; visual interpretation can be wrong.",
    }
