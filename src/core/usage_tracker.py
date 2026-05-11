"""Per-call OpenAI token usage tracker.

Wires into ChatOpenAI via the callbacks= kwarg. Every LLM call writes one line
to logs/openai-usage.log with: agent, model, tokens (in/cached/out), USD cost,
prompt size, last user message, and tool calls produced.

Aggregate offline with grep/awk to find expensive paths.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult


# USD per 1M tokens. Update when OpenAI changes pricing.
PRICING = {
    "gpt-4o-mini":  {"input": 0.15,  "cached_input": 0.075, "output": 0.60},
    "gpt-4o":       {"input": 2.50,  "cached_input": 1.25,  "output": 10.00},
    "gpt-4.1-mini": {"input": 0.40,  "cached_input": 0.10,  "output": 1.60},
    "gpt-4.1":      {"input": 2.00,  "cached_input": 0.50,  "output": 8.00},
    "o4-mini":      {"input": 1.10,  "cached_input": 0.275, "output": 4.40},
}


def _pricing_for(model: str) -> Optional[dict]:
    if not model:
        return None
    if model in PRICING:
        return PRICING[model]
    for key, val in PRICING.items():
        if model.startswith(key):
            return val
    return None


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
) -> float:
    p = _pricing_for(model)
    if p is None:
        return 0.0
    uncached = max(prompt_tokens - cached_tokens, 0)
    return (
        uncached / 1_000_000 * p["input"]
        + cached_tokens / 1_000_000 * p.get("cached_input", p["input"])
        + completion_tokens / 1_000_000 * p["output"]
    )


_logger: Optional[logging.Logger] = None


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    log = logging.getLogger("openai-usage")
    log.propagate = False
    log.setLevel(logging.INFO)
    if not log.handlers:
        log_path = Path(__file__).resolve().parents[2] / "logs" / "openai-usage.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        h = logging.FileHandler(log_path, mode="a", encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        log.addHandler(h)
    _logger = log
    return log


def _last_user_preview(messages) -> str:
    for m in reversed(messages):
        t = (getattr(m, "type", "") or m.__class__.__name__).lower()
        if "human" in t or "user" in t:
            content = getattr(m, "content", "")
            if isinstance(content, str):
                return content[:200]
    return ""


def _msg_chars(messages) -> int:
    total = 0
    for m in messages:
        c = getattr(m, "content", "")
        if isinstance(c, str):
            total += len(c)
    return total


class TokenUsageTracker(BaseCallbackHandler):
    """LangChain callback that logs OpenAI token usage per LLM call."""

    def __init__(self, agent_name: str):
        super().__init__()
        self.agent_name = agent_name
        self._starts: dict[UUID, dict[str, Any]] = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        msgs = messages[0] if messages else []
        self._starts[run_id] = {
            "msgs": len(msgs),
            "chars": _msg_chars(msgs),
            "last_user": _last_user_preview(msgs),
        }

    def on_llm_end(self, response: LLMResult, *, run_id, **kwargs):
        info = self._starts.pop(run_id, {})

        usage = (response.llm_output or {}).get("token_usage") or {}
        if not usage:
            for gens in response.generations:
                for gen in gens:
                    meta = getattr(gen, "generation_info", None) or {}
                    if meta.get("usage"):
                        usage = meta["usage"]
                        break
                if usage:
                    break

        prompt_t = int(usage.get("prompt_tokens") or 0)
        completion_t = int(usage.get("completion_tokens") or 0)
        total_t = int(usage.get("total_tokens") or (prompt_t + completion_t))
        cached_t = int(((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0)

        model = (
            (response.llm_output or {}).get("model_name")
            or kwargs.get("invocation_params", {}).get("model")
            or ""
        )
        cost = estimate_cost_usd(model, prompt_t, completion_t, cached_t)

        tool_calls: list[str] = []
        for gens in response.generations:
            for gen in gens:
                msg = getattr(gen, "message", None)
                if msg is None:
                    continue
                for tc in getattr(msg, "tool_calls", None) or []:
                    name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
                    if name:
                        tool_calls.append(name)

        _get_logger().info(
            "agent=%s model=%s in=%d cached=%d out=%d total=%d cost=$%.6f msgs=%d chars=%d tools=%s last_user=%r",
            self.agent_name,
            model,
            prompt_t,
            cached_t,
            completion_t,
            total_t,
            cost,
            info.get("msgs", 0),
            info.get("chars", 0),
            tool_calls or "-",
            (info.get("last_user") or "")[:160],
        )

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._starts.pop(run_id, None)
