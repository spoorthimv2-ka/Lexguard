"""
FastAPI application entry point.

Mounts CORS middleware, registers all routers, and wires up
startup/shutdown lifecycle hooks.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core.security import close_redis
from app.core.queue import close_rabbitmq
from app.core.websocket_manager import ws_manager
from app.core.audit import AuditLog  # noqa: F401 — registers table with metadata
from app.routers import organizations, users, documents, clauses
from app.api.v1 import documents as documents_v1_upload
from app.api.v1 import ws as ws_v1
from app.api.v1 import chat as chat_v1
from app.api.v1 import admin as admin_v1
from app.api.v1 import auth as auth_v1
from app.api.v1 import files as files_v1
from app.core.vector_store import load_from_disk

settings = get_settings()


# ── Lifespan ───────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown hooks.

    Shutdown: closes Redis and RabbitMQ connection pools gracefully.
    """
    load_from_disk()
    yield
    await close_redis()
    await close_rabbitmq()


# ── App factory ────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="LexGuard — AI-powered legal document analysis platform.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS ───────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── REST Routers ───────────────────────────────────────────

API_PREFIX = "/api/v1"
app.include_router(organizations.router, prefix=API_PREFIX)
app.include_router(users.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(clauses.router, prefix=API_PREFIX)
app.include_router(documents_v1_upload.router, prefix=API_PREFIX)
app.include_router(chat_v1.router, prefix=API_PREFIX)
app.include_router(admin_v1.router, prefix=API_PREFIX)
app.include_router(auth_v1.router, prefix=API_PREFIX)
app.include_router(files_v1.router, prefix=API_PREFIX)

# ── WebSocket Routers ──────────────────────────────────────
# Document-level WS: /ws/{document_id}?token=<jwt>
app.include_router(ws_v1.router)


# ── Health check ───────────────────────────────────────────

@app.get("/health", tags=["system"])
async def health_check() -> dict:
    """Return a basic health-check response.

    Returns:
        A dict with status, version, and active WebSocket connection count.
    """
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "app": settings.APP_NAME,
        "active_ws_connections": ws_manager.connection_count(),
    }


# ── Org-level WebSocket (backward compat) ─────────────────

@app.websocket("/ws/org/{org_id}")
async def websocket_org_endpoint(websocket: WebSocket, org_id: str) -> None:
    """WebSocket endpoint scoped to an organization.

    Legacy endpoint for broadcasting to all org members.
    New code should use /ws/{document_id} in app/api/v1/ws.py.

    Args:
        websocket: The incoming WebSocket connection.
        org_id: Organization UUID as a path parameter.
    """
    await ws_manager.connect(websocket, org_id)
    try:
        while True:
            data = await websocket.receive_json()
            await ws_manager.broadcast(org_id, data)
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, org_id)
