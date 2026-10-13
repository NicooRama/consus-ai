"""Adaptadores locales sobre las tools que llegan de los MCP.

Cada dominio expone su propio `apply_local_overrides`; acá se encadenan. Un
override existe sólo cuando el server MCP no puede resolver algo que este
cliente necesita (filtrar por nombre, recortar un payload ruidoso). Si el
server incorpora esa capacidad, el override se borra y no cambia nada más.
"""
from __future__ import annotations

from langchain_core.tools import BaseTool

from movie_fetch.tools import apply_local_overrides as _movie_fetch
from poke_collection.tools import apply_local_overrides as _poke_collection
from stockear.tools import apply_local_overrides as _stockear

_OVERRIDES = (_stockear, _poke_collection, _movie_fetch)


def apply_local_overrides(tools: list[BaseTool]) -> list[BaseTool]:
    for override in _OVERRIDES:
        tools = override(tools)
    return tools
