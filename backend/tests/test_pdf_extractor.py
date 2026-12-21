"""Tests for PDF text and table extraction."""

from pathlib import Path

import pytest

from app.services.pdf_extractor import extract_pdf_text
from app.services.seed_data import ensure_sample_pdfs


def test_extract_sample_invoice_pdf(tmp_path: Path) -> None:
    """Verify pdfplumber extracts vendor, invoice #, PO #, and totals from generated PDFs."""
    pdfs = ensure_sample_pdfs(tmp_path)
    matched_pdf = next(p for p in pdfs if p.name == "INV-2026-1001_matched.pdf")

    result = extract_pdf_text(matched_pdf)
    assert result.page_count == 1
    assert "Acme Cloud Services Inc." in result.text
    assert "INV-2026-1001" in result.text
    assert "PO-2026-001" in result.text
    assert "$2,592.00" in result.text


def test_extract_rejects_non_pdf_bytes(tmp_path: Path) -> None:
    """Verify non-PDF files fail cleanly with ValueError."""
    bad_file = tmp_path / "fake.pdf"
    bad_file.write_text("Not a PDF document", encoding="utf-8")

    with pytest.raises(ValueError, match="not a valid PDF"):
        extract_pdf_text(bad_file)


def test_extract_missing_file_raises(tmp_path: Path) -> None:
    """Verify missing PDF path raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        extract_pdf_text(tmp_path / "does_not_exist.pdf")
