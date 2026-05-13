"""Shared helpers to invoke the supervisor agent with Langfuse tracing.

All entry points (HTTP API, CLI, voice) go through here so trace/session wiring
lives in exactly one place. Each call to `run_supervisor` / `stream_supervisor`
opens one Langfuse trace and tags it with the given `session_id`.
"""
from __future__ import annotations

import logging
from typing import Any, AsyncIterator, Optional, Tuple

from core.config import config
from core.langfuse_client import trace_request

logger = logging.getLogger("consus-ai")


def _run_config(session_id: str) -> dict:
    return {
        "configurable": {"thread_id": session_id},
        "recursion_limit": config.agent["recursion_limit"],
    }


async def _stream_updates(supervisor: Any, user_input: str, run_config: dict) -> Optional[Any]:
    """Drive supervisor.astream(stream_mode='updates') and log each step. Returns the final message."""
    final_message = None
    async for update in supervisor.astream(
        {"messages": [{"role": "user", "content": user_input}]},
        run_config,
        stream_mode="updates",
    ):
        for node, payload in update.items():
            messages = payload.get("messages", []) if isinstance(payload, dict) else []
            for msg in messages:
                final_message = msg
                for tc in getattr(msg, "tool_calls", None) or []:
                    logger.info("[%s] tool_call → %s(%s)", node, tc.get("name"), tc.get("args"))
                tool_name = getattr(msg, "name", None)
                content = getattr(msg, "content", "")
                if tool_name and content:
                    logger.info("[%s] tool_result %s → %s", node, tool_name, content)
                elif content and not getattr(msg, "tool_calls", None):
                    logger.info("[%s] assistant → %s", node, content)
    return final_message


async def run_supervisor(
    supervisor: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat",
) -> Tuple[Optional[Any], str]:
    """Invoke the supervisor inside a single Langfuse trace.

    Returns `(final_message, text)`. `final_message` is the last LangChain message
    object (useful for printing); `text` is its `.content` as a plain string.
    """
    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        final_message = await _stream_updates(supervisor, user_input, _run_config(session_id))
        text = getattr(final_message, "content", "") if final_message else ""
        if span is not None:
            span.update(output=text)
    return final_message, text


async def stream_supervisor(
    supervisor: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat-stream",
) -> AsyncIterator[str]:
    """Stream supervisor output chunks inside a single Langfuse trace."""
    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        collected: list[str] = []
        async for chunk, metadata in supervisor.astream(
            {"messages": [{"role": "user", "content": user_input}]},
            _run_config(session_id),
            stream_mode="messages",
        ):
            node = (metadata or {}).get("langgraph_node", "")
            if node != "supervisor":
                continue
            content = getattr(chunk, "content", "")
            if not content:
                continue
            if getattr(chunk, "tool_calls", None):
                continue
            collected.append(content)
            yield content
        if span is not None:
            span.update(output="".join(collected))
