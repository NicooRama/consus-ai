"""Shared MongoDB (motor) async client.

Mongo is optional. When MONGO_URL is empty or the first connection attempt
fails, all helpers short-circuit to no-ops so the API keeps running. Mirrors
the pattern in core/cache.py.

Note: this module owns the *async* motor client used for app-level collections
(e.g. chat_messages). The LangGraph checkpointer uses a separate sync pymongo
client — see core/checkpointer.py.
"""
from __future__ import annotations

import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from core.config import config

logger = logging.getLogger("consus-ai")

_client: Optional[AsyncIOMotorClient] = None
_disabled: bool = False


async def check_mongo() -> bool:
    """Ping Mongo to verify it's online.

    Returns True if Mongo is configured and responding, False otherwise.
    Does not raise — Mongo is optional, callers should treat False as "disabled".
    """
    url = config.mongo["url"]
    if not url:
        logger.info("Mongo disabled (MONGO_URL not set)")
        return False
    try:
        client = AsyncIOMotorClient(url, serverSelectionTimeoutMS=3000)
        await client.admin.command("ping")
        client.close()
        return True
    except Exception as e:
        logger.warning("Mongo unreachable at %s: %s", url, e)
        return False


async def get_mongo_client() -> Optional[AsyncIOMotorClient]:
    """Lazily get a shared async motor client.

    Returns None if Mongo is not configured or the first connection attempt
    fails. Once the connection has failed, subsequent calls short-circuit to
    None until process restart.
    """
    global _client, _disabled
    if _disabled:
        return None
    if not config.mongo["url"]:
        _disabled = True
        return None
    if _client is None:
        try:
            _client = AsyncIOMotorClient(
                config.mongo["url"], serverSelectionTimeoutMS=3000
            )
            await _client.admin.command("ping")
            logger.info("Mongo connected (db=%s)", config.mongo["db"])
        except Exception as e:
            logger.warning("Mongo unavailable, persistence disabled: %s", e)
            _client = None
            _disabled = True
            return None
    return _client


async def get_db() -> Optional[AsyncIOMotorDatabase]:
    """Return the configured Mongo database, or None if disabled."""
    client = await get_mongo_client()
    if client is None:
        return None
    return client[config.mongo["db"]]


async def close_mongo() -> None:
    """Close the shared async motor client (call on shutdown)."""
    global _client
    if _client is not None:
        try:
            _client.close()
        except Exception as e:
            logger.warning("Mongo close failed: %s", e)
        _client = None
