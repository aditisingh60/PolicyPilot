"""Tests for PyMuPDF extraction, empty pages, malformed PDFs, and scanned PDF detection."""

from pathlib import Path

import pymupdf
import pytest

from app.core.config import Settings
from app.core.exceptions import ScannedPDFError, ValidationDomainError
from app.services.pdf_extractor import PDFExtractorService


def _create_sample_pdf_with_empty_page(path: Path) -> Path:
    """Create a 3-page PDF: page 1 heading+text, page 2 empty, page 3 subheading+text."""
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_text((72, 72), "1. Leave Policy Overview", fontsize=16)
    p1.insert_text(
        (72, 110),
        "Full-time employees accrue 20 days of paid annual leave per calendar year. "
        "Unused leave up to 5 days may carry over into the first quarter.",
        fontsize=11,
    )

    # Page 2 intentionally blank
    doc.new_page()

    p3 = doc.new_page()
    p3.insert_text((72, 72), "2. Remote Work Eligibility", fontsize=16)
    p3.insert_text(
        (72, 110),
        "Employees who have completed their 90-day onboarding period may request "
        "hybrid remote schedules with manager approval.",
        fontsize=11,
    )

    doc.save(str(path))
    doc.close()
    return path


def _create_scanned_image_only_pdf(path: Path) -> Path:
    """Create a 2-page PDF containing only embedded raster images and zero text."""
    doc = pymupdf.open()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 200), 0)
    pix.set_rect(pix.irect, (240, 240, 240))
    for _ in range(2):
        page = doc.new_page()
        page.insert_image(pymupdf.Rect(50, 50, 250, 250), pixmap=pix)
    doc.save(str(path))
    doc.close()
    return path


def test_pdf_extraction_preserves_pages_headings_and_handles_empty_pages(
    tmp_path: Path,
) -> None:
    """Extractor preserves 1-indexed pages, headings, paragraphs, and tracks empty pages."""
    pdf_path = _create_sample_pdf_with_empty_page(tmp_path / "policy.pdf")
    extractor = PDFExtractorService(Settings())

    result = extractor.extract_document(pdf_path, document_id="doc-policy")

    assert result.total_pages == 3
    assert result.empty_pages == [2]
    assert result.pages[0].page_number == 1
    assert "1. Leave Policy Overview" in result.pages[0].headings
    assert len(result.pages[0].paragraphs) >= 1
    assert result.pages[1].is_empty is True
    assert result.pages[1].paragraphs == []
    assert result.pages[2].page_number == 3
    assert "2. Remote Work Eligibility" in result.pages[2].headings


def test_scanned_pdf_raises_clear_ocr_required_error(tmp_path: Path) -> None:
    """Image-only PDFs raise ScannedPDFError instructing that OCR is required."""
    scanned_path = _create_scanned_image_only_pdf(tmp_path / "scanned.pdf")
    extractor = PDFExtractorService(Settings())

    with pytest.raises(ScannedPDFError) as exc_info:
        extractor.extract_document(scanned_path, document_id="doc-scanned")

    assert exc_info.value.error_code == "OCR_REQUIRED"
    assert "OCR" in exc_info.value.message


def test_malformed_and_empty_file_validation(tmp_path: Path) -> None:
    """Malformed PDF bytes and 0-byte PDFs raise ValidationDomainError."""
    extractor = PDFExtractorService(Settings())

    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"not-a-valid-pdf-stream")
    with pytest.raises(ValidationDomainError):
        extractor.extract_document(bad_pdf, document_id="doc-bad")

    zero_pdf = tmp_path / "zero.pdf"
    zero_pdf.write_bytes(b"")
    with pytest.raises(ValidationDomainError):
        extractor.extract_document(zero_pdf, document_id="doc-zero")

    wrong_ext = tmp_path / "policy.txt"
    wrong_ext.write_text("hello", encoding="utf-8")
    with pytest.raises(ValidationDomainError):
        extractor.validate_pdf(wrong_ext)
