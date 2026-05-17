"""
Audit log model + async writer.

Every mutating operation (upload, analysis, chat, admin action) writes
a record to the ``audit_logs`` table via this module. The write is
fire-and-forget to avoid blocking the request path.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Column, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import AsyncSessionLocal, Base

logger = logging.getLogger(__name__)


# ── ORM Model ─────────────────────────────────────────────

class AuditLog(Base):
    """Immutable audit trail record for every system action.

    Never updated or deleted — append-only by design.
    """

    __tablename__ = "audit_logs"

    id: uuid.UUID = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    org_id: Optional[uuid.UUID] = Column(UUID(as_uuid=True), nullable=True, index=True)
    user_id: Optional[uuid.UUID] = Column(UUID(as_uuid=True), nullable=True, index=True)
    action: str = Column(String(128), nullable=False, index=True)
    resource_type: str = Column(String(64), nullable=False)
    resource_id: Optional[str] = Column(String(256), nullable=True)
    detail: Optional[str] = Column(Text, nullable=True)
    ip_address: Optional[str] = Column(String(64), nullable=True)
    timestamp: datetime = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<AuditLog action={self.action!r} user={self.user_id}>"


# ── Writer ────────────────────────────────────────────────

async def _write_audit_log(
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    org_id: Optional[uuid.UUID] = None,
    user_id: Optional[uuid.UUID] = None,
    detail: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Persist a single audit log entry.

    Opens its own session to be safe for fire-and-forget invocation
    via ``asyncio.create_task``.

    Args:
        action: Short action identifier, e.g. "document.upload".
        resource_type: Entity type, e.g. "document", "clause", "org".
        resource_id: UUID or identifier of the affected resource.
        org_id: Organisation UUID.
        user_id: User UUID who performed the action.
        detail: Optional free-text detail or JSON payload.
        ip_address: Request IP address string.
    """
    try:
        async with AsyncSessionLocal() as session:
            entry = AuditLog(
                org_id=org_id,
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                detail=detail,
                ip_address=ip_address,
            )
            session.add(entry)
            await session.commit()
            logger.debug("Audit: %s → %s/%s", action, resource_type, resource_id)
    except Exception as exc:
        logger.error("Audit log write failed: %s", exc)


def audit(
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    org_id: Optional[uuid.UUID] = None,
    user_id: Optional[uuid.UUID] = None,
    detail: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Fire-and-forget audit log writer.

    Schedules ``_write_audit_log`` as an asyncio task on the running
    event loop. Safe to call from any async request handler without
    adding latency to the response.

    Args:
        action: Dot-separated action name, e.g. ``"document.upload"``.
        resource_type: Entity type, e.g. ``"document"``.
        resource_id: String identifier of the affected resource.
        org_id: Organisation UUID.
        user_id: User UUID.
        detail: Optional additional detail string.
        ip_address: Client IP address.
    """
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(
            _write_audit_log(
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                org_id=org_id,
                user_id=user_id,
                detail=detail,
                ip_address=ip_address,
            )
        )
    except RuntimeError:
        # No running event loop (e.g., in tests/workers) — log and continue
        logger.warning("audit() called outside event loop; skipping write for %s", action)
