"""PDF extraction service powered by PyMuPDF with heading, paragraph, and OCR checks."""

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf

from app.core.config import Settings, get_settings
from app.core.exceptions import ScannedPDFError, ValidationDomainError
from app.core.logging import get_logger
from app.models.document import (
    DocumentExtractionResult,
    ExtractedPage,
    ExtractedParagraph,
)
from app.utils.file_utils import validate_pdf_extension
from app.utils.text_utils import clean_block_lines, normalize_whitespace

logger = get_logger("pdf_extractor")

_FOOTER_PAGE_RE = re.compile(r"^(?:page\s*)?\d+(?:\s*of\s*\d+)?$", re.IGNORECASE)
_TEXT_DICT_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
_NUMBERED_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z][\w\s,&\-–/():]+|"
    r"Part\s+\d+\s*:.*|"
    r"Appendix\s+[A-Z]\s*:?.*|"
    r"Section\s+\d+(?:\.\d+)*.*|"
    r"Executive Summary|"
    r"Table of Contents|"
    r"Update Schedule and Versions)$"
)


class PDFExtractorService:
    """Extracts page-indexed text, section headings, and paragraphs from policy PDFs."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def validate_pdf(self, pdf_path: Path, filename: Optional[str] = None) -> int:
        """Validate file existence, extension, non-emptiness, and max upload size."""
        display_name = filename or pdf_path.name
        if not pdf_path.exists() or not pdf_path.is_file():
            raise ValidationDomainError(
                f"PDF file '{display_name}' does not exist on disk.",
                details={"filename": display_name},
            )
        if not validate_pdf_extension(display_name):
            raise ValidationDomainError(
                "Only .pdf files are accepted for policy ingestion.",
                details={"filename": display_name},
            )
        size_bytes = pdf_path.stat().st_size
        if size_bytes == 0:
            raise ValidationDomainError(
                f"Uploaded PDF '{display_name}' is empty (0 bytes).",
                details={"filename": display_name, "file_size_bytes": 0},
            )
        max_bytes = self.settings.max_upload_size_mb * 1024 * 1024
        if size_bytes > max_bytes:
            raise ValidationDomainError(
                f"PDF '{display_name}' exceeds the maximum allowed size of "
                f"{self.settings.max_upload_size_mb} MB.",
                details={
                    "filename": display_name,
                    "file_size_bytes": size_bytes,
                    "max_bytes": max_bytes,
                },
            )
        return size_bytes

    def extract_document(
        self,
        pdf_path: Path,
        document_id: str,
        document_name: Optional[str] = None,
    ) -> DocumentExtractionResult:
        """Extract structured pages, headings, and paragraphs from a policy PDF."""
        resolved_name = document_name or pdf_path.name
        self.validate_pdf(pdf_path, resolved_name)

        try:
            doc = pymupdf.open(str(pdf_path))
        except Exception as exc:
            raise ValidationDomainError(
                f"Malformed or unreadable PDF file '{resolved_name}': {exc}",
                details={"filename": resolved_name},
            ) from exc

        try:
            if doc.needs_pass:
                raise ValidationDomainError(
                    f"PDF '{resolved_name}' is password-protected and cannot be read.",
                    details={"filename": resolved_name},
                )
            total_pages = len(doc)
            if total_pages == 0:
                raise ValidationDomainError(
                    f"PDF '{resolved_name}' contains 0 pages.",
                    details={"filename": resolved_name},
                )

            toc_by_page = self._build_toc_map(doc)
            body_font_size = self._estimate_body_font_size(doc)
            doc_title = (doc.metadata or {}).get("title") or None
            if doc_title:
                doc_title = doc_title.strip() or None

            pages: List[ExtractedPage] = []
            empty_pages: List[int] = []
            active_heading = "Document Start"
            total_alnum_chars = 0
            total_images = 0

            for page_idx in range(total_pages):
                page_number = page_idx + 1
                page = doc[page_idx]
                image_count = len(page.get_images(full=True))
                total_images += image_count

                extracted_page, active_heading = self._extract_single_page(
                    page=page,
                    document_id=document_id,
                    document_name=resolved_name,
                    page_number=page_number,
                    body_font_size=body_font_size,
                    toc_titles=toc_by_page.get(page_number, []),
                    active_heading=active_heading,
                    image_count=image_count,
                )
                total_alnum_chars += extracted_page.char_count
                if extracted_page.is_empty:
                    empty_pages.append(page_number)
                pages.append(extracted_page)

            avg_chars_per_page = total_alnum_chars / max(1, total_pages)
            is_scanned = total_alnum_chars < 30 or (
                total_images >= total_pages and avg_chars_per_page < 25
            )
            if is_scanned:
                raise ScannedPDFError(filename=resolved_name, total_pages=total_pages)

            logger.info(
                "Extracted %s: %d pages (%d empty pages, body font %.1fpt)",
                resolved_name,
                total_pages,
                len(empty_pages),
                body_font_size,
            )

            return DocumentExtractionResult(
                document_id=document_id,
                document_name=resolved_name,
                title=doc_title,
                total_pages=total_pages,
                empty_pages=empty_pages,
                is_scanned=False,
                pages=pages,
            )
        finally:
            doc.close()
            pymupdf.TOOLS.store_shrink(100)

    def extract_pages(self, pdf_path: Path, document_id: str) -> List[ExtractedPage]:
        """Extract ordered ExtractedPage objects from a PDF file."""
        return self.extract_document(pdf_path=pdf_path, document_id=document_id).pages

    @staticmethod
    def _build_toc_map(doc: pymupdf.Document) -> Dict[int, List[str]]:
        """Map 1-indexed page numbers to embedded PDF Table-of-Contents titles."""
        toc_map: Dict[int, List[str]] = defaultdict(list)
        try:
            toc = doc.get_toc()
        except Exception:
            return toc_map
        for entry in toc:
            if len(entry) >= 3 and isinstance(entry[2], int) and entry[2] >= 1:
                title = normalize_whitespace(str(entry[1]))
                if title:
                    toc_map[entry[2]].append(title)
        return toc_map

    @staticmethod
    def _estimate_body_font_size(doc: pymupdf.Document) -> float:
        """Determine the modal body font size across the document."""
        size_weights: Counter[float] = Counter()
        sample_pages = min(len(doc), 15)
        for idx in range(sample_pages):
            page_dict = doc[idx].get_text("dict", flags=_TEXT_DICT_FLAGS)
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if len(text) >= 15:
                            size = round(float(span.get("size", 11.0)), 1)
                            size_weights[size] += len(text)
        if not size_weights:
            return 11.0
        return size_weights.most_common(1)[0][0]

    def _extract_single_page(
        self,
        page: pymupdf.Page,
        document_id: str,
        document_name: str,
        page_number: int,
        body_font_size: float,
        toc_titles: List[str],
        active_heading: str,
        image_count: int,
    ) -> Tuple[ExtractedPage, str]:
        """Extract headings and paragraphs for a single PDF page."""
        page_height = float(page.rect.height or 792.0)
        page_dict = page.get_text("dict", flags=_TEXT_DICT_FLAGS, sort=True)
        blocks = page_dict.get("blocks", [])

        page_headings: List[str] = []
        paragraphs: List[ExtractedParagraph] = []
        raw_parts: List[str] = []
        para_counter = 0

        for block in blocks:
            if block.get("type") != 0:
                continue

            bbox = block.get("bbox", (0.0, 0.0, 0.0, 0.0))
            y0, y1 = float(bbox[1]), float(bbox[3])

            lines_text: List[str] = []
            span_sizes: List[float] = []
            bold_chars = 0
            total_span_chars = 0

            for line in block.get("lines", []):
                line_pieces: List[str] = []
                for span in line.get("spans", []):
                    txt = span.get("text", "")
                    if not txt.strip():
                        continue
                    line_pieces.append(txt.strip())
                    span_len = len(txt.strip())
                    total_span_chars += span_len
                    span_sizes.append(float(span.get("size", body_font_size)))
                    if int(span.get("flags", 0)) & 16:
                        bold_chars += span_len
                if line_pieces:
                    lines_text.append(" ".join(line_pieces))

            block_text = clean_block_lines(lines_text)
            if not block_text:
                continue

            # Ignore running page headers/footers in top/bottom margins
            if self._is_running_header_or_footer(block_text, y0, y1, page_height):
                continue

            avg_size = sum(span_sizes) / len(span_sizes) if span_sizes else body_font_size
            bold_ratio = bold_chars / max(1, total_span_chars)

            if self._is_heading_block(
                text=block_text,
                avg_size=avg_size,
                body_font_size=body_font_size,
                bold_ratio=bold_ratio,
                toc_titles=toc_titles,
            ):
                active_heading = block_text
                page_headings.append(block_text)
                raw_parts.append(block_text)
                continue

            # If a TOC entry matches the start of a section on this page and no explicit
            # heading block was matched yet, keep active heading synchronized.
            para_counter += 1
            paragraphs.append(
                ExtractedParagraph(
                    paragraph_number=para_counter,
                    section_heading=active_heading,
                    text=block_text,
                    is_heading=False,
                )
            )
            raw_parts.append(block_text)

        raw_text = "\n\n".join(raw_parts).strip()
        alnum_count = sum(1 for ch in raw_text if ch.isalnum())
        is_empty = alnum_count == 0 or (len(paragraphs) == 0 and len(page_headings) == 0)

        primary_heading = page_headings[0] if page_headings else active_heading
        extracted_page = ExtractedPage(
            document_id=document_id,
            document_name=document_name,
            page_number=page_number,
            section_heading=primary_heading,
            headings=page_headings,
            paragraphs=paragraphs,
            raw_text=raw_text,
            is_empty=is_empty,
            image_count=image_count,
            char_count=alnum_count,
        )
        return extracted_page, active_heading

    @staticmethod
    def _is_running_header_or_footer(
        text: str, y0: float, y1: float, page_height: float
    ) -> bool:
        """Identify repetitive top/bottom page headers and page number footers."""
        if y0 > page_height - 55 and _FOOTER_PAGE_RE.match(text):
            return True
        if y1 < 55 and len(text) <= 60 and not _NUMBERED_HEADING_RE.match(text):
            # Likely a running header banner such as document ID/title
            return True
        return False

    @staticmethod
    def _is_heading_block(
        text: str,
        avg_size: float,
        body_font_size: float,
        bold_ratio: float,
        toc_titles: List[str],
    ) -> bool:
        """Classify whether a text block represents a section heading or subheading."""
        word_count = len(text.split())
        if len(text) > 160 or word_count > 20:
            return False

        # Never treat bullet items, URLs, or repetitive table column headers as headings
        lowered = text.lower()
        if text.startswith(("•", "-", "*")):
            return False
        if "http://" in lowered or "https://" in lowered or "doi.org" in lowered:
            return False
        if lowered in {"categories subcategories", "categories", "subcategories"}:
            return False

        # Exact or near-exact TOC match on this page
        for title in toc_titles:
            if title.lower() in lowered and word_count <= 14:
                return True

        # Significantly larger font than document body text
        if avg_size >= body_font_size + 1.0 and not text.endswith("."):
            return True

        # Predominantly bold block without trailing sentence period
        if bold_ratio >= 0.85 and not text.endswith(".") and word_count <= 14:
            return True

        # Numbered or standard policy heading pattern
        if _NUMBERED_HEADING_RE.match(text) and word_count <= 14 and not text.endswith("."):
            return True

        return False
