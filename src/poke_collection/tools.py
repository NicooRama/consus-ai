import asyncio
import json
import logging
import time
from collections import deque
from typing import Any, List, Literal, Optional, Tuple

from langchain_core.tools import tool

from poke_collection.service import PokeCollectionService
from poke_collection.models import Pokemon, PokemonPokeballs, PokemonForm, Pokeball, PokemonPokeballsResponse
from core.models import SemanticEvent

SemanticEventType = Literal[
    "pokemon_pokeballs_found",
    "pokemon_evolution_pokeballs_found",
    "pokemon_evolution_chain_found",
    "pokemon_info_found",
]

logger = logging.getLogger("poke-collection-ai")


    

class PokeCollectionToolkit:
    service: PokeCollectionService

    def __init__(self, service: PokeCollectionService):
        self.service = service

    async def _build_pokemon_pokeballs_response(
        self,
        matches: List[PokemonPokeballs],
        variant: str,
        *,
        pokemons: Optional[List[Pokemon]] = None,
        pokeball_catalog: Optional[List[Pokeball]] = None,
    ) -> List[PokemonPokeballsResponse]:
        """Construye la respuesta enriquecida con datos del Pokémon y la pokébola.

        Acepta `pokemons` y `pokeball_catalog` precargados para evitar refetches
        cuando el caller ya los necesitó para su propia lógica. Si no se pasan,
        los carga en paralelo.
        """
        if not matches:
            return []
        if pokemons is None and pokeball_catalog is None:
            pokeball_catalog, pokemons = await asyncio.gather(
                self.service.list_pokeballs(),
                self.service.list_pokemons(),
            )
        elif pokemons is None:
            pokemons = await self.service.list_pokemons()
        elif pokeball_catalog is None:
            pokeball_catalog = await self.service.list_pokeballs()
        pokeball_by_key = {p.key: p for p in pokeball_catalog}
        pokemons_by_id = {p.id: p for p in pokemons}

        result: List[PokemonPokeballsResponse] = []
        for match in matches:
            pokemon = pokemons_by_id.get(match.pokemonId)
            if not pokemon:
                continue
            image = (pokemon.image.shiny if variant == "shiny" else pokemon.image.normal) or ""
            resolved_pokeballs = [pokeball_by_key[k] for k in match.pokeballKeys if k in pokeball_by_key]
            pokemon_pokeballs_response = PokemonPokeballsResponse(
                name=pokemon.name,
                number=pokemon.number,
                gender=match.gender,
                region=match.region,
                variant=match.variant,
                form=match.formName or "",
                image=image,
                pokeballs=resolved_pokeballs,
            )
            result.append(pokemon_pokeballs_response)
        return result

    def get_tools(self):
       @tool
       async def search_best_pokeball_for_pokemon(pokemon_form_name: str, variant: str = "normal") -> List[PokemonPokeballsResponse]:
           """
           DEFAULT para queries de pokébolas de UN pokemon concreto.
           Usalo SIEMPRE que el usuario pida pokébolas de un solo Pokémon (o forma) sin mencionar línea evolutiva, familia, cadena, evoluciones o pre-evoluciones.
           Ejemplos: "qué pokébola me conviene para charmander", "pokébolas para pikachu shiny", "con qué atrapo a mewtwo".
           Hace match case-insensitive por substring sobre formName y filtra por variante (normal | shiny).
           Si no hay coincidencias devuelve lista vacía (NO reintentar con variantes del nombre — usar list_pokemon_forms para descubrir nombres válidos).
           """
           logger.info("[tool:search_best_pokeball_for_pokemon] called pokemon_form_name=%r variant=%r", pokemon_form_name, variant)
           # Las 3 lecturas son independientes — las paralelizamos para evitar
           # 3 round-trips serializados a Redis + 3 deserializaciones Pydantic.
           pokeballs_for_pokemon, pokeball_catalog, pokemons = await asyncio.gather(
               self.service.list_pokemon_pokeballs(),
               self.service.list_pokeballs(),
               self.service.list_pokemons(),
           )
           normalized = pokemon_form_name.lower().strip()

           matches = [
               x for x in pokeballs_for_pokemon
               if x.variant == variant
               and x.formName
               and normalized in x.formName.lower()
           ]
           result = await self._build_pokemon_pokeballs_response(
               matches, variant, pokemons=pokemons, pokeball_catalog=pokeball_catalog
           )
           logger.info("[tool:search_best_pokeball_for_pokemon] returning %d match(es)", len(result))
           return result

       @tool
       async def list_pokemon_forms() -> List[PokemonForm]:
           """
           Lista todas las formas de pokemon disponibles (formName + pokemonName).
           Usalo ANTES de search_best_pokeball_for_pokemon si dudas del formName exacto a usar.
           """
           logger.info("[tool:list_pokemon_forms] called")
           result = await self.service.list_pokemon_forms()
           logger.info("[tool:list_pokemon_forms] returning %d form(s)", len(result))
           return result

       @tool
       async def search_pokemon(name: str) -> List[Pokemon]:
           """
           Busca información de Pokémon por nombre (match case-insensitive por substring sobre `name`).
           Devuelve los registros `Pokemon` con datos como id, número, generación, región, género, formas, evolutionChainId, isMega, isGigantamax, imágenes (normal y shiny) y pokedexNumbers.
           Usalo cuando el usuario pregunte por información general de un Pokémon (generación, región, número de pokédex, formas disponibles, mega, gigantamax, etc.).
           FALLBACK: usalo también para CUALQUIER pregunta general sobre un Pokémon que no encaje con las otras tools (pokébolas, líneas evolutivas). Ejemplos: "contame de Mewtwo", "¿de qué generación es Lugia?", "¿Pikachu tiene forma shiny?", "¿en qué región aparece Garchomp?", "¿cuál es el número de pokédex de Charizard?".
           Si no hay coincidencias devuelve lista vacía: NO reintentar con variantes del nombre.
           """
           logger.info("[tool:search_pokemon] called name=%r", name)
           pokemons: List[Pokemon] = await self.service.list_pokemons()
           normalized = name.lower().strip()
           result = [p for p in pokemons if normalized in p.name.lower()]
           logger.info(
               "[tool:search_pokemon] returning %d match(es): %s",
               len(result),
               [p.name for p in result[:10]],
           )
           return result

       @tool
       async def search_pokemon_evolutions(name: str) -> List[Pokemon]:
           """
           Busca la cadena de evolución de un Pokémon por nombre (match case-insensitive por substring sobre `name`).
           Devuelve los registros `Pokemon` con datos como id, número, generación, región, género, formas, evolutionChainId, isMega, isGigantamax, imágenes (normal y shiny) y pokedexNumbers.
           Usalo SOLO cuando el usuario pregunte por la línea evolutiva en sí (en qué evoluciona X, de qué proviene X) — NO uses esta tool si la pregunta es sobre POKÉBOLAS de una línea evolutiva, para eso existe search_best_pokeballs_for_evolution_line.
           Si no hay coincidencias devuelve lista vacía: NO reintentar con variantes del nombre.
           """
           logger.info("[tool:search_pokemon_evolutions] called name=%r", name)
           pokemons: List[Pokemon] = await self.service.list_pokemons()
           normalized = name.lower().strip()
           pokemon = next((p for p in pokemons if normalized in p.name.lower()), None)
           if not pokemon:
               logger.info("[tool:search_pokemon_evolutions] no pokemon matched name=%r — returning []", name)
               return []
           evolution_chain_id = pokemon.evolutionChainId
           result = list(filter(lambda p: p.evolutionChainId == evolution_chain_id, pokemons))
           logger.info(
               "[tool:search_pokemon_evolutions] anchor=%r evolutionChainId=%s → %d member(s): %s",
               pokemon.name,
               evolution_chain_id,
               len(result),
               [p.name for p in result],
           )
           return result

       @tool
       async def search_best_pokeballs_for_evolution_line(name: str, variant: str = "normal") -> List[PokemonPokeballsResponse]:
           """
           SOLO para queries que mencionan EXPLÍCITAMENTE la línea evolutiva.
           Devuelve las mejores pokébolas para CADA Pokémon de la línea evolutiva del Pokémon nombrado, ordenadas por número de Pokédex.

           Usalo ÚNICAMENTE si el usuario menciona explícitamente una de estas palabras (o sinónimo claro): "línea evolutiva", "familia", "cadena evolutiva", "evoluciones", "pre-evoluciones".
           Ejemplos VÁLIDOS: "pokebolas para la linea evolutiva de vulpix", "pokebolas para la familia de pikachu", "qué pokebolas necesito para la cadena evolutiva de charmander".
           Ejemplos INVÁLIDOS (usar search_best_pokeball_for_pokemon en su lugar): "pokebola para charmander", "qué bola me conviene para pikachu shiny", "cómo atrapo a mewtwo".

           Si el usuario NO mencionó línea/familia/cadena/evoluciones, NO uses esta tool — usá search_best_pokeball_for_pokemon.
           """
           logger.info("[tool:search_best_pokeballs_for_evolution_line] called name=%r variant=%r", name, variant)
           try:
               # Las 3 lecturas son independientes — paralelizar evita 3 round-trips
               # serializados a Redis + 3 deserializaciones Pydantic del dataset.
               all_pokemons, pokemon_pokeballs, pokeball_catalog = await asyncio.gather(
                   self.service.list_pokemons(),
                   self.service.list_pokemon_pokeballs(),
                   self.service.list_pokeballs(),
               )
               normalized = name.lower().strip()
               found = next((p for p in all_pokemons if normalized in p.name.lower()), None)
               if not found:
                   logger.info("[tool:search_best_pokeballs_for_evolution_line] no pokemon matched name=%r — returning []", name)
                   return []
               all_pokemons_in_line = list(filter(lambda p: p.evolutionChainId == found.evolutionChainId, all_pokemons))
               matches: List[PokemonPokeballs] = []
               for pokemon in all_pokemons_in_line:
                   for form in pokemon.forms:
                       pokeball = next((pp for pp in pokemon_pokeballs if pp.formName == form.name and pp.variant == variant), None)
                       if pokeball:
                           matches.append(pokeball)

               return await self._build_pokemon_pokeballs_response(
                   matches, variant, pokemons=all_pokemons, pokeball_catalog=pokeball_catalog
               )
           except Exception as e:
               logger.error("[tool:search_best_pokeballs_for_evolution_line] error: %s", e)
               return []

       @tool
       async def final_response(
           event_type: SemanticEventType,
           payload: List[dict],
       ) -> str:
           """
           USALA SIEMPRE COMO ÚLTIMA TOOL para emitir el evento estructurado al usuario.

           Llamala una sola vez al final del turn, después de haber recolectado la data
           con las tools de búsqueda. El `payload` debe ser la lista de registros tal
           cual los devolvió la tool previa (sin agregar/quitar campos), serializada
           como una lista de objetos JSON.

           `event_type` MAPEO obligatorio según la tool previa:
           - `search_best_pokeball_for_pokemon` → "pokemon_pokeballs_found"
           - `search_best_pokeballs_for_evolution_line` → "pokemon_evolution_pokeballs_found"
           - `search_pokemon_evolutions` → "pokemon_evolution_chain_found"
           - `search_pokemon` → "pokemon_info_found"

           Si la búsqueda devolvió `[]`, igual llamá a `final_response` con `payload=[]`
           para que el frontend sepa que no hay resultados.
           """
           logger.info("[tool:final_response] event_type=%r payload_len=%d", event_type, len(payload))
           event = SemanticEvent(
               source="poke_collection",
               type=event_type,
               payload=payload,
           )
           return event.model_dump_json()

       return [
           search_best_pokeball_for_pokemon,
           list_pokemon_forms,
           search_pokemon,
           search_pokemon_evolutions,
           search_best_pokeballs_for_evolution_line,
           final_response,
       ]

    async def list_pokeballs(self):
        return await self.service.list_pokeballs()

    async def list_pokemon_pokeballs(self):
        return await self.service.list_pokemon_pokeballs()

    async def list_pokemon_forms(self):
        return await self.service.list_pokemon_forms()

    async def list_pokemons(self):
        return await self.service.list_pokemons()
