import logging
from typing import Optional, List

from core.api_client import ApiClient
from core.cache import cache_get, cache_set
from core.config import config
from poke_collection.models import Pokeball, Pokemon, PokemonForm, PokemonPokeballs

logger = logging.getLogger("poke-collection-ai")

CACHE_KEY_POKEBALLS = "poke_collection:pokeballs:list"
CACHE_KEY_FORMS = "poke_collection:forms:list"
CACHE_KEY_POKEMONS = "poke_collection:pokemons:list"
CACHE_KEY_POKEBALL_CATALOG = "poke_collection:pokeball_catalog:list"


class PokeCollectionService:
    _instance: Optional["PokeCollectionService"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, base_url: str, api_key: Optional[str] = None):
        if getattr(self, "_initialized", False):
            return
        self.api = ApiClient(base_url, api_key, logger_name="poke-collection-ai")
        self.cache_ttl = config.poke_collection_cache["ttl"]
        self._initialized = True

    async def health_check(self) -> bool:
        return await self.api.health()

    async def list_pokemon_forms(self) -> List[PokemonForm]:
        cached = await cache_get(CACHE_KEY_FORMS)
        if cached is not None:
            logger.info("Cache HIT %s (%d items)", CACHE_KEY_FORMS, len(cached))
            return [PokemonForm(**item) for item in cached]
        logger.info("Cache MISS %s", CACHE_KEY_FORMS)
        data = await self.api.get("/api/pokemon-forms?fields=name,pokemonName,-_id")
        await cache_set(CACHE_KEY_FORMS, data, self.cache_ttl)
        items = [PokemonForm(**item) for item in data]
        logger.info("Fetched %d pokemon forms", len(items))
        return items

    async def list_pokemon_pokeballs(self) -> List[PokemonPokeballs]:
        cached = await cache_get(CACHE_KEY_POKEBALLS)
        if cached is not None:
            logger.info("Cache HIT %s (%d items)", CACHE_KEY_POKEBALLS, len(cached))
            return [PokemonPokeballs(**item) for item in cached]
        logger.info("Cache MISS %s", CACHE_KEY_POKEBALLS)
        data = await self.api.get("/api/pokemon-pokeballs")
        await cache_set(CACHE_KEY_POKEBALLS, data, self.cache_ttl)
        items = [PokemonPokeballs(**item) for item in data]
        logger.info("Fetched %d pokemon pokeballs", len(items))
        return items

    async def list_pokeballs(self) -> List[Pokeball]:
        cached = await cache_get(CACHE_KEY_POKEBALL_CATALOG)
        if cached is not None:
            logger.info("Cache HIT %s (%d items)", CACHE_KEY_POKEBALL_CATALOG, len(cached))
            return [Pokeball(**item) for item in cached]
        logger.info("Cache MISS %s", CACHE_KEY_POKEBALL_CATALOG)
        data = await self.api.get("/api/pokeballs")
        await cache_set(CACHE_KEY_POKEBALL_CATALOG, data, self.cache_ttl)
        items = [Pokeball(**item) for item in data]
        logger.info("Fetched %d pokeballs", len(items))
        return items

    async def list_pokemons(self) -> List[Pokemon]:
        cached = await cache_get(CACHE_KEY_POKEMONS)
        if cached is not None:
            logger.info("Cache HIT %s (%d items)", CACHE_KEY_POKEMONS, len(cached))
            return [Pokemon(**item) for item in cached]
        logger.info("Cache MISS %s", CACHE_KEY_POKEMONS)
        data = await self.api.get("/api/pokes")
        await cache_set(CACHE_KEY_POKEMONS, data, self.cache_ttl)
        items = [Pokemon(**item) for item in data]
        logger.info("Fetched %d pokemons", len(items))
        return items
