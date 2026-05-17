"""FastAPI dependencies for JWT authentication and role checks."""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt_auth import extract_bearer_token, verify_token
from app.db.base import AsyncSessionLocal
from app.db.models import User


async def _get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a raw async session for auth dependency use."""
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(_get_session),
) -> User:
    """Decode the JWT, load the active user by id, and enforce org matching."""
    payload = verify_token(extract_bearer_token(request))

    try:
        user_id = uuid.UUID(str(payload["user_id"]))
        org_id = uuid.UUID(str(payload["org_id"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user_id or org_id claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalars().first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.org_id != org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization mismatch.",
        )
    return user


def require_roles(*allowed_roles: str):
    """Factory returning a dependency that enforces role-based access."""

    async def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        if role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role}' not authorised.",
            )
        return current_user

    return _role_checker
