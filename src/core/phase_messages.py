"""Mapeo determinístico de tool calls del agente a frases humanas.

Cuando `/chat/stream` itera los eventos de LangGraph, traduce cada tool call a
una frase en español que se envía al cliente como evento `phase` del SSE. Esto
abstrae la implementación (nombres de tools, servers MCP, JSONs) y le da al
usuario una sensación de progreso.

Reglas:
- `None` o falta de entrada → no se emite fase (silencio mejor que ruido).
- El llamador es responsable de deduplicar fases repetidas.
"""

from __future__ import annotations

from typing import Optional

# Key: nombre de la tool tal cual la expone el server MCP (o la tool local).
_TOOL_PHRASES: dict[str, str] = {
    # stockear
    "list_stock_products": "Revisando tu stock…",
    "update_quantity_to_product_stock": "Actualizando cantidades…",
    "create_missing_stock_list": "Armando la lista de faltantes…",
    "search_discounts": "Buscando descuentos…",
    "compare_product_prices": "Comparando precios entre supermercados…",
    "list_shopping_list": "Revisando tu lista de compras…",
    "add_to_shopping_list": "Anotando en la lista de compras…",
    "remove_from_shopping_list": "Tachando de la lista de compras…",
    "clear_shopping_list": "Vaciando la lista de compras…",
    "search_shopping_list_in_shops": "Buscando tu lista en los supermercados…",
    # poke-collection
    "search_best_pokeball_for_pokemon": "Buscando pokébolas…",
    "search_best_pokeballs_for_evolution_line": "Buscando pokébolas de la línea evolutiva…",
    "list_pokemon_forms": "Identificando el Pokémon…",
    "search_pokemon": "Buscando información del Pokémon…",
    "search_pokemon_evolutions": "Trazando la línea evolutiva…",
    "list_user_collections": "Buscando tus colecciones…",
    "search_pokemon_in_collection": "Revisando tu colección…",
    "search_go_hundos": "Revisando tus 100 de GO…",
    "update_go_hundo_status": "Marcando el 100 en tu colección de GO…",
    # pokemon-go
    "get_raid_catch_cp": "Calculando el CP de captura…",
    "get_current_raid_bosses": "Buscando las incursiones activas…",
    "check_raid_catch_cp": "Chequeando los IV de esa captura…",
    "find_pokemon": "Identificando el Pokémon…",
    "get_raid_tiers": "Repasando los tiers de incursión…",
    # sv-sandwich
    "build_sandwich": "Armando tu sandwich con poderes…",
    "find_recipes": "Buscando recetas del juego…",
    "find_meals": "Buscando dónde comprar el poder…",
    "list_ingredients": "Revisando los ingredientes…",
    "get_ingredient": "Mirando el detalle del ingrediente…",
    "list_meal_powers_and_types": "Chequeando poderes y tipos…",
    # movie-fetch
    "buscar": "Buscando opciones para descargar…",
    "descargar": "Arrancando la descarga…",
    "estado": "Revisando tus descargas…",
    "cancelar": "Cancelando la descarga…",
    "biblioteca": "Revisando tu biblioteca de Jellyfin…",
    "eliminar": "Eliminando de Jellyfin…",
    # portfolio
    "add_expense": "Anotando el gasto…",
    # finance (tools locales hasta que exista su MCP)
    "prepare_money_request": "Armando tu pedido de plata…",
    "submit_money_request": "Enviando pedido a VELC…",
    "prepare_arca_billing": "Preparando la factura…",
    "submit_arca_billing": "Emitiendo factura en ARCA…",
    "query_arca_billing": "Consultando facturación en ARCA…",
    "get_current_time": "Consultando la hora actual…",
}

# Frase que se emite justo antes del primer token de la respuesta final, una vez
# que las tools terminaron su trabajo.
FINAL_PHRASE = "Enriqueciendo respuesta…"


def phrase_for_tool(tool_name: Optional[str]) -> Optional[str]:
    if not tool_name:
        return None
    return _TOOL_PHRASES.get(tool_name)
