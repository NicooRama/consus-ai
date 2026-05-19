from pydantic import BaseModel
from typing import Literal, Any

class SemanticEvent(BaseModel):
    source: str
    type: Literal['pokemon_pokeballs_found', 'pokemon_evolution_pokeballs_found', 'pokemon_evolution_chain_found', 'pokemon_info_found']
    payload: dict[str, Any]

class SemanticEventsList(BaseModel):
    events: list[SemanticEvent]