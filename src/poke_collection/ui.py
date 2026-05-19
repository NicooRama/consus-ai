from typing import Any

from dsl.models import UIBlock
from poke_collection.models import PokemonPokeballsResponse


def pokemonPokeballsToUIBlocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        pp = PokemonPokeballsResponse.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": pp.name,
                    "description": f"#{pp.number}",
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