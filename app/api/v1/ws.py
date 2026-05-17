"""WebSocket endpoint for real-time document analysis updates."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select

from app.auth.jwt_auth import verify_token
from app.core.websocket_manager import ws_manager
from app.db.base import AsyncSessionLocal
from app.db.models import Document, User

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])


async def _authenticate_ws(token: str) -> User | None:
    """Validate a JWT token and return the associated active user."""
    try:
        payload = verify_token(token)
        user_id = uuid.UUID(str(payload["user_id"]))
        org_id = uuid.UUID(str(payload["org_id"]))
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(User).where(User.id == user_id))
            user = result.scalars().first()
            if user and user.is_active and user.org_id == org_id:
                return user
            return None
    except Exception as exc:
        logger.warning("WebSocket auth failed: %s", exc)
        return None


@router.websocket("/ws/{document_id}")
async def websocket_document_updates(
    websocket: WebSocket,
    document_id: uuid.UUID,
    token: str = Query(..., description="JWT Bearer token for authentication"),
) -> None:
    """Subscribe to analysis events for a document in the user's organization."""
    user = await _authenticate_ws(token)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Document).where(
                Document.id == document_id,
                Document.org_id == user.org_id,
            )
        )
        doc = result.scalars().first()

    if doc is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    doc_id_str = str(document_id)
    await ws_manager.connect(websocket, doc_id_str)
    try:
        while True:
            data = await websocket.receive_text()
            if data.strip().lower() in ("ping", "heartbeat"):
                await websocket.send_json({"type": "heartbeat", "document_id": doc_id_str})
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: document=%s user=%s", document_id, user.id)
    except Exception as exc:
        logger.error("WebSocket error document=%s: %s", document_id, exc)
    finally:
        await ws_manager.disconnect(websocket, doc_id_str)
