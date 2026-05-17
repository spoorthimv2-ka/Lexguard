"""
Pydantic v2 request / response schemas for all ORM models.

Naming convention:
    - *Create  — request body for creation
    - *Update  — request body for partial updates
    - *Read    — response body returned to clients
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ──────────────────────────────────────────────────────────
# Organization schemas
# ──────────────────────────────────────────────────────────


class OrganizationCreate(BaseModel):
    """Schema for creating a new organization."""

    name: str = Field(..., min_length=1, max_length=255, description="Organization display name")
    slug: str = Field(..., min_length=1, max_length=255, description="URL-safe unique slug")
    logo_url: Optional[str] = Field(None, max_length=512, description="Optional logo URL")


class OrganizationUpdate(BaseModel):
    """Schema for partially updating an organization."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    slug: Optional[str] = Field(None, min_length=1, max_length=255)
    logo_url: Optional[str] = Field(None, max_length=512)
    is_active: Optional[bool] = None


class OrganizationRead(BaseModel):
    """Schema for returning an organization to clients."""

    id: uuid.UUID
    name: str
    slug: str
    logo_url: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ──────────────────────────────────────────────────────────
# User schemas
# ──────────────────────────────────────────────────────────


class UserCreate(BaseModel):
    """Schema for creating a new user record."""

    email: EmailStr = Field(..., description="User email address")
    full_name: str = Field(..., min_length=1, max_length=255, description="Full name")
    auth0_sub: str = Field(..., min_length=1, max_length=255, description="Auth0 subject identifier")
    role: str = Field("viewer", description="One of: owner, admin, editor, viewer")
    avatar_url: Optional[str] = Field(None, max_length=512)


class UserUpdate(BaseModel):
    """Schema for partially updating a user record."""

    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    role: Optional[str] = None
    is_active: Optional[bool] = None
    avatar_url: Optional[str] = Field(None, max_length=512)


class UserRead(BaseModel):
    """Schema for returning a user to clients."""

    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    full_name: str
    auth0_sub: str
    role: str
    is_active: bool
    avatar_url: Optional[str]
    last_login_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ──────────────────────────────────────────────────────────
# Document schemas
# ──────────────────────────────────────────────────────────


class DocumentCreate(BaseModel):
    """Schema for creating a new document."""

    title: str = Field(..., min_length=1, max_length=512, description="Document title")
    description: Optional[str] = Field(None, description="Optional description")
    content: Optional[str] = Field(None, description="Raw text content")
    file_url: Optional[str] = Field(None, max_length=1024, description="Storage URL")
    file_type: Optional[str] = Field(None, max_length=50, description="e.g. pdf, docx")
    file_size_bytes: Optional[int] = Field(None, ge=0, description="File size in bytes")
    language: str = Field("en", max_length=10, description="ISO 639-1 language code")


class DocumentUpdate(BaseModel):
    """Schema for partially updating a document."""

    title: Optional[str] = Field(None, min_length=1, max_length=512)
    description: Optional[str] = None
    content: Optional[str] = None
    file_url: Optional[str] = Field(None, max_length=1024)
    status: Optional[str] = None
    page_count: Optional[int] = Field(None, ge=0)
    language: Optional[str] = Field(None, max_length=10)


class DocumentRead(BaseModel):
    """Schema for returning a document to clients."""

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: Optional[str]
    content: Optional[str]
    file_url: Optional[str]
    file_type: Optional[str]
    file_size_bytes: Optional[int]
    status: str
    page_count: Optional[int]
    language: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentReadWithClauses(DocumentRead):
    """Document response that includes nested clauses."""

    clauses: List[ClauseRead] = []

    model_config = ConfigDict(from_attributes=True)


# ──────────────────────────────────────────────────────────
# Clause schemas
# ──────────────────────────────────────────────────────────


class ClauseCreate(BaseModel):
    """Schema for creating a new clause."""

    document_id: uuid.UUID = Field(..., description="Parent document UUID")
    title: str = Field(..., min_length=1, max_length=512, description="Clause heading")
    text: str = Field(..., min_length=1, description="Full clause text")
    clause_type: str = Field(..., min_length=1, max_length=100, description="e.g. indemnity, liability")
    risk_level: str = Field("low", description="One of: low, medium, high, critical")
    summary: Optional[str] = Field(None, description="AI-generated summary")
    suggestion: Optional[str] = Field(None, description="AI-generated rewrite suggestion")
    position: int = Field(0, ge=0, description="Ordinal position within the document")
    page_number: Optional[int] = Field(None, ge=1, description="Page number if applicable")


class ClauseUpdate(BaseModel):
    """Schema for partially updating a clause."""

    title: Optional[str] = Field(None, min_length=1, max_length=512)
    text: Optional[str] = Field(None, min_length=1)
    clause_type: Optional[str] = Field(None, min_length=1, max_length=100)
    risk_level: Optional[str] = None
    summary: Optional[str] = None
    suggestion: Optional[str] = None
    position: Optional[int] = Field(None, ge=0)
    page_number: Optional[int] = Field(None, ge=1)


class ClauseRead(BaseModel):
    """Schema for returning a clause to clients."""

    id: uuid.UUID
    org_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    text: str
    clause_type: str
    risk_level: str
    summary: Optional[str]
    suggestion: Optional[str]
    position: int
    page_number: Optional[int]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── forward-ref resolution ──────────────────────────────
DocumentReadWithClauses.model_rebuild()
