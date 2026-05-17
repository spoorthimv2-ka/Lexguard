"""Public local auth endpoints for register and login."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt_auth import create_access_token
from app.db.base import get_db
from app.db.models import Organization, User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    org_name: str = Field(..., min_length=1, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class AuthUser(BaseModel):
    id: str
    email: str
    role: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUser


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or f"org-{uuid.uuid4().hex[:8]}"


def _token_for_user(user: User) -> str:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    return create_access_token({
        "user_id": str(user.id),
        "org_id": str(user.org_id),
        "role": role,
    })


def _response_for_user(user: User) -> AuthResponse:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    return AuthResponse(
        access_token=_token_for_user(user),
        user=AuthUser(id=str(user.id), email=user.email, role=role),
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    """Create a new organization and owner user, then return a JWT."""
    existing_user = await db.execute(select(User).where(User.email == payload.email))
    if existing_user.scalars().first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    base_slug = _slugify(payload.org_name)
    slug = base_slug
    suffix = 1
    while True:
        existing_org = await db.execute(select(Organization).where(Organization.slug == slug))
        if existing_org.scalars().first() is None:
            break
        suffix += 1
        slug = f"{base_slug}-{suffix}"

    org = Organization(name=payload.org_name, slug=slug)
    db.add(org)
    await db.flush()

    user_id = uuid.uuid4()
    user = User(
        id=user_id,
        org_id=org.id,
        email=payload.email,
        full_name=payload.email.split("@", 1)[0],
        auth0_sub=f"local|{user_id}",
        password_hash=pwd_context.hash(payload.password),
        role=UserRole.OWNER,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return _response_for_user(user)


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    """Verify email and password, then return a JWT."""
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalars().first()
    if (
        user is None
        or not user.password_hash
        or not pwd_context.verify(payload.password, user.password_hash)
        or not user.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return _response_for_user(user)
