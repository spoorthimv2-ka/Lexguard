"""
Clause CRUD router.

Every query includes WHERE org_id = current_user.org_id.
"""

from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.core.security import check_rate_limit
from app.db.base import get_db
from app.db.models import Clause, Document, User
from app.db.schemas import ClauseCreate, ClauseRead, ClauseUpdate

router = APIRouter(prefix="/clauses", tags=["clauses"])


@router.get("/", response_model=List[ClauseRead])
async def list_clauses(
    document_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Clause]:
    """List clauses, optionally filtered by document_id.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    stmt = select(Clause).where(Clause.org_id == current_user.org_id)
    if document_id is not None:
        stmt = stmt.where(Clause.document_id == document_id)
    stmt = stmt.order_by(Clause.position)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/{clause_id}", response_model=ClauseRead)
async def get_clause(
    clause_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Clause:
    """Retrieve a single clause by ID.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Clause).where(
            Clause.id == clause_id,
            Clause.org_id == current_user.org_id,
        )
    )
    clause = result.scalars().first()
    if clause is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clause not found.",
        )
    return clause


@router.post("/", response_model=ClauseRead, status_code=status.HTTP_201_CREATED)
async def create_clause(
    payload: ClauseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Clause:
    """Create a new clause linked to a document.

    Validates that the parent document exists within the same org.
    org_id is set from current_user — never from the request body.
    """
    await check_rate_limit(None, str(current_user.id))

    doc_result = await db.execute(
        select(Document).where(
            Document.id == payload.document_id,
            Document.org_id == current_user.org_id,
        )
    )
    if doc_result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent document not found in your organization.",
        )

    clause = Clause(
        org_id=current_user.org_id,
        document_id=payload.document_id,
        title=payload.title,
        text=payload.text,
        clause_type=payload.clause_type,
        risk_level=payload.risk_level,
        summary=payload.summary,
        suggestion=payload.suggestion,
        position=payload.position,
        page_number=payload.page_number,
    )
    db.add(clause)
    await db.flush()
    await db.refresh(clause)
    return clause


@router.patch("/{clause_id}", response_model=ClauseRead)
async def update_clause(
    clause_id: uuid.UUID,
    payload: ClauseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Clause:
    """Partially update a clause.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Clause).where(
            Clause.id == clause_id,
            Clause.org_id == current_user.org_id,
        )
    )
    clause = result.scalars().first()
    if clause is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clause not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(clause, field, value)

    db.add(clause)
    await db.flush()
    await db.refresh(clause)
    return clause


@router.delete("/{clause_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_clause(
    clause_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a clause.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Clause).where(
            Clause.id == clause_id,
            Clause.org_id == current_user.org_id,
        )
    )
    clause = result.scalars().first()
    if clause is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clause not found.",
        )
    await db.delete(clause)
    await db.flush()
