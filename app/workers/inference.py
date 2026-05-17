"""
Celery task: run_inference

Full pipeline:
    1. Classify each chunk via GPT-4o → ClauseClassification
    2. Apply hardcoded escalation rules
    3. Batch-embed all chunks via OpenAI text-embedding-3-small
    4. Upsert embeddings to Pinecone
    5. Persist Clause rows to PostgreSQL
    6. Compute overall_risk_score (weighted avg) → update Document
    7. Broadcast WebSocket event {type: analysis_complete, document_id}
"""

from __future__ import annotations

import asyncio
import logging
import traceback
import uuid
from typing import Any, Dict, List

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.models import Clause, Document, DocumentStatus, RiskLevel
from app.llm.classifier import ClauseClassification, classify_clause
from app.llm.embeddings import embed_texts
from app.llm.hardcoded_rules import apply_hardcoded_rules
from app.core.vector_store import upsert_vectors
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
settings = get_settings()

sync_engine = create_engine(settings.sync_database_url, pool_pre_ping=True)
SyncSessionLocal = sessionmaker(bind=sync_engine, expire_on_commit=False)

# ── Risk scoring constants ─────────────────────────────────
# Weights by clause category for overall_risk_score computation
CATEGORY_WEIGHTS: Dict[str, float] = {
    "Indemnity": 1.5,
    "Limitation of Liability": 1.4,
    "Arbitration": 1.3,
    "Non-Compete": 1.3,
    "IP Assignment": 1.2,
    "Auto-Renewal": 1.2,
    "Termination": 1.1,
    "Confidentiality": 1.0,
    "Payment": 1.0,
    "Governing Law": 0.8,
    "Other": 0.7,
}


def _score_to_risk_level(score: int) -> RiskLevel:
    """Map a 0-100 risk score to a RiskLevel enum value.

    Bands:
        0-33  → low
        34-66 → medium
        67-100 → high

    Args:
        score: Integer risk score.

    Returns:
        The matching ``RiskLevel`` enum member.
    """
    if score <= 33:
        return RiskLevel.LOW
    if score <= 66:
        return RiskLevel.MEDIUM
    return RiskLevel.HIGH


def _update_document(
    document_id: str,
    status: DocumentStatus,
    overall_risk_score: float | None = None,
) -> None:
    """Update Document status and overall_risk_score in the database.

    Args:
        document_id: UUID string of the document.
        status: The new DocumentStatus value.
        overall_risk_score: Weighted average risk score across all clauses.
    """
    with SyncSessionLocal() as session:
        doc = session.query(Document).filter(Document.id == document_id).first()
        if doc is None:
            logger.error("Document %s not found", document_id)
            return
        doc.status = status
        if overall_risk_score is not None:
            doc.overall_risk_score = overall_risk_score
        session.commit()
        logger.info(
            "Document %s → status=%s overall_risk_score=%.1f",
            document_id, status.value, overall_risk_score or 0.0,
        )


def _persist_clauses(
    document_id: str,
    org_id: str,
    chunks: List[Dict[str, Any]],
    classifications: List[ClauseClassification],
) -> List[str]:
    """Insert all classified Clause rows into PostgreSQL.

    Returns the list of generated clause UUID strings so they can be
    used as Pinecone vector IDs.

    Args:
        document_id: UUID string of the parent document.
        org_id: UUID string of the organisation.
        chunks: Raw chunk dicts from the parser.
        classifications: Corresponding ClauseClassification objects.

    Returns:
        A list of clause UUID strings (one per chunk).
    """
    clause_ids: List[str] = []

    with SyncSessionLocal() as session:
        for idx, (chunk, clf) in enumerate(zip(chunks, classifications)):
            clause_id = str(uuid.uuid4())
            clause = Clause(
                id=clause_id,
                org_id=org_id,
                document_id=document_id,
                title=chunk.get("heading") or f"Clause {idx + 1}",
                text=chunk.get("body", ""),
                clause_type=clf.clause_category,
                risk_level=_score_to_risk_level(clf.risk_score),
                risk_score=clf.risk_score,
                risk_rationale=clf.risk_rationale,
                summary=clf.plain_summary,
                position=idx,
            )
            session.add(clause)
            clause_ids.append(clause_id)

        session.commit()
        logger.info(
            "Persisted %d clauses for document %s",
            len(clause_ids), document_id,
        )

    return clause_ids


def _compute_overall_risk_score(
    classifications: List[ClauseClassification],
) -> float:
    """Compute a weighted average risk score across all classified clauses.

    Each clause's raw risk_score is multiplied by the weight assigned to
    its category. The weighted average is clamped to [0, 100].

    Args:
        classifications: All ClauseClassification objects for the document.

    Returns:
        A float in [0.0, 100.0] representing the document's overall risk.
    """
    if not classifications:
        return 0.0

    total_weight = 0.0
    weighted_sum = 0.0

    for clf in classifications:
        weight = CATEGORY_WEIGHTS.get(clf.clause_category, 0.7)
        weighted_sum += clf.risk_score * weight
        total_weight += weight

    if total_weight == 0:
        return 0.0

    score = weighted_sum / total_weight
    return round(min(max(score, 0.0), 100.0), 2)


def _broadcast_ws_sync(document_id: str, payload: dict) -> None:
    """Fire a WebSocket broadcast from a synchronous Celery context.

    Creates a new event loop to run the async broadcast call, since
    Celery workers don't run inside an async event loop.

    Args:
        document_id: UUID string of the document.
        payload: JSON-serialisable event payload.
    """
    from app.core.websocket_manager import ws_manager

    async def _send() -> None:
        await ws_manager.broadcast(document_id, payload)

    try:
        loop = asyncio.new_event_loop()
        loop.run_until_complete(_send())
        loop.close()
        logger.info("WebSocket broadcast sent for document %s: %s", document_id, payload)
    except Exception as exc:
        logger.warning("WebSocket broadcast failed for document %s: %s", document_id, exc)


