"""Traducción determinística de resultados de tools MCP a SemanticEvents.

Antes cada sub-agente tenía que llamar a una tool `final_response` para emitir
el evento estructurado que la UI necesita. Ahora no hace falta: el resultado de
cada tool es JSON con un shape conocido, así que el mapeo
`tool_name -> SemanticEvent` es puro y no depende de que el LLM se acuerde de
nada.

Una tool que no está en `TOOL_EVENTS` simplemente no genera UI: el agente
responde en texto y listo.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

from core.models import SemanticEvent

logger = logging.getLogger("consus-ai")


# ---------- extractores: JSON crudo de la tool -> lista de dicts del payload ----------

def _as_list(data: Any) -> list[dict]:
    """La tool ya devuelve la lista que la UI necesita."""
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    return [data] if isinstance(data, dict) else []


def _field(name: str) -> Callable[[Any], list[dict]]:
    """La tool devuelve un envelope tipo `{count, returned, <name>: [...]}`."""

    def extract(data: Any) -> list[dict]:
        if isinstance(data, dict):
            return _as_list(data.get(name) or [])
        return []

    return extract


@dataclass(frozen=True)
class ToolEventSpec:
    source: str
    event_type: str
    extract: Callable[[Any], list[dict]] = _as_list


# Key: nombre de la tool tal cual la expone el server MCP.
TOOL_EVENTS: dict[str, ToolEventSpec] = {
    # stockear
    "list_stock_products": ToolEventSpec("stockear", "stock_listed"),
    "update_quantity_to_product_stock": ToolEventSpec("stockear", "stock_updated"),
    "search_discounts": ToolEventSpec("stockear", "discounts_found"),
    "compare_product_prices": ToolEventSpec("stockear", "prices_compared"),
    "list_shopping_list": ToolEventSpec("stockear", "shopping_list_listed"),
    "add_to_shopping_list": ToolEventSpec("stockear", "shopping_list_updated", _field("list")),
    "remove_from_shopping_list": ToolEventSpec("stockear", "shopping_list_updated", _field("list")),
    "search_shopping_list_in_shops": ToolEventSpec("stockear", "shopping_list_searched"),
    # poke-collection
    "search_best_pokeball_for_pokemon": ToolEventSpec("poke_collection", "pokemon_pokeballs_found"),
    "search_best_pokeballs_for_evolution_line": ToolEventSpec(
        "poke_collection", "pokemon_evolution_pokeballs_found"
    ),
    "search_pokemon": ToolEventSpec("poke_collection", "pokemon_info_found"),
    "search_pokemon_evolutions": ToolEventSpec("poke_collection", "pokemon_info_found"),
    "list_user_collections": ToolEventSpec("poke_collection", "user_collections_listed"),
    "search_pokemon_in_collection": ToolEventSpec(
        "poke_collection", "collection_line_found", _field("pokemons")
    ),
    "search_go_hundos": ToolEventSpec("poke_collection", "go_hundos_found", _field("pokemons")),
    "update_go_hundo_status": ToolEventSpec(
        "poke_collection", "go_hundos_updated", _field("pokemons")
    ),
    # pokemon-go
    "get_raid_catch_cp": ToolEventSpec("pokemon_go", "raid_catch_cp_found"),
    "get_current_raid_bosses": ToolEventSpec("pokemon_go", "raid_bosses_found", _field("bosses")),
    # sv-sandwich
    "build_sandwich": ToolEventSpec("power_sandwiches", "sandwiches_created", _field("sandwiches")),
    "find_recipes": ToolEventSpec("power_sandwiches", "recipes_found", _field("recipes")),
    # movie-fetch
    "buscar": ToolEventSpec("movie_fetch", "torrents_found"),
    "descargar": ToolEventSpec("movie_fetch", "download_started"),
    "estado": ToolEventSpec("movie_fetch", "downloads_status"),
    "biblioteca": ToolEventSpec("movie_fetch", "library_listed"),
    # Si el gate de confirmación abortó no hay `eliminado`: nada que mostrar
    "eliminar": ToolEventSpec(
        "movie_fetch",
        "library_item_deleted",
        lambda data: [d for d in _as_list(data) if "eliminado" in d],
    ),
    # finance — tools locales hasta que exista su MCP
    "prepare_money_request": ToolEventSpec("finance", "money_request_pending_confirmation"),
    "submit_money_request": ToolEventSpec("finance", "money_request_submitted"),
    "prepare_arca_billing": ToolEventSpec("finance", "arca_billing_pending_confirmation"),
    "submit_arca_billing": ToolEventSpec("finance", "arca_billing_submitted"),
}


def tool_text(content: Any) -> Optional[str]:
    """Extrae el texto de un ToolMessage.

    Las tools MCP devuelven `[{"type": "text", "text": "<json>"}]`; las locales
    devuelven un string. Soportamos ambos.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        joined = "".join(parts)
        return joined or None
    return None


def event_for_tool_result(tool_name: Optional[str], content: Any) -> Optional[SemanticEvent]:
    """SemanticEvent para el resultado de una tool, o `None` si no aplica.

    Devuelve `None` cuando la tool no tiene UI asociada, cuando el resultado no
    es JSON parseable (p. ej. un error del backend en texto plano) o cuando el
    payload extraído quedó vacío — en todos esos casos preferimos no renderizar
    nada antes que renderizar una tarjeta vacía.
    """
    spec = TOOL_EVENTS.get(tool_name or "")
    if spec is None:
        return None

    text = tool_text(content)
    if not text or text.lstrip()[:1] not in ("{", "["):
        return None

    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        logger.debug("tool %s: resultado no parseable como JSON", tool_name)
        return None

    payload = spec.extract(data)
    if not payload:
        return None

    return SemanticEvent(source=spec.source, type=spec.event_type, payload=payload)
