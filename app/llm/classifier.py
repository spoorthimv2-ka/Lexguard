"""Clause classifier powered only by Groq."""

from __future__ import annotations

import asyncio
import json
import logging

from groq import AsyncGroq, RateLimitError
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

CLAUSE_CATEGORIES = [
    "Indemnity",
    "Termination",
    "Limitation of Liability",
    "IP Assignment",
    "Arbitration",
    "Payment",
    "Confidentiality",
    "Governing Law",
    "Auto-Renewal",
    "Non-Compete",
    "Other",
    "Unknown",
]

SYSTEM_PROMPT = """You are a senior legal risk analyst. Return ONLY valid JSON with these exact keys:
{
  "clause_category": "Indemnity | Termination | Limitation of Liability | IP Assignment | Arbitration | Payment | Confidentiality | Governing Law | Auto-Renewal | Non-Compete | Other | Unknown",
  "risk_level": "low | medium | high",
  "risk_score": 0,
  "risk_rationale": "one or two concise sentences explaining the risk",
  "plain_summary": "one concise plain-English summary"
}
The risk_score must be an integer from 0 to 100. No markdown, no prose outside JSON."""


class ClauseClassification(BaseModel):
    clause_category: str = Field(..., min_length=1)
    risk_level: str = Field(..., min_length=1)
    risk_score: int = Field(..., ge=0, le=100)
    risk_rationale: str = Field(..., min_length=1)
    plain_summary: str = Field(..., min_length=1)

    @field_validator("clause_category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        value = value.strip()
        return value if value in CLAUSE_CATEGORIES else "Unknown"

    @field_validator("risk_level")
    @classmethod
    def validate_risk_level(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in ("low", "medium", "high"):
            raise ValueError("risk_level must be low, medium, or high")
        return normalized

    def enforce_score_level_consistency(self) -> None:
        if self.risk_score <= 33:
            self.risk_level = "low"
        elif self.risk_score <= 66:
            self.risk_level = "medium"
        else:
            self.risk_level = "high"


def _default_classification() -> ClauseClassification:
    return ClauseClassification(
        risk_level="medium",
        risk_score=50,
        clause_category="Unknown",
        risk_rationale="Classification unavailable",
        plain_summary="Manual review required",
    )


def _parse_json(content: str) -> dict:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("json"):
            stripped = stripped[4:]
    return json.loads(stripped.strip())


async def _classify_clause_async(chunk_text: str) -> ClauseClassification:
    client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Clause text:\n\n{chunk_text[:5000]}"},
    ]

    for attempt in range(2):
        try:
            response = await client.chat.completions.create(
                model=settings.GROQ_BASE_MODEL,
                messages=messages,
                temperature=0.1,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            return ClauseClassification(**_parse_json(content))
        except RateLimitError as exc:
            if attempt == 0:
                logger.warning("Groq rate limit hit; retrying once after 2s: %s", exc)
                await asyncio.sleep(2)
                continue
            logger.error("Groq rate limit retry failed: %s", exc)
        except Exception as exc:
            logger.warning("Groq classification attempt %d failed: %s", attempt + 1, exc)

    return _default_classification()


def classify_clause(chunk_text: str) -> ClauseClassification:
    """Classify one clause with Groq, returning a safe default on failure."""
    if not chunk_text or not chunk_text.strip():
        return _default_classification()
    # Groq free tier: 6000 tokens/min on llama-3.3-70b-versatile - pace calls with asyncio.sleep(1) between clauses
    return asyncio.run(_classify_clause_async(chunk_text))
