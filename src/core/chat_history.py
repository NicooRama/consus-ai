"""Custom chat history persistence.

Independent from the LangGraph checkpointer: this stores a flat, append-only
log of user/assistant turns in the `chat_messages` collection so we can serve
it to UIs / analytics without reconstructing it from graph state.

All operations fail-soft — if Mongo is unconfigured or unreachable, writes are
silently skipped (a warning is logged once via core/mongo.py).

Document shape:
    {
        session_id: str,
        role: "user" | "assistant",
        content: str,
        trace_name: str,        # e.g. "chat", "chat-stream", "cli-chat"
        created_at: datetime,   # UTC
    }
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Optional

from core.mongo import get_db

logger = logging.getLogger("consus-ai")

_COLLECTION = "chat_messages"
_indexes_ready = False
_indexes_lock = asyncio.Lock()


async def _ensure_indexes() -> None:
    global _indexes_ready
    if _indexes_ready:
        return
    async with _indexes_lock:
        if _indexes_ready:
            return
        db = await get_db()
        if db is None:
            return
        try:
            await db[_COLLECTION].create_index(
                [("session_id", 1), ("created_at", 1)]
            )
            _indexes_ready = True
        except Exception as e:
            logger.warning("chat_history index creation failed: %s", e)


async def record_message(
    session_id: str,
    role: str,
    content: str,
    *,
    trace_name: str = "chat",
    blocks: Optional[List[dict]] = None,
) -> None:
    """Append a single message to the chat history. No-op if Mongo is off.

    Pass `blocks` for assistant turns that emit UI blocks instead of (or in
    addition to) plain text. Stored as-is and replayed by `get_history`.
    """
    if not content and not blocks:
        return
    db = await get_db()
    if db is None:
        return
    await _ensure_indexes()
    doc = {
        "session_id": session_id,
        "role": role,
        "content": content,
        "trace_name": trace_name,
        "created_at": datetime.now(timezone.utc),
    }
    if blocks:
        doc["blocks"] = blocks
    try:
        await db[_COLLECTION].insert_one(doc)
    except Exception as e:
        logger.warning("chat_history insert failed (session=%s): %s", session_id, e)


async def get_history(session_id: str, *, limit: Optional[int] = None) -> List[dict]:
    """Return messages for a session in chronological order. Empty list if Mongo is off."""
    db = await get_db()
    if db is None:
        return []
    try:
        cursor = (
            db[_COLLECTION]
            .find({"session_id": session_id}, projection={"_id": False})
            .sort("created_at", 1)
        )
        if limit is not None:
            cursor = cursor.limit(limit)
        return [doc async for doc in cursor]
    except Exception as e:
        logger.warning("chat_history fetch failed (session=%s): %s", session_id, e)
        return []


async def list_sessions() -> List[dict]:
    """Summarise every session present in `chat_messages`.

    Each entry: `{session_id, title, last_message_at, message_count}` where
    `title` is the first user message in the session (falls back to session_id
    when no user message exists). Sorted by most recently active first.
    Empty list if Mongo is off.
    """
    db = await get_db()
    if db is None:
        return []
    pipeline = [
        {"$sort": {"created_at": 1}},
        {
            "$group": {
                "_id": "$session_id",
                "first_user_message": {
                    "$first": {
                        "$cond": [{"$eq": ["$role", "user"]}, "$content", None]
                    }
                },
                "last_message_at": {"$last": "$created_at"},
                "message_count": {"$sum": 1},
            }
        },
        {"$sort": {"last_message_at": -1}},
    ]
    try:
        results = []
        async for doc in db[_COLLECTION].aggregate(pipeline):
            session_id = doc["_id"]
            results.append(
                {
                    "session_id": session_id,
                    "title": doc.get("first_user_message") or session_id,
                    "last_message_at": doc["last_message_at"],
                    "message_count": doc["message_count"],
                }
            )
        return results
    except Exception as e:
        logger.warning("chat_history list_sessions failed: %s", e)
        return []


async def delete_session(session_id: str) -> int:
    """Delete every message for `session_id`. Returns count deleted (0 if Mongo off)."""
    db = await get_db()
    if db is None:
        return 0
    try:
        result = await db[_COLLECTION].delete_many({"session_id": session_id})
        return result.deleted_count
    except Exception as e:
        logger.warning("chat_history delete failed (session=%s): %s", session_id, e)
        return 0
