"""Langfuse client + LangChain callback handler.

Tracing is enabled when LANGFUSE_SECRET_KEY, LANGFUSE_PUBLIC_KEY and
LANGFUSE_BASE_URL (or LANGFUSE_HOST) are all set. Otherwise the helpers
return None / no-op and the agents run untraced.

Use `trace_request(...)` as an async context manager to group every LLM call
inside a single request into one Langfuse trace.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

from core.config import config

logger = logging.getLogger("langfuse")

_client = None
_handler = None
_initialized = False


def _init() -> None:
    global _client, _handler, _initialized
    if _initialized:
        return
    _initialized = True

    cfg = config.langfuse
    if not (cfg["secret_key"] and cfg["public_key"] and cfg["host"]):
        logger.info("Langfuse disabled (missing credentials)")
        return

    try:
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler

        _client = Langfuse(
            secret_key=cfg["secret_key"],
            public_key=cfg["public_key"],
            host=cfg["host"],
        )
        _handler = CallbackHandler()

        auth_ok = _client.auth_check()
        if auth_ok:
            logger.info("Langfuse enabled and authenticated at %s", cfg["host"])
        else:
            logger.warning("Langfuse init succeeded but auth_check returned False — check credentials")
    except Exception as e:
        logger.warning("Langfuse init failed: %s", e)
        _client = None
        _handler = None


def startup_check() -> str:
    """Return a human-readable status string; logs the result. Call once at startup."""
    _init()
    if not (config.langfuse["secret_key"] and config.langfuse["public_key"] and config.langfuse["host"]):
        status = "disabled (no credentials)"
    elif _client is None:
        status = "error (init failed — check logs)"
    else:
        try:
            ok = _client.auth_check()
            status = f"ok ({config.langfuse['host']})" if ok else "error (auth_check failed — wrong keys?)"
        except Exception as e:
            status = f"error ({e})"
    logger.info("Langfuse status: %s", status)
    return status


def get_langfuse_handler() -> Optional[object]:
    """Return the shared Langfuse LangChain callback, or None if disabled."""
    _init()
    return _handler


def get_langfuse_client() -> Optional[Any]:
    """Return the shared Langfuse client, or None if disabled."""
    _init()
    return _client


@asynccontextmanager
async def trace_request(
    name: str,
    *,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    input: Any = None,
) -> AsyncIterator[Any]:
    """Group every LLM/tool call inside the `async with` block under one Langfuse trace.

    The LangChain `CallbackHandler` picks up the active OpenTelemetry span, so
    callers don't need to thread anything through — every agent invocation that
    uses our shared handler will be nested.

    Yields the active span (or None if tracing is disabled) so the caller can
    `.update(output=...)` it before exit. No-op when Langfuse is not configured.
    """
    _init()
    if _client is None:
        yield None
        return

    from langfuse import propagate_attributes

    with _client.start_as_current_observation(
        name=name, as_type="agent", input=input
    ) as span:
        with propagate_attributes(session_id=session_id, user_id=user_id):
            try:
                yield span
            except Exception as e:
                span.update(level="ERROR", status_message=str(e))
                raise


def flush() -> None:
    """Flush pending Langfuse events (call on shutdown)."""
    _init()
    if _client is not None:
        try:
            _client.flush()
        except Exception as e:
            logger.warning("Langfuse flush failed: %s", e)
