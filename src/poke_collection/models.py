from pydantic import BaseModel, Field
from typing import Optional, List, Literal

class PokemonPokeballs(BaseModel):
    model_config = {"populate_by_name": True}
    id: Optional[str] = Field(default=None, alias="_id")
    pokemonId: int
    gender: Optional[Literal["male", "female"]] = None
    region: Optional[str] = None
    variant: Literal["normal", "shiny"]
    formName: Optional[str] = None
    pokeballKeys: List[str]
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None

class Pokeball(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    name: str
    key: str
    image: Optional[str] = ""

class PokemonForm(BaseModel):
    model_config = {"extra": "allow"}
    name: str
    pokemonName: Optional[str] = None
    url: Optional[str] = None

class Pokedex(BaseModel):
    name: str
    url: str

class PokedexEntry(BaseModel):
    entryNumber: int
    pokedex: Pokedex

class PokemonImage(BaseModel):
    normal: Optional[str] = None
    shiny: Optional[str] = None

class Pokemon(BaseModel):
    id: int
    number: int
    name: str
    specieId: int
    evolutionChainId: int
    generation: int
    image: PokemonImage
    hasFemaleVariant: bool
    region: Optional[str] = None
    gender: Literal["male", "female"]
    forms: List[PokemonForm]
    isMega: bool
    isGigantamax: bool
    pokedexNumbers: Optional[List[PokedexEntry]] = None


class PokemonEvolutionChain(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    evolutionChainId: int
    pokemons: List[Pokemon]

class PokemonPokeballsResponse(BaseModel):
    name: str
    number: int
    gender: Optional[Literal["male", "female"]] = None
    variant: Literal["normal", "shiny"]
    form: str
    region: Optional[str] = None
    image: str
    pokeballs: List[Pokeball]

class CollectedPokemon(BaseModel):
    """Estado de un Pokémon dentro de una colección del usuario.

    Es el campo `collected` de `search_pokemon_in_collection`; viene en `null`
    cuando el Pokémon todavía no está en la colección.
    """

    model_config = {"populate_by_name": True, "extra": "allow"}
    variant: Optional[Literal["normal", "shiny"]] = None
    status: Optional[str] = None
    quantity: Optional[float] = None
    gender: Optional[Literal["male", "female"]] = None
    # Tags extra de Pokémon GO (home, lucky, hundo, xxl...) → estado de cada uno.
    variants: dict[str, str] = {}
    isFromGo: Optional[bool] = None


class CollectionPokemon(BaseModel):
    """Un Pokémon de la línea evolutiva, con su estado en la colección.

    No hereda de `Pokemon` a propósito: el adaptador local recorta el registro
    a lo que se usa, así que sólo se exige lo que la tarjeta necesita.
    """

    model_config = {"extra": "allow"}
    id: int
    number: int
    name: str
    image: PokemonImage = PokemonImage()
    collected: Optional[CollectedPokemon] = None


class UserCollection(BaseModel):
    """Una colección del usuario, tal como la devuelve `list_user_collections`."""

    model_config = {"populate_by_name": True, "extra": "allow"}
    id: Optional[str] = Field(default=None, alias="_id")
    name: str


class GoHundoPokemon(BaseModel):
    """Un miembro de la familia con el estado de su 100% en la colección de GO.

    Lo devuelven `search_go_hundos` y `update_go_hundo_status`. `hundo` es
    `owned`, `transfer` (en camino) o `None` (le falta).
    """

    model_config = {"extra": "allow"}
    key: str
    name: str
    nameEs: Optional[str] = None
    dexNr: Optional[int] = None
    image: Optional[str] = None
    hundo: Optional[str] = None
