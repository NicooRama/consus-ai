"""Adaptadores locales sobre las tools del MCP de stockear.

`list_stock_products` del MCP no filtra por nombre: siempre devuelve el stock
completo. Como las tarjetas de la app se derivan del resultado de la tool, eso
hace que preguntar "cuántas cocas tengo" pinte las 29 tarjetas del stock entero
para hablar de dos productos.

Acá la envolvemos para aceptar un `search` y recortar el resultado del lado del
cliente. El filtrado es Python puro: el LLM sólo aporta el término de búsqueda,
que es lo único que el MCP no puede saber. Si algún día el server expone su
propio `search`, este módulo desaparece.
"""
from __future__ import annotations

import json
import logging
import unicodedata
from typing import Literal, Optional

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from core.tool_events import tool_text

logger = logging.getLogger("consus-ai")

LIST_STOCK_PRODUCTS = "list_stock_products"

# Espeja el enum del schema del MCP.
StockLevel = Literal["none", "low", "full", "extra"]

_SEARCH_DESCRIPTION = (
    "OPCIONAL pero MUY recomendado. Nombre (o parte del nombre) del producto por "
    'el que pregunta el usuario: "coca", "papel higienico", "fernet". Filtra el '
    "listado a los productos que coinciden. Usalo SIEMPRE que el usuario pregunte "
    "por productos concretos, y también antes de modificar una cantidad, para "
    "resolver el `product_id`. Omitilo SOLO cuando pidan el stock completo "
    "('listame todo', 'qué tengo')."
)

_SEARCH_NOTE = (
    "\n\nUsá `search` para acotar el listado a los productos que le interesan al "
    "usuario: sin él se devuelve el stock completo."
)


_STOCK_LEVEL_DESCRIPTION = (
    "OPCIONAL. Omitilo salvo que el usuario pida explícitamente un nivel: "
    '"none" (sin stock), "low" (por debajo de la cantidad deseada), '
    '"full" (llegó a la cantidad deseada), "extra" (tiene de más).'
)


class ListStockProductsInput(BaseModel):
    search: Optional[str] = Field(default=None, description=_SEARCH_DESCRIPTION)
    stock_level: Optional[StockLevel] = Field(
        default=None, description=_STOCK_LEVEL_DESCRIPTION
    )


def _normalize(text: str) -> str:
    """Minúsculas y sin acentos, para que "maní" matchee "mani"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def filter_products(products: list[dict], search: Optional[str]) -> list[dict]:
    """Productos cuyo nombre coincide con `search`.

    Primero exige que aparezcan TODOS los términos ("coca cola" no trae el
    fernet). Si eso no deja nada, alcanza con que aparezca alguno: "agua
    mineral" no matchea "Agua Sin Gas De Mesa" por "mineral", pero sí por
    "agua", y mostrar candidatos es mejor que no mostrar nada.
    """
    terms = [t for t in _normalize(search or "").split() if t]
    if not terms:
        return products

    def name_of(product: dict) -> str:
        return _normalize(str(product.get("name", "")))

    every = [p for p in products if all(t in name_of(p) for t in terms)]
    if every:
        return every
    return [p for p in products if any(t in name_of(p) for t in terms)]


def _wrap_list_stock_products(inner: BaseTool) -> BaseTool:
    async def list_stock_products(
        search: Optional[str] = None,
        stock_level: Optional[StockLevel] = None,
    ) -> str:
        raw = await inner.ainvoke({} if stock_level is None else {"stock_level": stock_level})
        text = tool_text(raw)
        if not text:
            return "[]"
        try:
            products = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            # Un error del backend viene como texto plano: pasalo tal cual para
            # que el agente lo pueda reportar.
            return text
        if not isinstance(products, list):
            return text

        filtered = filter_products(products, search)
        if search:
            logger.info(
                "[list_stock_products] search=%r → %d de %d productos",
                search,
                len(filtered),
                len(products),
            )
        return json.dumps(filtered, ensure_ascii=False)

    return StructuredTool.from_function(
        coroutine=list_stock_products,
        name=inner.name,
        description=(inner.description or "") + _SEARCH_NOTE,
        args_schema=ListStockProductsInput,
    )


def apply_local_overrides(tools: list[BaseTool]) -> list[BaseTool]:
    """Reemplaza las tools del MCP que necesitan un adaptador local."""
    return [
        _wrap_list_stock_products(tool) if tool.name == LIST_STOCK_PRODUCTS else tool
        for tool in tools
    ]
