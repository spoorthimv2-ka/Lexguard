"""Local filesystem storage for uploaded files."""

from __future__ import annotations

import os
from pathlib import Path

from app.config import get_settings

settings = get_settings()


def _safe_filename(filename: str) -> str:
    return Path(filename).name.replace("\\", "_").replace("/", "_")


def upload_file(file_bytes: bytes, org_id: str, document_id: str, filename: str) -> str:
    """Save bytes to LOCAL_UPLOAD_DIR/org_id/document_id/filename."""
    safe_name = _safe_filename(filename)
    target_dir = Path(settings.LOCAL_UPLOAD_DIR).resolve() / org_id / document_id
    os.makedirs(target_dir, exist_ok=True)
    target_path = target_dir / safe_name
    target_path.write_bytes(file_bytes)
    return str(target_path)


def download_file(storage_key: str) -> bytes:
    """Read and return bytes from a local storage path."""
    return Path(storage_key).read_bytes()


def get_file_url(storage_key: str) -> str:
    """Return the API URL for a stored local file."""
    base = Path(settings.LOCAL_UPLOAD_DIR).resolve()
    path = Path(storage_key).resolve()
    relative = path.relative_to(base).as_posix()
    return f"/api/v1/files/{relative}"
