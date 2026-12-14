"""Resume text extraction for PDF and DOCX files."""
from pathlib import Path
from typing import Union

import pdfplumber
from docx import Document


class ResumeExtractionError(Exception):
    """Raised when a resume file cannot be parsed or contains no extractable text."""


def extract_text_from_pdf(file_path: Union[str, Path]) -> str:
    """Extract text from a PDF file using pdfplumber."""
    text_parts = []
    try:
        with pdfplumber.open(str(file_path)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_parts.append(page_text)
    except Exception as exc:
        raise ResumeExtractionError(f"Failed to parse PDF: {exc}") from exc
    return "\n".join(text_parts).strip()


def extract_text_from_docx(file_path: Union[str, Path]) -> str:
    """Extract text from a DOCX file including paragraphs and tables."""
    try:
        doc = Document(str(file_path))
    except Exception as exc:
        raise ResumeExtractionError(f"Failed to parse DOCX: {exc}") from exc

    parts = []
    for para in doc.paragraphs:
        if para.text and para.text.strip():
            parts.append(para.text.strip())

    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    return "\n".join(parts).strip()


def extract_resume_text(file_path: Union[str, Path]) -> str:
    """Extract raw text from a supported resume file (.pdf or .docx)."""
    path = Path(file_path)
    if not path.exists():
        raise ResumeExtractionError(f"Resume file not found: {path.name}")

    ext = path.suffix.lower()
    if ext == ".pdf":
        text = extract_text_from_pdf(path)
    elif ext == ".docx":
        text = extract_text_from_docx(path)
    else:
        raise ResumeExtractionError(f"Unsupported file format '{ext}'. Only PDF and DOCX are supported.")

    if not text or len(text.strip()) < 20:
        raise ResumeExtractionError(
            "Resume appears empty or image-only (no extractable text found)."
        )
    return text
