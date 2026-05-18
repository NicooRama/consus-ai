from pydantic import BaseModel, Field
from typing import Optional, List, Literal

class PokemonPokeballsResponse(BaseModel):
    name: str
    number: int
    gender: Optional[Literal["male", "female"]] = None
    variant: Literal["normal", "shiny"]
    form: str
    image: str
    pokeballs: List[Pokeball]
    markdown: str

class PokemonPokeballs(BaseModel):
    model_config = {"populate_by_name": True}
    id: Optional[str] = Field(default=None, alias="_id")
    pokemonId: int
    gender: Optional[Literal["male", "female"]] = None
    variant: Literal["normal", "shiny"]
    formName: Optional[str] = None
    pokeballKeys: List[str]
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None

class Pokeball(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    id: Optional[str] = Field(default=None, alias="_id")
    name: str
    key: str
    image: Optional[str] = None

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
    region: str
    gender: Literal["male", "female"]
    forms: List[PokemonForm]
    isMega: bool
    isGigantamax: bool
    pokedexNumbers: Optional[List[PokedexEntry]] = None


class PokemonEvolutionChain(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    evolutionChainId: int
    pokemons: List[Pokemon]

class PokemonAgentResponse(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    pokemon_pokeballs_response: List[PokemonPokeballsResponse]
    markdown_response: str = Field(
        description="Markdown response to be displayed to the user, is obtained from the pokemon_pokeballs_response markdown fields.",
    )
