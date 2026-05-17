"""
SQLAlchemy ORM models for the LexGuard application.

Tables:
    - organizations — multi-tenant organization records
    - users — auth-linked user accounts scoped to an organization
    - documents — uploaded legal documents scoped to an organization
    - clauses — extracted clauses within a document, scoped to an organization
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base


# ──────────────────────────────────────────────────────────
# Enums
# ──────────────────────────────────────────────────────────


class UserRole(str, enum.Enum):
    """Roles assignable to a user within an organization."""

    OWNER = "owner"
    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"


class DocumentStatus(str, enum.Enum):
    """Lifecycle status of a document."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    ANALYZED = "analyzed"
    COMPLETED = "completed"
    FAILED = "failed"
    ARCHIVED = "archived"


class RiskLevel(str, enum.Enum):
    """Risk classification for a clause."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ──────────────────────────────────────────────────────────
# Organization
# ──────────────────────────────────────────────────────────


class Organization(Base):
    """Multi-tenant organization.

    Every resource in the system is scoped to exactly one organization
    to guarantee data isolation between tenants.
    """

    __tablename__ = "organizations"

    id: uuid.UUID = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    name: str = Column(String(255), nullable=False)
    slug: str = Column(String(255), nullable=False, unique=True, index=True)
    logo_url: str | None = Column(String(512), nullable=True)
    is_active: bool = Column(Boolean, default=True, nullable=False)
    created_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # ── relationships ──
    users = relationship(
        "User",
        back_populates="organization",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    documents = relationship(
        "Document",
        back_populates="organization",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    clauses = relationship(
        "Clause",
        back_populates="organization",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Organization id={self.id} slug={self.slug!r}>"


# ──────────────────────────────────────────────────────────
# User
# ──────────────────────────────────────────────────────────


class User(Base):
    """Application user scoped to an organization.

    Always scoped to a single organization.
    """

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("auth0_sub", name="uq_users_auth0_sub"),
    )

    id: uuid.UUID = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    org_id: uuid.UUID = Column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    email: str = Column(String(320), nullable=False, index=True)
    full_name: str = Column(String(255), nullable=False)
    auth0_sub: str = Column(String(255), nullable=False, unique=True)
    password_hash: str | None = Column(String(255), nullable=True)
    role: UserRole = Column(
        Enum(UserRole, name="user_role", create_constraint=True),
        nullable=False,
        default=UserRole.VIEWER,
    )
    is_active: bool = Column(Boolean, default=True, nullable=False)
    avatar_url: str | None = Column(String(512), nullable=True)
    last_login_at: datetime | None = Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # ── relationships ──
    organization = relationship("Organization", back_populates="users")
    documents = relationship(
        "Document",
        back_populates="author",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"


# ──────────────────────────────────────────────────────────
# Document
# ──────────────────────────────────────────────────────────


class Document(Base):
    """Legal document uploaded for clause analysis.

    Always scoped to an organization and linked to the uploading user.
    """

    __tablename__ = "documents"

    id: uuid.UUID = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    org_id: uuid.UUID = Column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: uuid.UUID = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: str = Column(String(512), nullable=False)
    description: str | None = Column(Text, nullable=True)
    content: str | None = Column(Text, nullable=True)
    file_url: str | None = Column(String(1024), nullable=True)
    file_type: str | None = Column(String(50), nullable=True)
    file_size_bytes: int | None = Column(Integer, nullable=True)
    status: DocumentStatus = Column(
        Enum(DocumentStatus, name="document_status", create_constraint=True),
        nullable=False,
        default=DocumentStatus.PENDING,
    )
    page_count: int | None = Column(Integer, nullable=True)
    language: str = Column(String(10), nullable=False, default="en")
    overall_risk_score: float | None = Column(Float, nullable=True)
    created_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # ── relationships ──
    organization = relationship("Organization", back_populates="documents")
    author = relationship("User", back_populates="documents")
    clauses = relationship(
        "Clause",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Document id={self.id} title={self.title!r}>"


# ──────────────────────────────────────────────────────────
# Clause
# ──────────────────────────────────────────────────────────


class Clause(Base):
    """Individual clause extracted from a document.

    Carries risk classification and positional metadata.
    Always scoped to an organization.
    """

    __tablename__ = "clauses"

    id: uuid.UUID = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    org_id: uuid.UUID = Column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: uuid.UUID = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: str = Column(String(512), nullable=False)
    text: str = Column(Text, nullable=False)
    clause_type: str = Column(String(100), nullable=False)
    risk_level: RiskLevel = Column(
        Enum(RiskLevel, name="risk_level", create_constraint=True),
        nullable=False,
        default=RiskLevel.LOW,
    )
    risk_score: int = Column(Integer, nullable=False, default=0)
    risk_rationale: str | None = Column(Text, nullable=True)
    summary: str | None = Column(Text, nullable=True)
    suggestion: str | None = Column(Text, nullable=True)
    position: int = Column(Integer, nullable=False, default=0)
    page_number: int | None = Column(Integer, nullable=True)
    created_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # ── relationships ──
    organization = relationship("Organization", back_populates="clauses")
    document = relationship("Document", back_populates="clauses")

    def __repr__(self) -> str:
        return f"<Clause id={self.id} type={self.clause_type!r}>"
