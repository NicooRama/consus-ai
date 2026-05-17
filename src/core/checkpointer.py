"""Factory for the LangGraph checkpointer.

Returns a Mongo-backed `MongoDBSaver` when MONGO_URL is configured and
reachable, otherwise falls back to `InMemorySaver` so dev / CLI flows keep
working without Mongo.

The MongoDB checkpointer ships only in a sync flavour (langgraph-checkpoint-
mongodb uses pymongo). Its async methods are run_in_executor wrappers, which
is fine for FastAPI — that's what LangGraph calls internally.
"""
from __future__ import annotations

import logging
from typing import Optional, Tuple

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

from core.config import config

logger = logging.getLogger("consus-ai")


def build_checkpointer() -> Tuple[BaseCheckpointSaver, Optional[object]]:
    """Build the checkpointer for the supervisor graph.

    Returns `(checkpointer, mongo_client_or_none)`. The caller owns the
    returned MongoClient and should `.close()` it on shutdown. Returns
    `(InMemorySaver(), None)` when Mongo is not configured or unreachable.
    """
    url = config.mongo["url"]
    if not url:
        logger.info("LangGraph checkpointer: in-memory (MONGO_URL not set)")
        return InMemorySaver(), None

    try:
        from langgraph.checkpoint.mongodb import MongoDBSaver
        from pymongo import MongoClient

        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        # Force a round-trip so unreachable hosts fail fast (instead of on first write).
        client.admin.command("ping")
        saver = MongoDBSaver(client, db_name=config.mongo["db"])
        logger.info(
            "LangGraph checkpointer: MongoDB (db=%s)", config.mongo["db"]
        )
        return saver, client
    except Exception as e:
        logger.warning(
            "Mongo checkpointer unavailable, falling back to in-memory: %s", e
        )
        return InMemorySaver(), None
