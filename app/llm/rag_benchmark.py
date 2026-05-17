"""
Phase 2 stub: RAG-based clause benchmarking via Pinecone.

Compares a clause against the top-3 most similar benchmark clauses
(``is_benchmark_template: true`` in Pinecone metadata) and returns
a risk delta + textual diff highlights.

This module is fully scaffolded but returns placeholder data until
benchmark templates are ingested into Pinecone.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)


@dataclass
class BenchmarkMatch:
    """A single benchmark clause that is similar to the query clause.

    Attributes:
        benchmark_clause_id: UUID string of the benchmark clause vector.
        similarity_score: Cosine similarity in [0, 1].
        clause_category: Category of the benchmark clause.
        risk_level: Risk level of the benchmark clause.
        risk_score: Risk score (0-100) of the benchmark clause.
        diff_highlights: List of text spans that differ from the query clause.
    """

    benchmark_clause_id: str
    similarity_score: float
    clause_category: str
    risk_level: str
    risk_score: int
    diff_highlights: List[str] = field(default_factory=list)


@dataclass
class BenchmarkResult:
    """Output of ``benchmark_clause()``.

    Attributes:
        clause_id: UUID string of the input clause.
        delta_risk_score: Signed delta vs the best benchmark match.
                          Negative = clause is riskier than benchmark.
        assessment: One of "below_benchmark", "at_benchmark", "above_benchmark".
        top_matches: Up to 3 most similar benchmark clauses.
        phase: Always "phase_2_stub" until live benchmarks are ingested.
        message: Human-readable status message.
    """

    clause_id: str
    delta_risk_score: float
    assessment: str
    top_matches: List[BenchmarkMatch] = field(default_factory=list)
    phase: str = "phase_2_stub"
    message: str = ""


async def _fetch_clause_embedding(clause_id: str) -> Optional[List[float]]:
    """Retrieve the stored embedding for a clause from Pinecone.

    Queries the Pinecone index by clause UUID to fetch the existing
    vector (avoids re-computing the embedding).

    Args:
        clause_id: UUID string of the clause.

    Returns:
        List of floats (embedding vector) or None if not found.
    """
    try:
        from app.core.pinecone_client import get_index
        index = get_index()
        result = index.fetch(ids=[clause_id])
        vectors = result.get("vectors", {})
        if clause_id in vectors:
            return vectors[clause_id]["values"]
        return None
    except Exception as exc:
        logger.warning("Failed to fetch clause embedding for %s: %s", clause_id, exc)
        return None


async def _query_benchmark_vectors(
    embedding: List[float],
    org_namespace: str,
    top_k: int = 3,
) -> List[dict]:
    """Query Pinecone for the top-k benchmark template vectors.

    Filters by ``is_benchmark_template: true`` to restrict results to
    pre-ingested standard contract templates.

    Args:
        embedding: The query clause's embedding vector.
        org_namespace: Pinecone namespace (org_id) to search within.
        top_k: Number of results to return.

    Returns:
        List of Pinecone match dicts with id, score, and metadata.
    """
    try:
        from app.core.pinecone_client import query_similar
        matches = query_similar(
            embedding=embedding,
            top_k=top_k,
            filter_metadata={"is_benchmark_template": True},
            namespace=org_namespace,
        )
        return matches
    except Exception as exc:
        logger.warning("Pinecone benchmark query failed: %s", exc)
        return []


def _compute_diff_highlights(
    clause_text: str,
    benchmark_text: str,
    max_highlights: int = 3,
) -> List[str]:
    """Generate text diff highlights between a clause and a benchmark.

    Uses a simple word-diff heuristic to identify phrases present in
    the benchmark but absent from the clause (and vice versa).

    This is a placeholder implementation — Phase 2 will integrate
    a proper LLM-based diff with explanation.

    Args:
        clause_text: Raw text of the query clause.
        benchmark_text: Raw text of the benchmark clause.
        max_highlights: Maximum number of highlights to return.

    Returns:
        A list of highlight strings describing key differences.
    """
    clause_words = set(clause_text.lower().split())
    benchmark_words = set(benchmark_text.lower().split())

    missing = benchmark_words - clause_words
    extra = clause_words - benchmark_words

    highlights: List[str] = []
    if missing:
        highlights.append(f"Missing protective language: '{' '.join(list(missing)[:5])}'")
    if extra:
        highlights.append(f"Non-standard terms present: '{' '.join(list(extra)[:5])}'")
    if not highlights:
        highlights.append("No significant structural differences detected.")

    return highlights[:max_highlights]


async def benchmark_clause(
    clause_id: str,
    clause_text: str = "",
    clause_risk_score: int = 0,
    org_id: str = "",
) -> BenchmarkResult:
    """Compare a clause against benchmark templates in Pinecone.

    Full Phase 2 pipeline:
        1. Retrieve or re-compute the clause embedding.
        2. Query Pinecone for top-3 benchmark vectors.
        3. Compute risk delta vs best match.
        4. Generate diff highlights.

    Currently returns a structured placeholder since benchmark vectors
    have not yet been ingested. The scaffolding is complete and will
    activate automatically once templates are loaded.

    Args:
        clause_id: UUID string of the clause to benchmark.
        clause_text: Raw clause text (used for diff if embedding unavailable).
        clause_risk_score: The clause's LLM-assigned risk score (0-100).
        org_id: Organisation UUID string (Pinecone namespace).

    Returns:
        A ``BenchmarkResult`` with delta_risk_score, assessment, and matches.
    """
    logger.info("Benchmarking clause %s (score=%d)", clause_id, clause_risk_score)

    # ── Step 1: Fetch embedding ───────────────────────────
    embedding = await _fetch_clause_embedding(clause_id)

    if embedding is None:
        logger.info("No stored embedding for clause %s — returning stub", clause_id)
        return BenchmarkResult(
            clause_id=clause_id,
            delta_risk_score=0.0,
            assessment="at_benchmark",
            top_matches=[],
            phase="phase_2_stub",
            message=(
                "Benchmark data not yet available. Ingest standard contract templates "
                "into Pinecone with is_benchmark_template=true to activate this feature."
            ),
        )

    # ── Step 2: Query benchmark vectors ───────────────────
    raw_matches = await _query_benchmark_vectors(embedding, org_id, top_k=3)

    if not raw_matches:
        return BenchmarkResult(
            clause_id=clause_id,
            delta_risk_score=0.0,
            assessment="at_benchmark",
            top_matches=[],
            phase="phase_2_stub",
            message="No benchmark templates found in Pinecone for this namespace.",
        )

    # ── Step 3: Compute delta and highlights ──────────────
    best_match = raw_matches[0]
    best_benchmark_score: int = best_match.get("metadata", {}).get("risk_score", 50)
    delta = float(clause_risk_score - best_benchmark_score)

    assessment = (
        "below_benchmark" if delta > 15
        else "above_benchmark" if delta < -15
        else "at_benchmark"
    )

    benchmark_matches: List[BenchmarkMatch] = []
    for match in raw_matches:
        meta = match.get("metadata", {})
        highlights = _compute_diff_highlights(
            clause_text=clause_text,
            benchmark_text=meta.get("sample_text", ""),
        )
        benchmark_matches.append(BenchmarkMatch(
            benchmark_clause_id=match["id"],
            similarity_score=round(match["score"], 4),
            clause_category=meta.get("clause_category", "Unknown"),
            risk_level=meta.get("risk_level", "low"),
            risk_score=int(meta.get("risk_score", 0)),
            diff_highlights=highlights,
        ))

    return BenchmarkResult(
        clause_id=clause_id,
        delta_risk_score=round(delta, 2),
        assessment=assessment,
        top_matches=benchmark_matches,
        phase="phase_2_active",
        message=f"Compared against {len(benchmark_matches)} benchmark template(s).",
    )
