"""Mapeo determinístico de eventos del grafo del supervisor a frases humanas.

Cuando `/chat/stream` itera los eventos de LangGraph, traduce cada
handoff/tool-call a una frase en español que se envía al cliente como evento
`phase` del SSE. Esto abstrae la implementación (nombres de nodos, tools,
JSONs) y le da al usuario una sensación de progreso.

Reglas:
- `None` o falta de entrada → no se emite fase (silencio mejor que ruido).
- El llamador es responsable de deduplicar fases consecutivas idénticas.
"""

from __future__ import annotations

from typing import Optional

# Frases emitidas cuando el supervisor delega a un sub-agente.
# La key es el nombre del tool de handoff que genera langgraph_supervisor.
_HANDOFF_PHRASES: dict[str, str] = {
    "transfer_to_stockear": "Revisando tu stock…",
    "transfer_to_poke_collection": "Analizando la información de pokemones…",
    "transfer_to_finance": "Preparando tu pedido de plata…",
    "transfer_to_power_sandwiches": "Armando tu sandwich con poderes…",
}

# Frases emitidas cuando un sub-agente invoca una de sus tools.
# Key: (nombre_del_subagente, nombre_de_la_tool).
_TOOL_PHRASES: dict[tuple[str, str], str] = {
    ("stockear", "list_stock_products"): "Listando productos…",
    ("stockear", "update_quantity_to_product_stock"): "Actualizando cantidades…",
    ("poke_collection", "search_best_pokeball_for_pokemon"): "Buscando pokébolas…",
    ("poke_collection", "list_pokemon_forms"): "Identificando el Pokémon…",
    ("poke_collection", "search_pokemon"): "Buscando información del Pokémon…",
    ("poke_collection", "search_pokemon_evolutions"): "Trazando la línea evolutiva…",
    ("poke_collection", "search_best_pokeballs_for_evolution_line"): "Buscando pokébolas de la línea evolutiva…",
    ("finance", "submit_money_request"): "Enviando pedido a VELC…",
    ("finance", "submit_arca_billing"): "Emitiendo factura en ARCA…",
    ("finance", "query_arca_billing"): "Consultando facturación en ARCA…",
    ("finance", "get_current_time"): "Consultando la hora actual…",
    ("power_sandwiches", "create_sandwiches"): "Generando recetas de sandwich…",
}

# Frase que se emite justo antes del primer token de la respuesta final del
# supervisor, una vez que los sub-agentes terminaron su trabajo.
FINAL_PHRASE = "Enriqueciendo respuesta…"


def phrase_for_handoff(tool_name: Optional[str]) -> Optional[str]:
    if not tool_name:
        return None
    return _HANDOFF_PHRASES.get(tool_name)


def phrase_for_tool(agent_name: Optional[str], tool_name: Optional[str]) -> Optional[str]:
    if not agent_name or not tool_name:
        return None
    return _TOOL_PHRASES.get((agent_name, tool_name))
