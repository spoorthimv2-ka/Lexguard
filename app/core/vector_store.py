"""Local in-memory plus SQLite vector store using numpy cosine similarity."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

import numpy as np

from app.config import get_settings

settings = get_settings()
EMBEDDING_DIM = 768

_lock = threading.RLock()
_vectors: dict[str, dict[str, Any]] = {}


def _db_path() -> Path:
    path = Path(settings.LOCAL_VECTOR_DB_PATH)
    os.makedirs(path.parent, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path())
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vectors (
            vector_id TEXT PRIMARY KEY,
            embedding TEXT NOT NULL,
            metadata TEXT NOT NULL
        )
        """
    )
    return conn


def load_from_disk() -> None:
    """Load persisted vectors from SQLite into memory."""
    with _lock:
        _vectors.clear()
        conn = _connect()
        try:
            for vector_id, embedding_json, metadata_json in conn.execute(
                "SELECT vector_id, embedding, metadata FROM vectors"
            ):
                _vectors[vector_id] = {
                    "embedding": np.array(json.loads(embedding_json), dtype=np.float32),
                    "metadata": json.loads(metadata_json),
                }
        finally:
            conn.close()


def save_to_disk() -> None:
    """Persist the in-memory store to SQLite."""
    with _lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM vectors")
            conn.executemany(
                "INSERT INTO vectors (vector_id, embedding, metadata) VALUES (?, ?, ?)",
                [
                    (
                        vector_id,
                        json.dumps(record["embedding"].astype(float).tolist()),
                        json.dumps(record["metadata"]),
                    )
                    for vector_id, record in _vectors.items()
                ],
            )
            conn.commit()
        finally:
            conn.close()


def upsert(vector_id: str, embedding: np.ndarray, metadata: dict[str, Any]) -> None:
    """Insert or update one vector."""
    vector = np.array(embedding, dtype=np.float32).reshape(-1)
    if vector.shape[0] != EMBEDDING_DIM:
        raise ValueError(f"Expected embedding dimension {EMBEDDING_DIM}, got {vector.shape[0]}")
    with _lock:
        _vectors[vector_id] = {"embedding": vector, "metadata": metadata}
        save_to_disk()


def upsert_vectors(vectors: list[tuple[str, list[float], dict[str, Any]]], namespace: str = "") -> None:
    """Compatibility helper for batch vector upserts."""
    with _lock:
        for vector_id, embedding, metadata in vectors:
            vector = np.array(embedding, dtype=np.float32).reshape(-1)
            if vector.shape[0] != EMBEDDING_DIM:
                raise ValueError(f"Expected embedding dimension {EMBEDDING_DIM}, got {vector.shape[0]}")
            stored_metadata = dict(metadata)
            if namespace:
                stored_metadata.setdefault("org_id", namespace)
            _vectors[vector_id] = {"embedding": vector, "metadata": stored_metadata}
        save_to_disk()


def query(embedding: np.ndarray, top_k: int = 3) -> list[dict[str, Any]]:
    """Return top-k vectors by cosine similarity."""
    query_vector = np.array(embedding, dtype=np.float32).reshape(-1)
    if query_vector.shape[0] != EMBEDDING_DIM:
        raise ValueError(f"Expected embedding dimension {EMBEDDING_DIM}, got {query_vector.shape[0]}")

    query_norm = float(np.linalg.norm(query_vector))
    if query_norm == 0:
        return []

    matches: list[dict[str, Any]] = []
    with _lock:
        for vector_id, record in _vectors.items():
            stored = record["embedding"]
            denom = query_norm * float(np.linalg.norm(stored))
            score = 0.0 if denom == 0 else float(np.dot(query_vector, stored) / denom)
            matches.append({
                "id": vector_id,
                "score": score,
                "metadata": record["metadata"],
            })

    matches.sort(key=lambda item: item["score"], reverse=True)
    return matches[:top_k]


def query_similar(
    embedding: list[float],
    top_k: int = 10,
    filter_metadata: dict[str, Any] | None = None,
    namespace: str = "",
) -> list[dict[str, Any]]:
    """Compatibility helper with metadata filtering."""
    matches = query(np.array(embedding, dtype=np.float32), top_k=max(top_k * 4, top_k))
    filtered: list[dict[str, Any]] = []
    for match in matches:
        metadata = match.get("metadata", {})
        if namespace and metadata.get("org_id") != namespace:
            continue
        if filter_metadata and any(metadata.get(k) != v for k, v in filter_metadata.items()):
            continue
        filtered.append(match)
        if len(filtered) >= top_k:
            break
    return filtered
