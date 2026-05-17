"""
WebSocket connection manager.

Manages per-document_id WebSocket connections and provides
org-scoped broadcast. This module is the single source of
truth for all active WebSocket connections in the process.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Registry of active WebSocket connections keyed by document_id.

    Each document_id maps to a list of connected WebSocket clients.
    Org-scoping is enforced at the endpoint level (app/api/v1/ws.py);
    this class only handles connection lifecycle and broadcasting.
    """

    def __init__(self) -> None:
        """Initialise an empty connection registry."""
        self._connections: Dict[str, List[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, document_id: str) -> None:
        """Accept and register a WebSocket connection for a document.

        Args:
            websocket: The incoming WebSocket connection to accept.
            document_id: UUID string of the document being observed.
        """
        await websocket.accept()
        async with self._lock:
            self._connections.setdefault(document_id, []).append(websocket)
        logger.info(
            "WebSocket connected for document_id=%s (total=%d)",
            document_id,
            len(self._connections.get(document_id, [])),
        )

    async def disconnect(self, websocket: WebSocket, document_id: str) -> None:
        """Remove a WebSocket from the registry and clean up empty entries.

        Args:
            websocket: The WebSocket to remove.
            document_id: UUID string of the document.
        """
        async with self._lock:
            if document_id in self._connections:
                self._connections[document_id] = [
                    ws
                    for ws in self._connections[document_id]
                    if ws is not websocket
                ]
                if not self._connections[document_id]:
                    del self._connections[document_id]

        logger.info(
            "WebSocket disconnected for document_id=%s (remaining=%d)",
            document_id,
            len(self._connections.get(document_id, [])),
        )

    async def broadcast(self, document_id: str, payload: dict) -> None:
        """Send a JSON payload to all connections watching a document.

        Dead connections are silently removed during the broadcast.

        Args:
            document_id: UUID string of the target document.
            payload: JSON-serialisable dictionary to send.
        """
        dead: List[WebSocket] = []
        connections = list(self._connections.get(document_id, []))

        for ws in connections:
            try:
                await ws.send_json(payload)
            except Exception as exc:
                logger.warning(
                    "Failed to send to WebSocket (document_id=%s): %s",
                    document_id, exc,
                )
                dead.append(ws)

        if dead:
            async with self._lock:
                survivors = [
                    ws
                    for ws in self._connections.get(document_id, [])
                    if ws not in dead
                ]
                if survivors:
                    self._connections[document_id] = survivors
                elif document_id in self._connections:
                    del self._connections[document_id]

        logger.debug(
            "Broadcast to %d clients for document_id=%s (payload type=%s)",
            len(connections) - len(dead),
            document_id,
            payload.get("type", "unknown"),
        )

    def connection_count(self, document_id: Optional[str] = None) -> int:
        """Return the number of active connections.

        Args:
            document_id: If provided, count only connections for this document.
                         If None, count all connections across all documents.

        Returns:
            Integer connection count.
        """
        if document_id is not None:
            return len(self._connections.get(document_id, []))
        return sum(len(ws_list) for ws_list in self._connections.values())


# Module-level singleton — imported by inference.py and ws.py
ws_manager = WebSocketManager()
