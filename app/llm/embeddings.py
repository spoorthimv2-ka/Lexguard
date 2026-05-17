"""
Google AI Studio embeddings via the new google-genai SDK.

Uses text-embedding-004 (768-dim) for all clause and document embeddings.
Batches up to 100 texts per API call per SDK limits.
"""

from __future__ import annotations

import logging
from typing import List

import numpy as np
from google import genai
from google.genai import types

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

EMBEDDING_DIM = 768       # text-embedding-004 output dimension
MAX_BATCH_SIZE = 100      # Google AI Studio limit per embed_content call


def _get_client() -> genai.Client:
    """Return a configured Google GenAI client."""
    return genai.Client(api_key=settings.GOOGLE_AI_STUDIO_API_KEY)


def _embed_batch(client: genai.Client, texts: list[str]) -> list[list[float]]:
    """Embed one batch (≤100 texts) and return a list of float vectors."""
    response = client.models.embed_content(
        model=settings.GEMINI_EMBEDDING_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
    )
    # response.embeddings is a list of ContentEmbedding objects
    return [list(emb.values) for emb in response.embeddings]


def embed_texts(texts: List[str]) -> np.ndarray:
    """
    Embed a list of texts with Gemini text-embedding-004.

    Args:
        texts: Strings to embed. Empty strings are replaced with a single space
               to avoid API errors.

    Returns:
        np.ndarray of shape (len(texts), 768), dtype float32.

    Raises:
        ValueError: If the returned embedding shape is unexpected.
    """
    if not texts:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)

    client = _get_client()
    sanitized = [t if t.strip() else " " for t in texts]
    vectors: list[list[float]] = []

    for start in range(0, len(sanitized), MAX_BATCH_SIZE):
        batch = sanitized[start : start + MAX_BATCH_SIZE]
        try:
            vectors.extend(_embed_batch(client, batch))
        except Exception as exc:
            logger.error(
                "Gemini embed_content failed for batch [%d:%d]: %s",
                start, start + len(batch), exc,
            )
            # Return zero vectors for the failed batch so the pipeline can continue
            vectors.extend([[0.0] * EMBEDDING_DIM] * len(batch))

    array = np.array(vectors, dtype=np.float32)
    if array.ndim != 2 or array.shape[1] != EMBEDDING_DIM:
        raise ValueError(
            f"Expected Gemini embeddings shape (n, {EMBEDDING_DIM}), got {array.shape}"
        )
    return array
