"""
Security utilities: Redis-backed rate limiting and password hashing.

Rate limiter enforces a sliding-window count of requests per user
(default 100 req/min). Password hashing uses bcrypt via passlib.
"""

from __future__ import annotations

from fastapi import HTTPException, Request, status
from passlib.context import CryptContext
from redis.asyncio import Redis

from app.config import get_settings

settings = get_settings()

# ── Password hashing ───────────────────────────────────────

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    """Hash a plain-text password using bcrypt.

    Args:
        plain: The raw password string.

    Returns:
        The bcrypt hash string.
    """
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain-text password against a bcrypt hash.

    Args:
        plain: The raw password string.
        hashed: The stored bcrypt hash.

    Returns:
        True if the password matches, False otherwise.
    """
    return pwd_context.verify(plain, hashed)


# ── Redis-backed rate limiter ──────────────────────────────

_redis_client: Redis | None = None


async def get_redis() -> Redis:
    """Return a cached async Redis client singleton.

    Lazily initialises the connection on first call.
    """
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
        )
    return _redis_client


async def check_rate_limit(request: Request, user_id: str) -> None:
    """Enforce a per-user sliding-window rate limit via Redis.

    Uses a simple INCR + EXPIRE pattern with a 60-second window.
    If the user exceeds ``RATE_LIMIT_PER_MINUTE`` requests within
    the window, a 429 Too Many Requests error is raised.

    Args:
        request: The incoming FastAPI request (unused but available
                 for IP-based limiting in the future).
        user_id: A unique identifier for the user (typically str(user.id)).

    Raises:
        HTTPException 429: If the rate limit has been exceeded.
    """
    redis = await get_redis()
    key = f"rate_limit:{user_id}"
    window_seconds = 60

    current = await redis.incr(key)

    if current == 1:
        await redis.expire(key, window_seconds)

    if current > settings.RATE_LIMIT_PER_MINUTE:
        ttl = await redis.ttl(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Try again in {ttl} seconds.",
            headers={"Retry-After": str(ttl)},
        )


async def close_redis() -> None:
    """Gracefully close the Redis connection on application shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.close()
        _redis_client = None
