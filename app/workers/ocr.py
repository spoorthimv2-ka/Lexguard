"""
Gemini Vision OCR helpers via the new google-genai SDK.

Entry points:
    extract_text_from_image(file_path)       — single image file
    extract_text_from_image_bytes(bytes)     — image from bytes
    extract_text_from_pdf(file_path)         — PDF via page-by-page OCR
    extract_text_from_pdf_bytes(bytes)       — PDF from bytes
    needs_ocr(file_type, file_content)       — heuristic: should we OCR?
"""

from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path
from typing import Optional

import PIL.Image
from google import genai
from google.genai import types

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

OCR_PROMPT = (
    "Extract all text from this document image. Return only the raw text, "
    "preserving structure, headings, and paragraphs. No commentary."
)


def _get_client() -> genai.Client:
    """Return a configured Google GenAI client."""
    return genai.Client(api_key=settings.GOOGLE_AI_STUDIO_API_KEY)


def extract_text_from_image(file_path: str) -> str:
    """Run Gemini Vision OCR on a single image file.

    Args:
        file_path: Absolute or relative path to a PNG/JPEG image.

    Returns:
        Extracted text as a plain string, stripped of leading/trailing whitespace.
    """
    client = _get_client()
    image = PIL.Image.open(file_path)
    response = client.models.generate_content(
        model=settings.GEMINI_VISION_MODEL,
        contents=[OCR_PROMPT, image],
    )
    return (response.text or "").strip()


def extract_text_from_image_bytes(image_bytes: bytes, suffix: str = ".png") -> str:
    """Write image bytes to a temp file, OCR it, then delete the temp file.

    Args:
        image_bytes: Raw image data.
        suffix:      File extension hint (e.g. '.jpg', '.png').

    Returns:
        Extracted text string.
    """
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = tmp.name
    try:
        return extract_text_from_image(tmp_path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def extract_text_from_pdf(file_path: str) -> str:
    """Convert each PDF page to a PNG and OCR with Gemini Vision.

    Args:
        file_path: Path to the PDF file.

    Returns:
        Full document text with pages separated by double newlines.
    """
    from pdf2image import convert_from_path  # lazy import — optional dep

    texts: list[str] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        pages = convert_from_path(file_path, output_folder=tmp_dir, fmt="png")
        for idx, page in enumerate(pages, start=1):
            page_path = Path(tmp_dir) / f"page-{idx}.png"
            page.save(page_path, "PNG")
            try:
                text = extract_text_from_image(str(page_path))
                if text:
                    texts.append(text)
            except Exception as exc:
                logger.warning("OCR failed on page %d of %s: %s", idx, file_path, exc)
    return "\n\n".join(texts)


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Write PDF bytes to a temp file and OCR each page.

    Args:
        pdf_bytes: Raw PDF data.

    Returns:
        Full document text.
    """
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf_bytes)
        tmp_path = tmp.name
    try:
        return extract_text_from_pdf(tmp_path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def needs_ocr(file_type: str, file_content: Optional[bytes] = None) -> bool:
    """Determine whether a file requires Gemini OCR.

    Images always require OCR. PDFs require OCR only when no text layer
    is found in the first three pages.

    Args:
        file_type:    Lowercase extension without dot: 'pdf', 'png', 'jpeg', etc.
        file_content: Raw file bytes (used for PDF text-extraction check).

    Returns:
        True if Gemini Vision OCR should be applied.
    """
    if file_type in ("png", "jpeg", "jpg", "tiff", "bmp", "webp"):
        return True
    if file_type == "pdf" and file_content:
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(file_content)) as pdf:
                for page in pdf.pages[:3]:
                    text = page.extract_text()
                    if text and text.strip():
                        return False  # has a text layer — no OCR needed
            return True  # no text found in first 3 pages → OCR
        except Exception:
            return True  # if pdfplumber fails, fall back to OCR
    return False
