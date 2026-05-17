"""
Deterministic clause escalation rules.

These rules run AFTER every LLM classification call and override the
LLM output when specific legal risk patterns are detected. They are
never skipped and are applied unconditionally.

Rule table:
    1. Arbitration + no "class action waiver" → HIGH / 95
    2. Auto-Renewal + no termination notice window → HIGH / 90
    3. Indemnity + "unlimited" or "sole discretion" → HIGH / 92
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.llm.classifier import ClauseClassification

logger = logging.getLogger(__name__)

# ── Rule matchers ──────────────────────────────────────────

_RE_CLASS_ACTION_WAIVER = re.compile(
    r"class[\s-]action\s+waiver",
    re.IGNORECASE,
)
_RE_TERMINATION_NOTICE = re.compile(
    r"(?:day|days|month|months|week|weeks)\s*(?:prior|written|advance)\s*notice"
    r"|notice\s*(?:period|of\s+\d+\s*days)",
    re.IGNORECASE,
)
_RE_UNLIMITED = re.compile(r"\bunlimited\b", re.IGNORECASE)
_RE_SOLE_DISCRETION = re.compile(r"\bsole\s+discretion\b", re.IGNORECASE)


def apply_hardcoded_rules(classification: "ClauseClassification", chunk_text: str) -> "ClauseClassification":
    """Apply deterministic escalation rules to an LLM classification.

    Rules are evaluated in order. Multiple rules can trigger on a single
    clause; the highest risk_score among all triggered rules wins.

    Args:
        classification: The Pydantic model returned by ``classify_clause()``.
        chunk_text: The full raw text of the clause being evaluated.

    Returns:
        A (possibly mutated) ``ClauseClassification`` with updated
        ``risk_level``, ``risk_score``, and ``risk_rationale``.
    """
    text_lower = chunk_text.lower()
    category = classification.clause_category.lower()

    triggered: list[tuple[int, str]] = []

    # ── Rule 1: Arbitration + no class action waiver ───────
    if "arbitration" in category:
        if not _RE_CLASS_ACTION_WAIVER.search(chunk_text):
            triggered.append((
                95,
                "Arbitration clause detected with no class action waiver — "
                "parties forfeit the right to bring class-wide claims.",
            ))
            logger.info("Rule 1 triggered: arbitration without class action waiver")

    # ── Rule 2: Auto-Renewal + no termination notice ───────
    if "auto" in category and "renew" in category or "auto-renewal" in category or "autorenew" in text_lower:
        if not _RE_TERMINATION_NOTICE.search(chunk_text):
            triggered.append((
                90,
                "Auto-renewal clause present with no defined termination "
                "notice window — automatic renewal risk is unmitigated.",
            ))
            logger.info("Rule 2 triggered: auto-renewal without termination notice")

    # ── Rule 3: Indemnity + unlimited / sole discretion ────
    if "indemnit" in text_lower or "indemnity" in category:
        if _RE_UNLIMITED.search(chunk_text) or _RE_SOLE_DISCRETION.search(chunk_text):
            matched_term = "unlimited" if _RE_UNLIMITED.search(chunk_text) else "sole discretion"
            triggered.append((
                92,
                f"Indemnity clause contains '{matched_term}' — "
                "scope of liability is unbounded or subject to one party's unilateral judgment.",
            ))
            logger.info("Rule 3 triggered: indemnity with '%s'", matched_term)

    if not triggered:
        return classification

    best_score, best_rationale = max(triggered, key=lambda x: x[0])

    classification.risk_score = best_score
    classification.risk_level = _score_to_level(best_score)
    classification.risk_rationale = (
        f"[RULE OVERRIDE] {best_rationale} "
        f"(LLM original: {classification.risk_rationale})"
    )

    logger.info(
        "Hardcoded rules escalated clause to risk_level=%s score=%d",
        classification.risk_level, best_score,
    )
    return classification


def _score_to_level(score: int) -> str:
    """Convert a 0-100 risk score to a risk level string.

    Args:
        score: Integer risk score in [0, 100].

    Returns:
        One of ``"low"``, ``"medium"``, or ``"high"``.
    """
    if score <= 33:
        return "low"
    if score <= 66:
        return "medium"
    return "high"
