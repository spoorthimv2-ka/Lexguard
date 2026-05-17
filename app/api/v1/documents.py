"""Document upload and analysis API router."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.deps import get_current_user
from app.core.audit import audit
from app.core.queue import publish_message
from app.core.storage import get_file_url, upload_file
from app.db.base import get_db
from app.db.models import Document, DocumentStatus, User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "image/png",
    "image/jpeg",
}

EXTENSION_MAP = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
    "image/png": "png",
    "image/jpeg": "jpeg",
}

MAX_FILE_SIZE = 50 * 1024 * 1024


def _validate_file_type(content_type: str | None, filename: str | None) -> str:
    """Validate upload type, falling back to extension detection."""
    if content_type and content_type in ALLOWED_CONTENT_TYPES:
        return content_type

    if filename:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        detected = {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "txt": "text/plain",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
        }.get(ext)
        if detected:
            return detected

    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail=f"Unsupported file type '{content_type}'. Allowed: PDF, DOCX, TXT, PNG, JPEG.",
    )


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED, summary="Upload a document for analysis")
async def upload_document(
    file: UploadFile = File(..., description="PDF, DOCX, TXT, PNG, or JPEG file"),
    request: Request = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Store an uploaded document on local disk and queue processing."""
    validated_type = _validate_file_type(file.content_type, file.filename)
    file_content = await file.read()
    file_size = len(file_content)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size {file_size} bytes exceeds the 50 MB limit.",
        )
    if file_size == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    document_id = uuid.uuid4()
    org_id = str(current_user.org_id)
    safe_filename = Path(file.filename or f"upload.{EXTENSION_MAP.get(validated_type, 'bin')}").name

    try:
        storage_key = upload_file(file_content, org_id, str(document_id), safe_filename)
    except OSError as exc:
        logger.error("Local file storage failed for document %s: %s", document_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="File storage service unavailable. Please retry.",
        ) from exc

    doc = Document(
        id=document_id,
        org_id=current_user.org_id,
        user_id=current_user.id,
        title=safe_filename,
        file_url=get_file_url(storage_key),
        file_type=EXTENSION_MAP.get(validated_type, "unknown"),
        file_size_bytes=file_size,
        status=DocumentStatus.QUEUED,
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)

    try:
        await publish_message({
            "task": "process_document",
            "document_id": str(document_id),
            "org_id": org_id,
            "storage_key": storage_key,
            "file_type": EXTENSION_MAP.get(validated_type, "unknown"),
        })
    except ConnectionError as exc:
        logger.error("RabbitMQ publish failed for document %s: %s", document_id, exc)
        doc.status = DocumentStatus.FAILED
        db.add(doc)
        await db.flush()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Job queue unavailable. Document saved but not queued.",
        ) from exc

    ip = request.client.host if request and request.client else None
    audit(
        action="document.upload",
        resource_type="document",
        resource_id=str(document_id),
        org_id=current_user.org_id,
        user_id=current_user.id,
        detail=f"file={safe_filename} size={file_size} type={EXTENSION_MAP.get(validated_type, 'unknown')}",
        ip_address=ip,
    )

    return {
        "document_id": str(document_id),
        "status": "queued",
        "message": "Document uploaded successfully. Processing will begin shortly.",
        "file_name": safe_filename,
        "file_size_bytes": file_size,
    }


@router.get("/{document_id}/analysis", summary="Get full document analysis")
async def get_document_analysis(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Fetch a document and all extracted clauses, scoped to the user's org."""
    result = await db.execute(
        select(Document)
        .options(selectinload(Document.clauses))
        .where(Document.id == document_id, Document.org_id == current_user.org_id)
    )
    doc = result.scalars().first()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    clauses_data = [
        {
            "id": str(clause.id),
            "title": clause.title,
            "text": clause.text,
            "clause_type": clause.clause_type,
            "risk_level": clause.risk_level.value if hasattr(clause.risk_level, "value") else clause.risk_level,
            "risk_score": clause.risk_score,
            "risk_rationale": clause.risk_rationale,
            "summary": clause.summary,
            "suggestion": clause.suggestion,
            "position": clause.position,
            "page_number": clause.page_number,
            "created_at": clause.created_at.isoformat() if clause.created_at else None,
        }
        for clause in sorted(doc.clauses, key=lambda c: c.position)
    ]

    return {
        "document": {
            "id": str(doc.id),
            "org_id": str(doc.org_id),
            "user_id": str(doc.user_id),
            "title": doc.title,
            "description": doc.description,
            "file_url": doc.file_url,
            "file_type": doc.file_type,
            "file_size_bytes": doc.file_size_bytes,
            "status": doc.status.value if hasattr(doc.status, "value") else doc.status,
            "page_count": doc.page_count,
            "language": doc.language,
            "overall_risk_score": doc.overall_risk_score,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
        },
        "clauses": clauses_data,
        "total_clauses": len(clauses_data),
        "risk_summary": {
            "low": sum(1 for c in clauses_data if c["risk_level"] == "low"),
            "medium": sum(1 for c in clauses_data if c["risk_level"] == "medium"),
            "high": sum(1 for c in clauses_data if c["risk_level"] == "high"),
            "critical": sum(1 for c in clauses_data if c["risk_level"] == "critical"),
        },
    }
