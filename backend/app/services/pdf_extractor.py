"""PDF text and table extraction service with validation and OCR fallback hook."""

from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from pypdf import PdfReader


@dataclass
class PDFExtractionResult:
    """Extracted text and metadata from a PDF invoice."""

    text: str
    page_count: int
    extraction_method: str
    tables_summary: str = ""
    warnings: list[str] = field(default_factory=list)


def _format_tables(tables: list[list[list[str | None]]]) -> str:
    """Convert pdfplumber tables into clean pipe-delimited text rows."""
    formatted_sections: list[str] = []
    for idx, table in enumerate(tables, start=1):
        rows: list[str] = []
        for row in table:
            cells = [cell.strip().replace("\n", " ") if cell else "" for cell in row]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            formatted_sections.append(f"[Table {idx}]\n" + "\n".join(rows))
    return "\n\n".join(formatted_sections)


def extract_pdf_text(file_path: Path) -> PDFExtractionResult:
    """Extract embedded text and tabular line items from a PDF invoice."""
    if not file_path.exists():
        raise FileNotFoundError(f"PDF file not found: {file_path}")

    header = file_path.read_bytes()[:5]
    if not header.startswith(b"%PDF"):
        raise ValueError("Uploaded file is not a valid PDF document.")

    warnings: list[str] = []
    pages_text: list[str] = []
    tables_text_parts: list[str] = []
    page_count = 0
    method = "pdfplumber"

    try:
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page_idx, page in enumerate(pdf.pages, start=1):
                page_txt = (page.extract_text() or "").strip()
                if page_txt:
                    pages_text.append(f"--- Page {page_idx} ---\n{page_txt}")
                raw_tables = page.extract_tables() or []
                if raw_tables:
                    formatted = _format_tables(raw_tables)
                    if formatted:
                        tables_text_parts.append(formatted)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"pdfplumber fallback triggered: {exc}")
        pages_text = []

    combined_text = "\n\n".join(pages_text).strip()

    if not combined_text:
        method = "pypdf"
        reader = PdfReader(str(file_path))
        page_count = len(reader.pages)
        pypdf_pages: list[str] = []
        for page_idx, pypdf_page in enumerate(reader.pages, start=1):
            txt = (pypdf_page.extract_text() or "").strip()
            if txt:
                pypdf_pages.append(f"--- Page {page_idx} ---\n{txt}")
        combined_text = "\n\n".join(pypdf_pages).strip()

    if not combined_text:
        method = "empty_ocr_needed"
        warnings.append(
            "No embedded text found in PDF (possibly a scanned image). "
            "Configure Tesseract OCR for image-only PDFs."
        )

    tables_summary = "\n\n".join(tables_text_parts).strip()
    if tables_summary and tables_summary not in combined_text:
        combined_text = f"{combined_text}\n\n[Extracted Tables]\n{tables_summary}".strip()

    return PDFExtractionResult(
        text=combined_text,
        page_count=page_count,
        extraction_method=method,
        tables_summary=tables_summary,
        warnings=warnings,
    )
