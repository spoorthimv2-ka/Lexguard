"""
Chat endpoint: POST /api/v1/documents/{id}/chat

Streams a Groq response via Server-Sent Events using all extracted
clauses from the document as grounding context.

The system prompt strictly limits the model to the provided clauses
and requires citing clause IDs in every answer.
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import AsyncIterator, List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.core.audit import audit
from app.core.rate_limiter import chat_rate_limit
from app.db.base import get_db
from app.db.models import Clause, Document, User
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

router = APIRouter(prefix="/documents", tags=["chat"])

CHAT_SYSTEM_PROMPT = """You are a contract analysis assistant for LexGuard.

RULES — follow strictly:
1. Answer ONLY using the clauses provided in the context below.
2. Cite the exact Clause ID (UUID) for every claim you make, in the format [CLAUSE:<uuid>].
3. If the answer cannot be found in the provided clauses, say exactly: "I cannot find that information in the provided clauses."
4. Never give legal advice. State "This is informational only, not legal advice." at the end of every answer.
5. Be concise and precise. Use plain language.

CONTEXT:
{clause_context}
"""


class ChatRequest(BaseModel):
    """Request body for the chat endpoint."""
    message: str


class ChatResponse(BaseModel):
    """Non-streaming fallback response (used if streaming is disabled)."""
    answer: str
    cited_clause_ids: List[str]


def _build_clause_context(clauses: List[Clause]) -> str:
    """Render clause list as structured LLM context.

    Args:
        clauses: ORM Clause objects to include in context.

    Returns:
        A formatted multiline string with one clause per block.
    """
    lines = []
    for clause in clauses:
        lines.append(
            f"[CLAUSE:{clause.id}] "
            f"CATEGORY={clause.clause_type} "
            f"RISK={clause.risk_level.value if hasattr(clause.risk_level, 'value') else clause.risk_level} "
            f"SCORE={clause.risk_score}\n"
            f"{clause.text}\n"
        )
    return "\n---\n".join(lines)


def _extract_cited_ids(text: str) -> List[str]:
    """Extract all [CLAUSE:<uuid>] citations from response text.

    Args:
        text: The full response text from the LLM.

    Returns:
        Deduplicated list of UUID strings that were cited.
    """
    import re
    pattern = r"\[CLAUSE:([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\]"
    matches = re.findall(pattern, text, re.IGNORECASE)
    return list(dict.fromkeys(matches))  # deduplicate preserving order


async def _stream_openai_response(
    message: str,
    clause_context: str,
) -> AsyncIterator[str]:
    """Yield SSE-formatted chunks from the Groq streaming API.

    Args:
        message: The user's question.
        clause_context: Pre-formatted clause context string.

    Yields:
        SSE-formatted strings: ``data: {...}\\n\\n``
        Final event: ``data: [DONE]\\n\\n``
    """
    from groq import AsyncGroq

    client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    system = CHAT_SYSTEM_PROMPT.format(clause_context=clause_context)

    full_text = ""

    try:
        stream = await client.chat.completions.create(
            model=settings.GROQ_BASE_MODEL,
            stream=True,
            temperature=0.2,
            max_tokens=1024,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": message},
            ],
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta
            content = delta.content or ""
            if content:
                full_text += content
                payload = json.dumps({"type": "chunk", "content": content})
                yield f"data: {payload}\n\n"

        # Final event with citation IDs
        cited_ids = _extract_cited_ids(full_text)
        done_payload = json.dumps({
            "type": "done",
            "cited_clause_ids": cited_ids,
            "full_answer": full_text,
        })
        yield f"data: {done_payload}\n\n"
        yield "data: [DONE]\n\n"

    except Exception as exc:
        logger.error("Groq chat stream failed: %s", exc)
        error_payload = json.dumps({"type": "error", "message": str(exc)})
        yield f"data: {error_payload}\n\n"
        yield "data: [DONE]\n\n"


@router.post(
    "/{document_id}/chat",
    summary="Chat with a document using AI",
    response_class=StreamingResponse,
)
async def chat_with_document(
    document_id: uuid.UUID,
    body: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(chat_rate_limit),
) -> StreamingResponse:
    """Stream a Groq answer grounded in a document's extracted clauses.

    The response is returned as a Server-Sent Events stream.

    Each event is one of:
        ``{"type": "chunk", "content": "..."}``
        ``{"type": "done", "cited_clause_ids": [...], "full_answer": "..."}``
        ``{"type": "error", "message": "..."}``

    Args:
        document_id: UUID of the document to query.
        body: JSON body containing the user's ``message`` string.
        request: FastAPI request (for IP extraction).
        current_user: Authenticated user (injected).
        db: Async database session (injected).
        _rate: Rate limiter dependency (injected).

    Returns:
        A ``StreamingResponse`` with ``text/event-stream`` content type.

    Raises:
        HTTPException 404: Document not found or org mismatch.
        HTTPException 400: No clauses extracted yet.
    """
    # ── Org-scoped document lookup ─────────────────────────
    doc_result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.org_id == current_user.org_id,
        )
    )
    doc = doc_result.scalars().first()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    # ── Fetch clauses ──────────────────────────────────────
    clause_result = await db.execute(
        select(Clause)
        .where(
            Clause.document_id == document_id,
            Clause.org_id == current_user.org_id,
        )
        .order_by(Clause.position)
    )
    clauses = list(clause_result.scalars().all())

    if not clauses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No clauses extracted for this document yet. Analysis may still be in progress.",
        )

    clause_context = _build_clause_context(clauses)

    # ── Audit log ─────────────────────────────────────────
    ip = request.client.host if request.client else None
    audit(
        action="document.chat",
        resource_type="document",
        resource_id=str(document_id),
        org_id=current_user.org_id,
        user_id=current_user.id,
        detail=body.message[:200],
        ip_address=ip,
    )

    logger.info(
        "Chat request: document=%s user=%s clauses=%d",
        document_id, current_user.id, len(clauses),
    )

    return StreamingResponse(
        _stream_openai_response(body.message, clause_context),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
