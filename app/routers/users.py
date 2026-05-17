"""
User CRUD router.

Every query includes WHERE org_id = current_user.org_id.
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
from app.db.models import User
from app.db.schemas import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/", response_model=List[UserRead])
async def list_users(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[User]:
    """List all users in the current user's organization.

    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(User).where(User.org_id == current_user.org_id)
    )
    return list(result.scalars().all())


@router.get("/me", response_model=UserRead)
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
) -> User:
    """Return the authenticated user's own profile."""
    return current_user


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Retrieve a single user by ID.

    Scoped: WHERE org_id = current_user.org_id.
    Returns 404 if user not found or belongs to another org.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.org_id == current_user.org_id,
        )
    )
    user = result.scalars().first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return user


@router.post("/", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_roles("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Create a new user within the current organization.

    Restricted to owner and admin roles.
    org_id is set from current_user — never from the request body.
    """
    await check_rate_limit(None, str(current_user.id))
    new_user = User(
        org_id=current_user.org_id,
        email=payload.email,
        full_name=payload.full_name,
        auth0_sub=payload.auth0_sub,
        role=payload.role,
        avatar_url=payload.avatar_url,
    )
    db.add(new_user)
    await db.flush()
    await db.refresh(new_user)
    return new_user


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    current_user: User = Depends(require_roles("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Partially update a user within the current organization.

    Restricted to owner and admin roles.
    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.org_id == current_user.org_id,
        )
    )
    user = result.scalars().first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    db.add(user)
    await db.flush()
    await db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    current_user: User = Depends(require_roles("owner")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a user from the current organization.

    Restricted to owner role only.
    Scoped: WHERE org_id = current_user.org_id.
    """
    await check_rate_limit(None, str(current_user.id))
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.org_id == current_user.org_id,
        )
    )
    user = result.scalars().first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    await db.delete(user)
    await db.flush()
