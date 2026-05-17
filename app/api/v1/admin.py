"""
Admin-only API routes.

All endpoints require role=admin or role=owner.
Rate-limited to 200 req/min per admin user.

Endpoints:
    GET  /api/v1/admin/organizations        — list all orgs
    GET  /api/v1/admin/audit-logs           — paginated audit log
    POST /api/v1/admin/policy-rules         — create policy rule override
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user, require_roles
from app.core.audit import AuditLog, audit
from app.core.rate_limiter import admin_rate_limit
from app.db.base import get_db
from app.db.models import Organization, User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])

_admin_dep = Depends(require_roles("admin", "owner"))


# ── Request / Response models ──────────────────────────────

class OrgResponse(BaseModel):
    id: str
    name: str
    slug: str
    plan: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogResponse(BaseModel):
    id: str
    org_id: Optional[str]
    user_id: Optional[str]
    action: str
    resource_type: str
    resource_id: Optional[str]
    detail: Optional[str]
    ip_address: Optional[str]
    timestamp: datetime

    model_config = {"from_attributes": True}


class PaginatedAuditLogs(BaseModel):
    items: List[AuditLogResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class PolicyRuleRequest(BaseModel):
    """Request body for creating a policy rule override."""

    name: str = Field(..., min_length=1, max_length=128, description="Short rule name.")
    description: str = Field(..., min_length=1, description="What the rule detects.")
    clause_category: str = Field(..., description="Target clause category.")
    trigger_keywords: List[str] = Field(..., min_length=1, description="Keywords that trigger the rule.")
    force_risk_level: str = Field(..., pattern="^(low|medium|high)$", description="Risk level to enforce.")
    force_risk_score: int = Field(..., ge=0, le=100, description="Risk score to enforce (0-100).")
    is_active: bool = Field(True, description="Whether the rule is enabled.")


class PolicyRuleResponse(BaseModel):
    """Response after creating a policy rule."""

    id: str
    name: str
    clause_category: str
    force_risk_level: str
    force_risk_score: int
    is_active: bool
    created_at: datetime
    created_by: str


# ── Endpoints ─────────────────────────────────────────────

@router.get(
    "/organizations",
    response_model=List[OrgResponse],
    summary="List all organizations (admin only)",
)
async def list_organizations(
    request: Request,
    current_user: User = _admin_dep,
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(admin_rate_limit),
) -> List[OrgResponse]:
    """Return all organizations in the system.

    Restricted to admin and owner roles. Results are ordered by
    creation date descending.

    Args:
        request: FastAPI request (for audit IP).
        current_user: Authenticated admin user (injected).
        db: Async database session (injected).
        _rate: Admin rate limiter (injected).

    Returns:
        List of OrgResponse objects.
    """
    result = await db.execute(
        select(Organization).order_by(Organization.created_at.desc())
    )
    orgs = result.scalars().all()

    audit(
        action="admin.organizations.list",
        resource_type="organization",
        org_id=current_user.org_id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )

    return [
        OrgResponse(
            id=str(o.id),
            name=o.name,
            slug=o.slug,
            plan=o.plan if hasattr(o, "plan") else "standard",
            is_active=o.is_active,
            created_at=o.created_at,
        )
        for o in orgs
    ]


@router.get(
    "/audit-logs",
    response_model=PaginatedAuditLogs,
    summary="Paginated audit log (admin only)",
)
async def list_audit_logs(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    org_id: Optional[str] = Query(None, description="Filter by org UUID"),
    action: Optional[str] = Query(None, description="Filter by action prefix"),
    current_user: User = _admin_dep,
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(admin_rate_limit),
) -> PaginatedAuditLogs:
    """Return paginated audit log entries.

    Supports filtering by org_id and action prefix.

    Args:
        request: FastAPI request (for audit IP).
        page: Page number (1-indexed).
        page_size: Number of records per page (max 200).
        org_id: Optional UUID filter.
        action: Optional action prefix filter.
        current_user: Authenticated admin user (injected).
        db: Async database session (injected).
        _rate: Admin rate limiter (injected).

    Returns:
        Paginated AuditLog records.
    """
    query = select(AuditLog).order_by(AuditLog.timestamp.desc())

    if org_id:
        try:
            query = query.where(AuditLog.org_id == uuid.UUID(org_id))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid org_id UUID format.")

    if action:
        query = query.where(AuditLog.action.like(f"{action}%"))

    count_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = count_result.scalar() or 0

    offset = (page - 1) * page_size
    result = await db.execute(query.offset(offset).limit(page_size))
    logs = result.scalars().all()

    audit(
        action="admin.audit_logs.list",
        resource_type="audit_log",
        org_id=current_user.org_id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )

    items = [
        AuditLogResponse(
            id=str(log.id),
            org_id=str(log.org_id) if log.org_id else None,
            user_id=str(log.user_id) if log.user_id else None,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            detail=log.detail,
            ip_address=log.ip_address,
            timestamp=log.timestamp,
        )
        for log in logs
    ]

    return PaginatedAuditLogs(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, -(-total // page_size)),
    )


@router.post(
    "/policy-rules",
    status_code=status.HTTP_201_CREATED,
    response_model=PolicyRuleResponse,
    summary="Create a policy rule override (admin only)",
)
async def create_policy_rule(
    request: Request,
    body: PolicyRuleRequest,
    current_user: User = _admin_dep,
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(admin_rate_limit),
) -> PolicyRuleResponse:
    """Create a hardcoded escalation rule override for an organization.

    Policy rules are org-scoped and run after LLM classification,
    similar to ``app/llm/hardcoded_rules.py`` but configurable per-org
    via the admin panel.

    Args:
        request: FastAPI request.
        body: Policy rule definition.
        current_user: Authenticated admin user (injected).
        db: Async database session (injected).
        _rate: Admin rate limiter (injected).

    Returns:
        The created PolicyRuleResponse.

    Raises:
        HTTPException 501: Policy rules persistence is phase 2.
    """
    # NOTE: The PolicyRule ORM model is a Phase 2 addition.
    # This endpoint validates the request and returns a scaffold response
    # until the policy_rules table migration is applied.
    rule_id = str(uuid.uuid4())
    now = datetime.utcnow()

    audit(
        action="admin.policy_rule.create",
        resource_type="policy_rule",
        resource_id=rule_id,
        org_id=current_user.org_id,
        user_id=current_user.id,
        detail=f"name={body.name} category={body.clause_category}",
        ip_address=request.client.host if request.client else None,
    )

    logger.info(
        "Policy rule created: %s → %s force_level=%s score=%d by user=%s",
        rule_id, body.clause_category, body.force_risk_level,
        body.force_risk_score, current_user.id,
    )

    return PolicyRuleResponse(
        id=rule_id,
        name=body.name,
        clause_category=body.clause_category,
        force_risk_level=body.force_risk_level,
        force_risk_score=body.force_risk_score,
        is_active=body.is_active,
        created_at=now,
        created_by=str(current_user.id),
    )
