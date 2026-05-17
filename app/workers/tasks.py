"""Celery tasks for document processing."""

from __future__ import annotations

import io
import logging
import traceback
from typing import Any, Dict, List

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.core.storage import download_file
from app.db.models import Document, DocumentStatus
from app.workers.celery_app import celery_app
from app.workers.ocr import extract_text_from_image_bytes, extract_text_from_pdf_bytes, needs_ocr
from app.workers.parser import chunk_text

logger = logging.getLogger(__name__)
settings = get_settings()

sync_engine = create_engine(settings.sync_database_url, pool_pre_ping=True)
SyncSessionLocal = sessionmaker(bind=sync_engine, expire_on_commit=False)


def _update_document_status(
    document_id: str,
    status: DocumentStatus,
    content: str | None = None,
    page_count: int | None = None,
) -> None:
    """Update document status and optional extraction metadata."""
    with SyncSessionLocal() as session:
        doc = session.query(Document).filter(Document.id == document_id).first()
        if doc is None:
            logger.error("Document %s not found in database", document_id)
            return
        doc.status = status
        if content is not None:
            doc.content = content
        if page_count is not None:
            doc.page_count = page_count
        session.commit()


def _extract_text_pdf(file_content: bytes) -> str:
    import pdfplumber

    text_pages = []
    with pdfplumber.open(io.BytesIO(file_content)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_pages.append(page_text)
    return "\n\n".join(text_pages)


def _extract_text_docx(file_content: bytes) -> str:
    from docx import Document as DocxDocument

    doc = DocxDocument(io.BytesIO(file_content))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def _extract_text_txt(file_content: bytes) -> str:
    try:
        return file_content.decode("utf-8")
    except UnicodeDecodeError:
        return file_content.decode("latin-1")


def _page_count(file_type: str, file_content: bytes) -> int | None:
    if file_type != "pdf":
        return None
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(file_content)) as pdf:
            return len(pdf.pages)
    except Exception:
        return None


@celery_app.task(
    name="app.workers.tasks.process_document",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
)
def process_document(self, document_id: str, **kwargs: Any) -> Dict[str, Any]:
    """Extract text from local storage, chunk it, and queue inference."""
    storage_key = kwargs.get("storage_key", "")
    file_type = kwargs.get("file_type", "")
    org_id = kwargs.get("org_id", "")

    logger.info("Processing document %s type=%s org=%s key=%s", document_id, file_type, org_id, storage_key)

    try:
        file_content = download_file(storage_key)

        if needs_ocr(file_type, file_content):
            if file_type in ("png", "jpeg", "jpg"):
                extracted_text = extract_text_from_image_bytes(file_content, suffix=f".{file_type}")
            elif file_type == "pdf":
                extracted_text = extract_text_from_pdf_bytes(file_content)
            else:
                extracted_text = _extract_text_txt(file_content)
        elif file_type == "pdf":
            extracted_text = _extract_text_pdf(file_content)
        elif file_type == "docx":
            extracted_text = _extract_text_docx(file_content)
        else:
            extracted_text = _extract_text_txt(file_content)

        if not extracted_text.strip():
            _update_document_status(document_id, DocumentStatus.FAILED)
            return {"document_id": document_id, "status": "failed", "error": "No text extracted."}

        page_count = _page_count(file_type, file_content)
        _update_document_status(
            document_id,
            DocumentStatus.PROCESSING,
            content=extracted_text,
            page_count=page_count,
        )

        chunks = chunk_text(extracted_text)
        run_inference.delay(document_id=document_id, chunks=chunks, org_id=org_id)

        return {
            "document_id": document_id,
            "chunk_count": len(chunks),
            "text_length": len(extracted_text),
            "status": "processing",
        }
    except Exception as exc:
        logger.error("Failed to process document %s: %s\n%s", document_id, exc, traceback.format_exc())
        _update_document_status(document_id, DocumentStatus.FAILED)
        raise self.retry(exc=exc) if self.request.retries < self.max_retries else exc


from app.workers.inference import run_inference  # noqa: E402,F401


@celery_app.task(
    name="app.workers.tasks.run_inference",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    acks_late=True,
)
def run_inference_shim(
    self,
    document_id: str,
    chunks: List[Dict[str, Any]],
    **kwargs: Any,
) -> Dict[str, Any]:
    """Legacy task name shim for inference."""
    from app.workers.inference import run_inference as _real

    return _real.apply(args=[document_id], kwargs={"chunks": chunks, **kwargs}).get()
