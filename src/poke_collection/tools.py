"""Adaptadores locales sobre las tools del MCP de poke-collection.

`search_pokemon_in_collection` devuelve, por cada Pokémon de la línea
evolutiva, el registro completo: `pokedexNumbers` (una decena de entradas),
`forms`, `region`, `generation`, más los internos del documento de colección
(`userId`, `collectionId`, `__v`...). El dato que importa —si el usuario lo
tiene o no— es un `collected` enterrado al final de cada registro, y con once
Pokémon en la línea el modelo lo lee mal: llegó a afirmar que el usuario tenía
evoluciones que en realidad le faltaban.

Acá recortamos el resultado a lo que se usa: identidad, imagen y estado en la
colección. El LLM ve menos ruido y las tarjetas se siguen construyendo igual.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from core.tool_events import tool_text

logger = logging.getLogger("consus-ai")

SEARCH_POKEMON_IN_COLLECTION = "search_pokemon_in_collection"

# Campos que la app y la respuesta necesitan de cada Pokémon.
_POKEMON_FIELDS = ("id", "number", "name")
# Campos utiles del documento de coleccion; el resto son internos de Mongo.
_COLLECTED_FIELDS = ("status", "variant", "variants", "gender", "quantity", "isFromGo")


class SearchPokemonInCollectionInput(BaseModel):
    collection_id: str = Field(
        description="_id de la colección, obtenido con list_user_collections."
    )
    pokemon_name: str = Field(
        description="Nombre (o parte del nombre) del pokémon a buscar dentro de la colección."
    )


def slim_collection_line(data: Any) -> Any:
    """Deja de cada Pokémon sólo identidad, imagen y estado en la colección.

    `collected: null` se conserva explícitamente: es la señal de que al usuario
    le falta ese Pokémon, y perderla sería peor que el ruido que sacamos.
    """
    if not isinstance(data, dict):
        return data

    slim_pokemons = []
    for pokemon in data.get("pokemons") or []:
        if not isinstance(pokemon, dict):
            continue
        entry: dict[str, Any] = {k: pokemon.get(k) for k in _POKEMON_FIELDS}
        image = pokemon.get("image") or {}
        entry["image"] = {
            "normal": image.get("normal"),
            "shiny": image.get("shiny"),
        }
        collected = pokemon.get("collected")
        entry["collected"] = (
            {k: collected.get(k) for k in _COLLECTED_FIELDS if k in collected}
            if isinstance(collected, dict)
            else None
        )
        slim_pokemons.append(entry)

    return {"evolutionChainId": data.get("evolutionChainId"), "pokemons": slim_pokemons}


def _wrap_search_pokemon_in_collection(inner: BaseTool) -> BaseTool:
    async def search_pokemon_in_collection(collection_id: str, pokemon_name: str) -> str:
        raw = await inner.ainvoke(
            {"collection_id": collection_id, "pokemon_name": pokemon_name}
        )
        text = tool_text(raw)
        if not text:
            return '{"pokemons": []}'
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            # Un error del backend viene como texto plano: pasalo tal cual.
            return text

        slim = slim_collection_line(data)
        pokemons = slim.get("pokemons", []) if isinstance(slim, dict) else []
        faltan = sum(1 for p in pokemons if p.get("collected") is None)
        logger.info(
            "[search_pokemon_in_collection] %s → %d en la línea, %d sin coleccionar",
            pokemon_name,
            len(pokemons),
            faltan,
        )
        return json.dumps(slim, ensure_ascii=False)

    return StructuredTool.from_function(
        coroutine=search_pokemon_in_collection,
        name=inner.name,
        description=(inner.description or ""),
        args_schema=SearchPokemonInCollectionInput,
    )


def apply_local_overrides(tools: list[BaseTool]) -> list[BaseTool]:
    """Reemplaza las tools del MCP que necesitan un adaptador local."""
    return [
        _wrap_search_pokemon_in_collection(tool)
        if tool.name == SEARCH_POKEMON_IN_COLLECTION
        else tool
        for tool in tools
    ]
