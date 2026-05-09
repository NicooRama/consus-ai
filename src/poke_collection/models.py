from pydantic import BaseModel, Field
from typing import Optional, List, Literal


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

class PokemonForm(BaseModel):
    name: str
    pokemonName: str