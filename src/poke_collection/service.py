import logging
from typing import Optional, List
import httpx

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
        self.base_url = base_url
        self.headers = {
            "Content-Type": "application/json",
            **({"x-api-key": api_key} if api_key else {})
        }
        self.cache_ttl = config.poke_collection_cache["ttl"]
        self._initialized = True

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(verify=False) as client:
                response = await client.get(f"{self.base_url}/api/health")
                response.raise_for_status()
                return True
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False

    async def list_pokemon_forms(self) -> List[PokemonForm]:
        cached = await cache_get(CACHE_KEY_FORMS)
        if cached is not None:
            logger.info(f"Cache HIT {CACHE_KEY_FORMS} ({len(cached)} items)")
            return [PokemonForm(**item) for item in cached]
        logger.info("Cache MISS — fetching pokemon forms from API")
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.get(
                f"{self.base_url}/api/pokemon-forms?fields=name,pokemonName,-_id",
                headers=self.headers
            )
            response.raise_for_status()
            data = response.json()
            await cache_set(CACHE_KEY_FORMS, data, self.cache_ttl)
            items = [PokemonForm(**item) for item in data]
            logger.info(f"Fetched {len(items)} pokemon forms")
            return items

    async def list_pokemon_pokeballs(self) -> List[PokemonPokeballs]:
        cached = await cache_get(CACHE_KEY_POKEBALLS)
        if cached is not None:
            logger.info(f"Cache HIT {CACHE_KEY_POKEBALLS} ({len(cached)} items)")
            return [PokemonPokeballs(**item) for item in cached]
        logger.info("Cache MISS — fetching pokemon pokeballs from API")
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.get(f"{self.base_url}/api/pokemon-pokeballs", headers=self.headers)
            response.raise_for_status()
            data = response.json()
            await cache_set(CACHE_KEY_POKEBALLS, data, self.cache_ttl)
            items = [PokemonPokeballs(**item) for item in data]
            logger.info(f"Fetched {len(items)} pokemon pokeballs")
            return items

    async def list_pokeballs(self) -> List[Pokeball]:
        cached = await cache_get(CACHE_KEY_POKEBALL_CATALOG)
        if cached is not None:
            logger.info(f"Cache HIT {CACHE_KEY_POKEBALL_CATALOG} ({len(cached)} items)")
            return [Pokeball(**item) for item in cached]
        logger.info("Cache MISS — fetching pokeballs from API")
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.get(f"{self.base_url}/api/pokeballs", headers=self.headers)
            response.raise_for_status()
            data = response.json()
            await cache_set(CACHE_KEY_POKEBALL_CATALOG, data, self.cache_ttl)
            items = [Pokeball(**item) for item in data]
            logger.info(f"Fetched {len(items)} pokeballs")
            return items

    async def list_pokemons(self) -> List[Pokemon]:
        cached = await cache_get(CACHE_KEY_POKEMONS)
        if cached is not None:
            logger.info(f"Cache HIT {CACHE_KEY_POKEMONS} ({len(cached)} items)")
            return [Pokemon(**item) for item in cached]
        logger.info("Cache MISS — fetching pokemons from API")
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.get(f"{self.base_url}/api/pokes", headers=self.headers)
            response.raise_for_status()
            data = response.json()
            await cache_set(CACHE_KEY_POKEMONS, data, self.cache_ttl)
            items = [Pokemon(**item) for item in data]
            logger.info(f"Fetched {len(items)} pokemons")
            return items

