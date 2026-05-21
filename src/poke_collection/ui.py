from typing import Any

from dsl.models import UIBlock
from poke_collection.models import PokemonPokeballsResponse, Pokemon

def normalize_pokemon_name(name: str) -> str:
    return name.replace("-", " ").capitalize()

def pokemon_pokeballs_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        pp = PokemonPokeballsResponse.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": normalize_pokemon_name(pp.form or pp.name),
                    "icon": pp.image,
                    "items": [
                        UIBlock(
                            component="card-row",
                            props={"title": pb.name, "icon": pb.image},
                        )
                        for pb in pp.pokeballs
                    ],
                },
            )
        )
    return blocks

def pokemons_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        pp = Pokemon.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": normalize_pokemon_name(pp.name),
                    "icon": pp.image.normal,
                    "items": [
                        UIBlock(
                            component="card-row",
                            props={"title": str(pp.number), "description": "Numero"},
                        ),
                        UIBlock(
                            component="card-row",
                            props={"title": str(pp.generation), "description": "Generación"},
                        ),
                    ],
                },
            )
        )
    return blocks

poke_collection_ui_blocks = {
    "pokemon_pokeballs_found": pokemon_pokeballs_to_ui_blocks,
    "pokemon_evolution_pokeballs_found": pokemon_pokeballs_to_ui_blocks,
    "pokemon_info_found": pokemons_to_ui_blocks,
}
