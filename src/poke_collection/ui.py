from typing import Any

from dsl.models import UIBlock
from poke_collection.models import (
    CollectionPokemon,
    GoHundoPokemon,
    Pokemon,
    PokemonPokeballsResponse,
    UserCollection,
)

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

# Estados que devuelve el backend. Los que no estén acá se muestran tal cual
# antes que traducirlos mal.
_STATUS_LABELS = {
    "owned": "Lo tenés",
    "shipped": "Enviado",
    "pending": "Pendiente",
}

# Tags de Pokémon GO: se muestran en su forma original, como los ingredientes
# de los sandwiches.
_VARIANT_TAG_LABELS = {
    "home": "Home",
    "lucky": "Lucky",
    "hundo": "Hundo",
    "xxl": "XXL",
    "xxs": "XXS",
}


def _status_label(status: str | None) -> str:
    if not status:
        return ""
    return _STATUS_LABELS.get(status, status.capitalize())


def collection_line_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    """Línea evolutiva de un Pokémon con su estado en una colección del usuario."""
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        pokemon = CollectionPokemon.model_validate(raw)
        collected = pokemon.collected

        if collected is None:
            description = "Te falta"
            icon = pokemon.image.normal
        else:
            partes = [_status_label(collected.status) or "Lo tenés"]
            if collected.variant:
                partes.append(collected.variant)
            description = " · ".join(partes)
            # Si lo tiene shiny, mostramos el sprite shiny.
            icon = (
                pokemon.image.shiny
                if collected.variant == "shiny" and pokemon.image.shiny
                else pokemon.image.normal
            )

        rows = [
            UIBlock(
                component="card-row",
                props={
                    "title": _VARIANT_TAG_LABELS.get(tag, tag.capitalize()),
                    "description": _status_label(status),
                },
            )
            for tag, status in (collected.variants if collected else {}).items()
        ]

        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": normalize_pokemon_name(pokemon.name),
                    "description": description,
                    "icon": icon,
                    "items": rows,
                },
            )
        )
    return blocks


def user_collections_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    return [
        UIBlock(
            component="card",
            props={"title": UserCollection.model_validate(raw).name},
        )
        for raw in items
    ]


# Estado del 100% en la colección de GO. Sin valor = le falta.
_HUNDO_LABELS = {
    "owned": "Lo tenés",
    "transfer": "En camino",
}


def go_hundos_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    """Los 100% de una familia en la colección de GO: una tarjeta por miembro."""
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        pokemon = GoHundoPokemon.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": pokemon.nameEs or pokemon.name,
                    "description": f"100% · {_HUNDO_LABELS.get(pokemon.hundo or '', 'Te falta')}",
                    "icon": pokemon.image,
                },
            )
        )
    return blocks


poke_collection_ui_blocks = {
    "pokemon_pokeballs_found": pokemon_pokeballs_to_ui_blocks,
    "pokemon_evolution_pokeballs_found": pokemon_pokeballs_to_ui_blocks,
    "pokemon_info_found": pokemons_to_ui_blocks,
    "collection_line_found": collection_line_to_ui_blocks,
    "user_collections_listed": user_collections_to_ui_blocks,
    "go_hundos_found": go_hundos_to_ui_blocks,
    "go_hundos_updated": go_hundos_to_ui_blocks,
}
