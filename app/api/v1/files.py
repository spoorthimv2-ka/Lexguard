"""Authenticated local file serving endpoint."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from app.auth.deps import get_current_user
from app.config import get_settings
from app.db.models import User

router = APIRouter(prefix="/files", tags=["files"])
settings = get_settings()


@router.get("/{path:path}", response_class=FileResponse)
async def get_file(path: str, current_user: User = Depends(get_current_user)) -> FileResponse:
    """Serve a file from LOCAL_UPLOAD_DIR, scoped to the current user's org."""
    base = Path(settings.LOCAL_UPLOAD_DIR).resolve()
    requested = (base / path).resolve()
    org_root = (base / str(current_user.org_id)).resolve()

    try:
        requested.relative_to(org_root)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="File access denied.") from exc

    if not requested.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    return FileResponse(requested)
