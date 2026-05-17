"""
Organization CRUD router.

All queries are scoped to the authenticated user's org_id.
"""

from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user, require_roles
from app.core.security import check_rate_limit
from app.db.base import get_db
from app.db.models import Organization, User
from app.db.schemas import OrganizationCreate, OrganizationRead, OrganizationUpdate

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/me", response_model=OrganizationRead)
async def get_my_organization(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    """Return the current user's organization.

    Scoped: only returns the org matching current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Organization).where(Organization.id == current_user.org_id)
    )
    org = result.scalars().first()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )
    return org


@router.put("/me", response_model=OrganizationRead)
async def update_my_organization(
    payload: OrganizationUpdate,
    current_user: User = Depends(require_roles("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    """Update the current user's organization.

    Restricted to owner and admin roles.
    Scoped: only modifies the org matching current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(Organization).where(Organization.id == current_user.org_id)
    )
    org = result.scalars().first()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(org, field, value)

    db.add(org)
    await db.flush()
    await db.refresh(org)
    return org