@celery_app.task(
    name="app.workers.inference.run_inference",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    acks_late=True,
)
def run_inference(
    self,
    document_id: str,
    chunks: List[Dict[str, Any]],
    **kwargs: Any,
) -> Dict[str, Any]:
    """Run full ML inference on a parsed document's chunks.

    Pipeline steps:
        1. For each chunk call ``classify_clause()`` → ClauseClassification.
        2. Apply ``apply_hardcoded_rules()`` — never skipped.
        3. Enforce risk_score/risk_level band consistency.
        4. Batch-embed all chunk bodies via OpenAI text-embedding-3-small.
        5. Upsert embeddings to Pinecone with full metadata.
        6. Persist all Clause rows to PostgreSQL.
        7. Compute overall_risk_score (weighted avg) → update Document.
        8. Broadcast ``{type: "analysis_complete", document_id}`` via WebSocket.

    On any unhandled exception the document is marked ``failed`` and the
    error is logged before re-raising for Celery retry.

    Args:
        self: Celery task instance (bound).
        document_id: UUID string of the document to analyse.
        chunks: List of chunk dicts from ``parser.chunk_text()``.
        **kwargs: Additional metadata (org_id, etc.).

    Returns:
        A dict with document_id, clause_count, overall_risk_score, and status.
    """
    org_id: str = kwargs.get("org_id", "")
    logger.info(
        "run_inference started: document=%s org=%s chunks=%d",
        document_id, org_id, len(chunks),
    )

    try:
        # ── Step 1 & 2 & 3: Classify + rules + consistency ──
        classifications: List[ClauseClassification] = []

        for i, chunk in enumerate(chunks):
            chunk_body = chunk.get("body", "")
            if not chunk_body.strip():
                logger.debug("Skipping empty chunk %d", i)
                continue

            clf = classify_clause(chunk_body)
            clf = apply_hardcoded_rules(clf, chunk_body)
            clf.enforce_score_level_consistency()
            classifications.append(clf)
            asyncio.run(asyncio.sleep(1))

            logger.debug(
                "Chunk %d → category=%s level=%s score=%d",
                i, clf.clause_category, clf.risk_level, clf.risk_score,
            )

        if not classifications:
            logger.warning("No classifiable chunks in document %s", document_id)
            _update_document(document_id, DocumentStatus.COMPLETED, 0.0)
            _broadcast_ws_sync(document_id, {
                "type": "analysis_complete",
                "document_id": document_id,
                "status": "completed",
                "clause_count": 0,
                "overall_risk_score": 0.0,
            })
            return {"document_id": document_id, "clause_count": 0, "status": "completed"}

        # ── Step 4: Batch embed ──────────────────────────────
        bodies = [
            chunk.get("body", "")
            for chunk in chunks
            if chunk.get("body", "").strip()
        ]
        try:
            embeddings = embed_texts(bodies)
            logger.info("Generated %d embeddings for document %s", len(embeddings), document_id)
        except Exception as exc:
            logger.error("Embedding failed for document %s: %s", document_id, exc)
            embeddings = None

        # ── Step 5: Persist Clause rows ──────────────────────
        valid_chunks = [c for c in chunks if c.get("body", "").strip()]
        clause_ids = _persist_clauses(document_id, org_id, valid_chunks, classifications)

        # ── Step 5 (continued): Upsert to Pinecone ───────────
        if embeddings is not None and len(clause_ids) == len(embeddings):
            pinecone_vectors = []
            for clause_id, clf, embedding in zip(clause_ids, classifications, embeddings):
                pinecone_vectors.append((
                    clause_id,
                    embedding.tolist(),
                    {
                        "org_id": org_id,
                        "clause_category": clf.clause_category,
                        "is_benchmark_template": False,
                        "associated_clause_id": clause_id,
                        "document_id": document_id,
                        "risk_level": clf.risk_level,
                        "risk_score": clf.risk_score,
                    },
                ))
            try:
                upsert_vectors(pinecone_vectors, namespace=org_id)
                logger.info(
                    "Upserted %d vectors to Pinecone for document %s",
                    len(pinecone_vectors), document_id,
                )
            except Exception as exc:
                logger.error(
                    "Pinecone upsert failed for document %s (non-fatal): %s",
                    document_id, exc,
                )

        # ── Step 6: Compute overall_risk_score ───────────────
        overall_score = _compute_overall_risk_score(classifications)
        logger.info(
            "Document %s overall_risk_score=%.2f (%d clauses)",
            document_id, overall_score, len(classifications),
        )

        # ── Step 7: Update Document status ───────────────────
        _update_document(document_id, DocumentStatus.COMPLETED, overall_score)

        # ── Step 8: Broadcast WebSocket event ────────────────
        _broadcast_ws_sync(document_id, {
            "type": "analysis_complete",
            "document_id": document_id,
            "status": "completed",
            "clause_count": len(clause_ids),
            "overall_risk_score": overall_score,
        })

        logger.info(
            "run_inference completed: document=%s clauses=%d score=%.2f",
            document_id, len(clause_ids), overall_score,
        )

        return {
            "document_id": document_id,
            "clause_count": len(clause_ids),
            "overall_risk_score": overall_score,
            "status": "completed",
        }

    except Exception as exc:
        logger.error(
            "run_inference failed for document %s: %s\n%s",
            document_id, exc, traceback.format_exc(),
        )
        _update_document(document_id, DocumentStatus.FAILED)
        _broadcast_ws_sync(document_id, {
            "type": "analysis_failed",
            "document_id": document_id,
            "error": str(exc),
        })
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        raise
