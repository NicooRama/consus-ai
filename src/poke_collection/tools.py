import json
import logging
import time
from collections import deque
from typing import Any, List, Optional, Tuple

from langchain_core.tools import tool

from poke_collection.service import PokeCollectionService
from poke_collection.models import Pokemon, PokemonPokeballs, PokemonForm, Pokeball
from pydantic import BaseModel

logger = logging.getLogger("poke-collection-ai")

class PokemonPokeballsInfo(BaseModel):
    name: str
    number: int
    gender: Optional[Literal["male", "female"]] = None
    variant: Literal["normal", "shiny"]
    form: str
    image: str
    pokeballs: List[Pokeball]
    

class PokeCollectionToolkit:
    service: PokeCollectionService

    def __init__(self, service: PokeCollectionService):
        self.service = service

    def get_tools(self):
       @tool
       async def search_best_pokeball_for_pokemon(pokemon_form_name: str, variant: str = "normal") -> List[PokemonPokeballs]:
           """
           Busca las pokébolas recomendadas para un pokemon o forma de pokemon.
           Hace match case-insensitive por substring sobre formName y filtra por variante (normal | shiny).
           Si no hay coincidencias devuelve lista vacía (NO reintentar con variantes del nombre — usar list_pokemon_forms para descubrir nombres válidos).
           """
           logger.info("[tool:search_best_pokeball_for_pokemon] called pokemon_form_name=%r variant=%r", pokemon_form_name, variant)
           pokeballs_for_pokemon: List[PokemonPokeballs] = await self.service.list_pokemon_pokeballs()
           normalized = pokemon_form_name.lower().strip()

           result = [
               x for x in pokeballs_for_pokemon
               if x.variant == variant
               and x.formName
               and normalized in x.formName.lower()
           ]
           print(result)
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
       async def search_best_pokeballs_for_evolution_line(name: str, variant: str = "normal") -> List[PokemonPokeballs]:
           """
           Devuelve las mejores pokébolas para CADA Pokémon de la línea evolutiva del Pokémon nombrado, ordenadas por número de Pokédex.
           Combina internamente la búsqueda de la cadena evolutiva + las pokébolas recomendadas por forma.

           Usalo SIEMPRE que el usuario pida pokébolas para una línea evolutiva, familia, cadena evolutiva, evoluciones o pre-evoluciones de un Pokémon.
           Ejemplos: "mejores pokebolas para la linea evolutiva de vulpix", "pokebolas para la familia de pikachu".
           """
           logger.info("[tool:search_best_pokeballs_for_evolution_line] called name=%r variant=%r", name, variant)
           try:
               all_pokemons: List[Pokemon] = await self.service.list_pokemons()
               normalized = name.lower().strip()
               found = next((p for p in all_pokemons if normalized in p.name.lower()), None)
               if not found:
                   logger.info("[tool:search_best_pokeballs_for_evolution_line] no pokemon matched name=%r — returning []", name)
                   return []
               all_pokemons_in_line = list(filter(lambda p: p.evolutionChainId == found.evolutionChainId, all_pokemons))
               pokemon_pokeballs = await self.service.list_pokemon_pokeballs()
               result = []
               for pokemon in all_pokemons_in_line:
                   pokemon_forms = pokemon.forms
                   for form in pokemon_forms:
                       form_name = form.name
                       pokeball = next((pp for pp in pokemon_pokeballs if pp.formName == form_name and pp.variant == variant), None)
                       if pokeball:
                           result.append(pokeball)
                       
               return result
           except Exception as e:
               logger.error("[tool:search_best_pokeballs_for_evolution_line] error: %s", e)
               return []

       return [
           search_best_pokeball_for_pokemon,
           list_pokemon_forms,
           search_pokemon,
           search_pokemon_evolutions,
           search_best_pokeballs_for_evolution_line,
       ]

    async def list_pokeballs(self):
        return await self.service.list_pokeballs()

    async def list_pokemon_pokeballs(self):
        return await self.service.list_pokemon_pokeballs()

    async def list_pokemon_forms(self):
        return await self.service.list_pokemon_forms()

    async def list_pokemons(self):
        return await self.service.list_pokemons()
