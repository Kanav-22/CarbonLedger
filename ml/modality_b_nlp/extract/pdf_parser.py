"""PDF -> text for Project Design Documents, using PyMuPDF (already installed).

Keeps a section-aware option: returns the full text, and a helper to slice the most relevant
sections (project area, crediting period, baseline) to keep the LLM prompt focused and cheap.
"""

from __future__ import annotations

import re
from typing import List

try:
    import fitz  # PyMuPDF
except Exception:  # pragma: no cover
    fitz = None  # type: ignore

# Headings that tend to carry the fields we extract.
RELEVANT_HEADINGS = [
    "project location",
    "project area",
    "crediting period",
    "baseline",
    "estimated",
    "emission reduction",
    "methodology",
    "additionality",
]


def pdf_to_text(path: str) -> str:
    if fitz is None:
        raise RuntimeError("PyMuPDF (fitz) not installed; pip install pymupdf")
    doc = fitz.open(path)
    return "\n".join(page.get_text() for page in doc)


def pdf_bytes_to_text(data: bytes) -> str:
    """Extract text from raw PDF bytes (e.g. an uploaded file)."""
    if fitz is None:
        raise RuntimeError("PyMuPDF (fitz) not installed; pip install pymupdf")
    doc = fitz.open(stream=data, filetype="pdf")
    return "\n".join(page.get_text() for page in doc)


def relevant_excerpt(text: str, max_chars: int = 6000) -> str:
    """Return paragraphs near relevant headings, capped, to focus the LLM prompt."""
    lines = text.splitlines()
    keep: List[str] = []
    window = 0
    for line in lines:
        low = line.lower()
        if any(h in low for h in RELEVANT_HEADINGS):
            window = 8  # keep the next few lines after a relevant heading
        if window > 0:
            keep.append(line.strip())
            window -= 1
    excerpt = "\n".join(l for l in keep if l)
    if not excerpt:
        excerpt = re.sub(r"\n{2,}", "\n", text)
    return excerpt[:max_chars]
