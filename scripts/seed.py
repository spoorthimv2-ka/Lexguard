#!/usr/bin/env python3
"""
Database seed script.

Creates:
    - 1 Organization ("LexGuard Demo Org")
    - 1 Admin user (role=admin)
    - 1 Viewer user (role=viewer)

Usage:
    python scripts/seed.py

Requires .env to be configured and Postgres to be reachable.
"""

from __future__ import annotations

import asyncio
import secrets
import sys
import uuid
from pathlib import Path

# Make the project root importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.models import Base, Organization, User, UserRole

settings = get_settings()


async def seed() -> None:
    """Create seed data and print credentials to stdout."""

    engine = create_async_engine(settings.async_database_url, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print("  LexGuard — Database Seed Script")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n")

    # ── 1. Ensure tables exist ─────────────────────────────
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✓ Tables ensured")

    async with AsyncSessionLocal() as session:
        # ── 2. Organization ───────────────────────────────
        org_id = uuid.uuid4()
        org = Organization(
            id=org_id,
            name="LexGuard Demo Org",
            slug="lexguard-demo",
            is_active=True,
        )
        session.add(org)
        await session.flush()
        print(f"✓ Organization created: '{org.name}' (id={org_id})")

        # ── 3. Admin user ─────────────────────────────────
        admin_id = uuid.uuid4()
        # In production auth0_sub comes from Auth0 — using placeholder here
        admin_sub = f"auth0|seed-admin-{secrets.token_hex(8)}"
        admin = User(
            id=admin_id,
            org_id=org_id,
            auth0_sub=admin_sub,
            email="admin@lexguard.demo",
            full_name="Demo Admin",
            role=UserRole.ADMIN,
            is_active=True,
        )
        session.add(admin)

        # ── 4. Viewer user ────────────────────────────────
        viewer_id = uuid.uuid4()
        viewer_sub = f"auth0|seed-viewer-{secrets.token_hex(8)}"
        viewer = User(
            id=viewer_id,
            org_id=org_id,
            auth0_sub=viewer_sub,
            email="viewer@lexguard.demo",
            full_name="Demo Viewer",
            role=UserRole.VIEWER,
            is_active=True,
        )
        session.add(viewer)

        await session.commit()

    # ── Print summary ─────────────────────────────────────
    print("\n" + "━" * 40)
    print("SEED COMPLETE — CREDENTIALS SUMMARY")
    print("━" * 40)
    print(f"\n  Org ID:          {org_id}")
    print(f"  Org Name:        LexGuard Demo Org\n")
    print(f"  Admin ID:        {admin_id}")
    print(f"  Admin Email:     admin@lexguard.demo")
    print(f"  Admin Auth0 Sub: {admin_sub}")
    print(f"\n  Viewer ID:       {viewer_id}")
    print(f"  Viewer Email:    viewer@lexguard.demo")
    print(f"  Viewer Auth0 Sub:{viewer_sub}")
    print("\n" + "━" * 40)
    print("NOTE: To use these accounts, update the auth0_sub values")
    print("      in the database with real Auth0 subject identifiers.")
    print("━" * 40 + "\n")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
