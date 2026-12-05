"""Text sanitization, tokenization estimation, and sentence segmentation helpers."""

import re
from typing import List

_SENTENCE_ABBREVIATIONS = (
    "e.g.",
    "i.e.",
    "et al.",
    "vs.",
    "fig.",
    "sec.",
    "no.",
    "p.l.",
    "u.s.",
    "inc.",
    "ltd.",
    "dr.",
    "mr.",
    "ms.",
    "mrs.",
    "prof.",
)


def normalize_whitespace(text: str) -> str:
    """Collapse excessive whitespace while preserving single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def clean_block_lines(lines: List[str]) -> str:
    """Join PyMuPDF block lines while repairing end-of-line word hyphenation."""
    if not lines:
        return ""
    merged = ""
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if not merged:
            merged = line
            continue
        if merged.endswith("-") and len(merged) >= 2 and merged[-2].isalpha() and line[0].islower():
            # Repair line-break hyphenation without dropping deliberate compound hyphens like "non-sector"
            # Wait: check single-word fragments vs known prefixes; keep hyphen only for clear prefixes.
            prefix_match = re.search(r"([A-Za-z]+)-$", merged)
            prefix = prefix_match.group(1).lower() if prefix_match else ""
            if prefix in {
                "non",
                "pre",
                "post",
                "sub",
                "anti",
                "self",
                "co",
                "re",
                "multi",
                "cross",
                "inter",
                "human",
                "third",
                "real",
                "low",
                "high",
                "short",
                "long",
                "mid",
                "end",
                "well",
                "use",
                "privacy",
                "risk",
                "decision",
                "context",
                "socio",
                "all",
                "two",
                "one",
            }:
                merged = f"{merged}{line}"
            else:
                merged = f"{merged[:-1]}{line}"
        else:
            merged = f"{merged} {line}"
    return normalize_whitespace(merged)


def estimate_tokens(text: str) -> int:
    """Estimate subword token count from word count (~1.33 tokens per English word)."""
    words = text.split()
    if not words:
        return 0
    return max(1, round(len(words) * 1.33))


def split_sentences(text: str) -> List[str]:
    """Split policy prose into sentences without breaking decimals or abbreviations."""
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return []

    # Temporarily mask protected abbreviations and decimal numbers (e.g., 1.2.3, 1.0)
    protected = cleaned
    placeholders: dict[str, str] = {}

    def _mask(pattern: re.Pattern[str], source: str, prefix: str) -> str:
        idx = 0

        def _repl(match: re.Match[str]) -> str:
            nonlocal idx
            token = f"__{prefix}_{idx}__"
            placeholders[token] = match.group(0)
            idx += 1
            return token

        return pattern.sub(_repl, source)

    # Protect decimal/section numbers like 1.0, 1.2.3, 2.5
    protected = _mask(re.compile(r"\b\d+(?:\.\d+)+\b"), protected, "NUM")
    # Protect common abbreviations case-insensitively
    abbr_pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(a[:-1]) for a in _SENTENCE_ABBREVIATIONS) + r")\.",
        re.IGNORECASE,
    )
    protected = _mask(abbr_pattern, protected, "ABBR")

    # Split on sentence-ending punctuation followed by whitespace and uppercase/quote/digit
    raw_parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“(\[])', protected)

    sentences: List[str] = []
    for part in raw_parts:
        restored = part
        for token, original in placeholders.items():
            restored = restored.replace(token, original)
        restored = restored.strip()
        if restored:
            sentences.append(restored)
    return sentences


def truncate_preview(text: str, max_chars: int = 240) -> str:
    """Return a clean truncated snippet for logging or UI previews."""
    cleaned = normalize_whitespace(text)
    if len(cleaned) <= max_chars:
        return cleaned
    return f"{cleaned[: max_chars - 3].rstrip()}..."
