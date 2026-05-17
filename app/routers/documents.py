"""
Document CRUD router.

Every query includes WHERE org_id = current_user.org_id.
"""

from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.deps import get_current_user
from app.core.security import check_rate_limit
from app.db.base import get_db
from app.db.models import Document, User
from app.db.schemas import (
    DocumentCreate,
    DocumentRead,
    DocumentReadWithClauses,
    DocumentUpdate,
)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("/", response_model=List[DocumentRead])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    """List all documents in the current user's organization.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Document).where(Document.org_id == current_user.org_id)
    )
    return list(result.scalars().all())


@router.get("/{document_id}", response_model=DocumentReadWithClauses)
async def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    """Retrieve a single document by ID, including its clauses.

    Scoped: WHERE org_id = current_user.org_id.
    Eagerly loads related clauses via selectinload.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Document)
        .options(selectinload(Document.clauses))
        .where(
            Document.id == document_id,
            Document.org_id == current_user.org_id,
        )
    )
    doc = result.scalars().first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


@router.post("/", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def create_document(
    payload: DocumentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    """Create a new document within the current organization.

    org_id and user_id are set from the authenticated user.
    """
    await check_rate_limit(None, str(current_user.id))
    doc = Document(
        org_id=current_user.org_id,
        user_id=current_user.id,
        title=payload.title,
        description=payload.description,
        content=payload.content,
        file_url=payload.file_url,
        file_type=payload.file_type,
        file_size_bytes=payload.file_size_bytes,
        language=payload.language,
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)
    return doc


@router.patch("/{document_id}", response_model=DocumentRead)
async def update_document(
    document_id: uuid.UUID,
    payload: DocumentUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    """Partially update a document.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.org_id == current_user.org_id,
        )
    )
    doc = result.scalars().first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(doc, field, value)

    db.add(doc)
    await db.flush()
    await db.refresh(doc)
    return doc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a document and its cascaded clauses.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.org_id == current_user.org_id,
        )
    )
    doc = result.scalars().first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    await db.delete(doc)
    await db.flush()
