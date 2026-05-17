"""
Structural text chunker for legal documents.

Splits raw extracted text into structural segments (headings,
paragraphs, list items) using regex heuristics. Each chunk
preserves sentence boundaries and carries character offsets.

Output format::

    [
        {
            "heading": "Section 4. Indemnification",
            "body": "The Contractor shall indemnify ...",
            "start_char": 1024,
            "end_char": 1580,
        },
        ...
    ]
"""

from __future__ import annotations

import re
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)

# ── Heading detection patterns ─────────────────────────────

HEADING_PATTERNS = [
    re.compile(
        r"^(?:ARTICLE|SECTION|CLAUSE|PART|CHAPTER|SCHEDULE|EXHIBIT|ANNEX|APPENDIX)"
        r"\s+[\dIVXivx]+[.:)\s]",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\d+(?:\.\d+)*[.:)\s]+\s*[A-Z]",
    ),
    re.compile(
        r"^[A-Z][A-Z\s]{4,}$",
    ),
    re.compile(
        r"^(?:[a-z]|[ivxlcdm]+)[.)]\s+",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\([a-z]\)\s+",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:\d+\.)\s+[A-Z][\w\s]+$",
    ),
]

SENTENCE_BOUNDARY = re.compile(
    r"(?<=[.!?])\s+(?=[A-Z\"\u2018\u201c(])",
)

LIST_ITEM_PATTERN = re.compile(
    r"^(?:[-\u2022\u25cf\u2013\u2014*]|\d+[.)]\s|\([a-z]\)\s|[a-z][.)]\s)",
    re.IGNORECASE,
)


def _is_heading(line: str) -> bool:
    """Determine if a line of text is a structural heading.

    Checks the line against all known heading patterns and
    also considers short uppercase lines as implicit headings.

    Args:
        line: A stripped line of text.

    Returns:
        True if the line matches a heading pattern.
    """
    if not line or len(line) > 200:
        return False

    for pattern in HEADING_PATTERNS:
        if pattern.match(line):
            return True

    stripped = line.rstrip(":. ")
    if (
        stripped.isupper()
        and 3 <= len(stripped) <= 100
        and " " in stripped
    ):
        return True

    return False


def _split_sentences(text: str) -> List[str]:
    """Split text into sentences while preserving boundaries.

    Uses a regex-based approach that splits on sentence-ending
    punctuation followed by whitespace and a capital letter.

    Args:
        text: The input text block.

    Returns:
        A list of sentence strings.
    """
    if not text.strip():
        return []
    sentences = SENTENCE_BOUNDARY.split(text)
    return [s.strip() for s in sentences if s.strip()]


def _ensure_sentence_boundary(body: str) -> str:
    """Trim body text to end at a sentence boundary.

    If the body doesn't end with sentence-ending punctuation,
    try to find the last sentence boundary and trim there.

    Args:
        body: The raw body text.

    Returns:
        Body text trimmed to the nearest sentence boundary.
    """
    body = body.strip()
    if not body:
        return body

    if body[-1] in ".!?":
        return body

    last_period = max(body.rfind(". "), body.rfind(".\n"), body.rfind("."))
    last_question = body.rfind("? ")
    last_exclaim = body.rfind("! ")

    best = max(last_period, last_question, last_exclaim)

    if best > len(body) * 0.3:
        return body[: best + 1].strip()

    return body


def chunk_text(raw_text: str) -> List[Dict[str, object]]:
    """Split raw text into structural chunks.

    Each chunk has a heading (or empty string if no heading detected),
    a body, and character offsets within the original text.

    The algorithm walks through lines, detecting headings and
    accumulating body text. When a new heading is found, the
    previous chunk is finalised.

    Args:
        raw_text: The full extracted text from a document.

    Returns:
        A list of chunk dicts with keys:
            - heading (str): Detected heading text
            - body (str): Body content under the heading
            - start_char (int): Start character offset
            - end_char (int): End character offset
    """
    if not raw_text or not raw_text.strip():
        logger.warning("chunk_text called with empty input")
        return []

    lines = raw_text.split("\n")
    chunks: List[Dict[str, object]] = []

    current_heading = ""
    current_body_lines: List[str] = []
    chunk_start = 0
    char_offset = 0

    for line_idx, line in enumerate(lines):
        stripped = line.strip()
        line_len = len(line) + 1  # +1 for the newline character

        if _is_heading(stripped) and stripped:
            if current_body_lines or current_heading:
                body_text = _ensure_sentence_boundary(
                    "\n".join(current_body_lines)
                )
                if body_text or current_heading:
                    chunks.append({
                        "heading": current_heading,
                        "body": body_text,
                        "start_char": chunk_start,
                        "end_char": char_offset - 1,
                    })

            current_heading = stripped
            current_body_lines = []
            chunk_start = char_offset

        elif stripped:
            current_body_lines.append(stripped)

        char_offset += line_len

    if current_body_lines or current_heading:
        body_text = _ensure_sentence_boundary(
            "\n".join(current_body_lines)
        )
        if body_text or current_heading:
            chunks.append({
                "heading": current_heading,
                "body": body_text,
                "start_char": chunk_start,
                "end_char": len(raw_text),
            })

    if not chunks and raw_text.strip():
        chunks.append({
            "heading": "",
            "body": _ensure_sentence_boundary(raw_text.strip()),
            "start_char": 0,
            "end_char": len(raw_text),
        })

    logger.info("Chunked document into %d segments", len(chunks))
    return chunks
