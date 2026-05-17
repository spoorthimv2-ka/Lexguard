"""
Redis sliding-window rate limiter.

Provides a ``RateLimiter`` FastAPI dependency class and a
``rate_limit`` decorator for route functions.

Algorithm: Lua-script-based sliding window on Redis sorted sets.
    - Key: ``rate:{user_id}``
    - Each request adds a timestamp score.
    - Entries older than the window are pruned atomically.
    - If remaining count == 0 → raise HTTP 429 with Retry-After header.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from app.auth.deps import get_current_user
from app.core.security import get_redis
from app.db.models import User

logger = logging.getLogger(__name__)

# Default: 100 requests per 60-second sliding window
DEFAULT_LIMIT = 100
DEFAULT_WINDOW_SECONDS = 60

# Lua script: atomic sliding-window count + add
_SLIDING_WINDOW_LUA = """
local key     = KEYS[1]
local now     = tonumber(ARGV[1])
local window  = tonumber(ARGV[2])
local limit   = tonumber(ARGV[3])
local jitter  = tostring(now) .. tostring(math.random(1, 1000000))

-- Remove timestamps outside the window
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)

-- Count requests in the current window
local count = redis.call('ZCARD', key)

if count >= limit then
    -- Return the oldest timestamp so the caller can compute Retry-After
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    return {0, tonumber(oldest[2] or now)}
end

-- Record this request
redis.call('ZADD', key, now, jitter)
redis.call('EXPIRE', key, window + 1)
return {1, now + window}
"""


async def _check_rate_limit(
    user_id: str,
    limit: int = DEFAULT_LIMIT,
    window: int = DEFAULT_WINDOW_SECONDS,
) -> None:
    """Enforce sliding-window rate limit for a user.

    Args:
        user_id: The user's UUID string used as the Redis key suffix.
        limit: Maximum number of requests allowed in the window.
        window: Window size in seconds.

    Raises:
        HTTPException 429: If the rate limit is exceeded.
    """
    try:
        redis = await get_redis()
        key = f"rate:{user_id}"
        now_ms = int(time.time() * 1000)
        window_ms = window * 1000

        result = await redis.eval(
            _SLIDING_WINDOW_LUA,
            1,
            key,
            now_ms,
            window_ms,
            limit,
        )

        allowed, boundary = int(result[0]), int(result[1])
        if not allowed:
            retry_after = max(1, (boundary - now_ms) // 1000)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Retry after {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    except HTTPException:
        raise
    except Exception as exc:
        # Redis unavailable → fail open (log, don't block the request)
        logger.warning("Rate limiter Redis error (fail-open): %s", exc)


class RateLimiter:
    """FastAPI dependency class for per-user rate limiting.

    Usage::

        @router.post("/upload", dependencies=[Depends(RateLimiter())])
        async def upload(...): ...

    Or with custom limits::

        @router.post("/chat", dependencies=[Depends(RateLimiter(limit=20, window=60))])
        async def chat(...): ...
    """

    def __init__(
        self,
        limit: int = DEFAULT_LIMIT,
        window: int = DEFAULT_WINDOW_SECONDS,
    ) -> None:
        self.limit = limit
        self.window = window

    async def __call__(
        self,
        request: Request,
        current_user: User = Depends(get_current_user),
    ) -> None:
        """Check and enforce the rate limit for the current user.

        Args:
            request: The incoming FastAPI request (unused directly).
            current_user: Authenticated user resolved by ``get_current_user``.

        Raises:
            HTTPException 429: If the user has exceeded their request quota.
        """
        await _check_rate_limit(
            user_id=str(current_user.id),
            limit=self.limit,
            window=self.window,
        )


# Convenience pre-built instances
standard_rate_limit = RateLimiter(limit=100, window=60)
chat_rate_limit = RateLimiter(limit=20, window=60)
upload_rate_limit = RateLimiter(limit=10, window=60)
admin_rate_limit = RateLimiter(limit=200, window=60)
