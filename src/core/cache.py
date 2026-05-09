"""Shared Redis cache utilities."""
import json
import logging
from typing import Any, Optional

import redis.asyncio as aioredis

from core.config import config

logger = logging.getLogger("consus-ai")

_redis: Optional[aioredis.Redis] = None
_redis_disabled: bool = False


async def check_redis() -> bool:
    """Ping Redis to verify it's online.

    Returns True if Redis is configured and responding, False otherwise.
    Does not raise — Redis is optional, callers should treat False as "cache disabled".
    """
    url = config.redis["url"]
    if not url:
        logger.info("Redis disabled (REDIS_URL not set)")
        return False
    try:
        client = aioredis.from_url(url, decode_responses=True)
        await client.ping()
        await client.aclose()
        return True
    except Exception as e:
        logger.warning(f"Redis unreachable at {url}: {e}")
        return False


async def get_redis_client() -> Optional[aioredis.Redis]:
    """Lazily get a shared Redis client.

    Returns None if Redis is not configured or the first connection attempt fails.
    Once the connection has failed, subsequent calls short-circuit to None until
    process restart (avoids hammering an unavailable Redis on every cache op).
    """
    global _redis, _redis_disabled
    if _redis_disabled:
        return None
    if not config.redis["url"]:
        _redis_disabled = True
        return None
    if _redis is None:
        try:
            _redis = aioredis.from_url(config.redis["url"], decode_responses=True)
            await _redis.ping()
            logger.info("Redis cache connected")
        except Exception as e:
            logger.warning(f"Redis unavailable, caching disabled: {e}")
            _redis = None
            _redis_disabled = True
            return None
    return _redis


async def cache_get(key: str) -> Optional[Any]:
    """Read a JSON-encoded value from Redis. Returns None on miss or any error."""
    client = await get_redis_client()
    if client is None:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw else None
    except Exception as e:
        logger.warning(f"Cache get failed for {key}: {e}")
        return None


async def cache_set(key: str, value: Any, ttl: int) -> None:
    """Write a JSON-encoded value to Redis with the given TTL (seconds)."""
    client = await get_redis_client()
    if client is None:
        return
    try:
        await client.set(key, json.dumps(value), ex=ttl)
    except Exception as e:
        logger.warning(f"Cache set failed for {key}: {e}")


async def cache_invalidate(*keys: str) -> None:
    """Delete one or more keys from Redis."""
    client = await get_redis_client()
    if client is None:
        return
    try:
        await client.delete(*keys)
    except Exception as e:
        logger.warning(f"Cache invalidate failed: {e}")
