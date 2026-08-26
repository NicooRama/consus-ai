"""Carga de tools desde los servidores MCP configurados.

Este es el único lugar del proyecto que sabe que las capacidades del asistente
viven en servidores MCP remotos. El agente recibe una lista plana de
`BaseTool` y no distingue de qué server viene cada una.

Un server con `url` vacía en `config.mcp` queda deshabilitado: no se conecta ni
se reporta como caído.
"""
from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from core.config import config

logger = logging.getLogger("consus-ai")

_client: Optional[MultiServerMCPClient] = None


def _connections() -> dict[str, dict]:
    return {
        name: {
            "transport": "streamable_http",
            "url": cfg["url"],
            "headers": cfg["headers"] or None,
            "timeout": config.mcp_timeout,
            "sse_read_timeout": config.mcp_timeout,
        }
        for name, cfg in config.enabled_mcp_servers().items()
    }


def get_client() -> Optional[MultiServerMCPClient]:
    """Cliente MCP compartido. `None` si no hay ningún server configurado."""
    global _client
    if _client is None:
        connections = _connections()
        if not connections:
            return None
        _client = MultiServerMCPClient(connections)
    return _client


async def load_tools() -> list[BaseTool]:
    """Carga las tools de todos los servers MCP habilitados.

    Si un server no responde se loguea el error y se sigue con el resto: un
    MCP caído degrada al asistente, no lo tira abajo.
    """
    client = get_client()
    if client is None:
        logger.warning("No hay servidores MCP configurados")
        return []

    tools: list[BaseTool] = []
    for name in config.enabled_mcp_servers():
        try:
            server_tools = await client.get_tools(server_name=name)
        except Exception as e:
            logger.error("MCP %s: no se pudieron cargar las tools — %s", name, e)
            continue
        logger.info(
            "MCP %s: %d tools (%s)",
            name,
            len(server_tools),
            ", ".join(t.name for t in server_tools),
        )
        tools.extend(server_tools)
    return tools


async def ping() -> dict[str, bool]:
    """Estado de cada server MCP habilitado, para el endpoint /health."""
    client = get_client()
    if client is None:
        return {}

    status: dict[str, bool] = {}
    for name in config.enabled_mcp_servers():
        try:
            await client.get_tools(server_name=name)
            status[name] = True
        except Exception as e:
            logger.warning("MCP %s unreachable: %s", name, e)
            status[name] = False
    return status
