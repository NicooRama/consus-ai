from langchain_core.tools import tool
from poke_collection.service import PokeCollectionService
from poke_collection.models import PokemonPokeballs, PokemonForm
from typing import List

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
           pokeballs_for_pokemon: List[PokemonPokeballs] = await self.service.list_pokemon_pokeballs()
           normalized = pokemon_form_name.lower().strip()

           return [
               x for x in pokeballs_for_pokemon
               if x.variant == variant
               and x.formName
               and normalized in x.formName.lower()
           ]

       @tool
       async def list_pokemon_forms() -> List[PokemonForm]:
           """
           Lista todas las formas de pokemon disponibles (formName + pokemonName).
           Usalo ANTES de search_best_pokeball_for_pokemon si dudas del formName exacto a usar.
           """
           return await self.service.list_pokemon_forms()

       return [
           search_best_pokeball_for_pokemon,
           list_pokemon_forms,
       ]
    
    def list_pokemon_pokeballs(self):
        return self.service.list_pokemon_pokeballs()
    
    def list_pokemon_forms(self):
        return self.service.list_pokemon_forms()