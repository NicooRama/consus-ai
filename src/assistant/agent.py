"""El agente único de Consus.

Reemplaza al supervisor + sub-agentes: un solo LLM con todas las tools de los
servidores MCP (más las tools locales de finance, hasta que exista su MCP).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain.agents import create_agent
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

from assistant.prompt import SYSTEM_PROMPT
from core import mcp
from core.config import config
from core.langfuse_client import get_langfuse_handler
from core.tool_overrides import apply_local_overrides
from core.usage_tracker import TokenUsageTracker

logger = logging.getLogger("consus-ai")


def _local_tools() -> list[BaseTool]:
    """Tools que todavía no viven en un MCP.

    Finance sigue siendo local: cuando exista su server MCP, alcanza con setear
    `FINANCE_MCP_URL` y borrar esta función junto al módulo `finance/`.
    """
    if config.mcp["finance"]["url"]:
        return []

    from finance.mock_service import MockFinanceService
    from finance.service import FinanceService
    from finance.tools import FinanceToolkit

    service = (
        MockFinanceService()
        if config.finance.get("mock")
        else FinanceService(
            base_url=config.finance["base_url"],
            api_key=config.finance["api_key"],
        )
    )
    return FinanceToolkit(service).get_tools()


def _build_llm() -> ChatOpenAI:
    callbacks = [TokenUsageTracker("consus")]
    langfuse_handler = get_langfuse_handler()
    if langfuse_handler is not None:
        callbacks.append(langfuse_handler)

    return ChatOpenAI(
        model=config.openai_model,
        api_key=config.openai_api_key,
        temperature=0,
        streaming=True,
        model_kwargs={
            "stream_options": {"include_usage": True},
            "parallel_tool_calls": False,
        },
        callbacks=callbacks,
    )


async def build_agent(
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    tools: list[BaseTool] | None = None,
):
    """Compila el agente. `tools` permite inyectar tools falsas en tests."""
    if tools is None:
        tools = apply_local_overrides(await mcp.load_tools()) + _local_tools()

    logger.info("Agente armado con %d tools: %s", len(tools), ", ".join(t.name for t in tools))

    return create_agent(
        model=_build_llm(),
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer or InMemorySaver(),
    )
