"""Filesystem helpers for managing policy PDFs and workspace directories."""

from pathlib import Path
from typing import List


def ensure_directory(path: Path) -> Path:
    """Create a directory (and parents) if it does not exist, returning the Path."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_pdf_files(directory: Path) -> List[Path]:
    """Return sorted PDF file paths found directly within a directory."""
    if not directory.exists() or not directory.is_dir():
        return []
    return sorted(
        [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"],
        key=lambda p: p.name.lower(),
    )


def validate_pdf_extension(filename: str) -> bool:
    """Return True if the filename has a .pdf extension."""
    return Path(filename).suffix.lower() == ".pdf"
