from typing import Any, Optional

from core.formatting import format_number
from dsl.models import UIBlock
from pokemon_go.models import CatchCp, GoPokemonForm, RaidBoss, RaidCatchCp

# El MCP de Pokémon GO no devuelve imágenes, así que la derivamos del número de
# pokédex contra el mismo CDN que ya usan las tarjetas de pokébolas, para que
# ambas se vean igual.
_SPRITE_URL = (
    "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/"
    "other/official-artwork/{dex_nr}.png"
)


def _items(payload: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
    return payload if isinstance(payload, list) else [payload]


def _sprite(form: Optional[GoPokemonForm]) -> Optional[str]:
    """Sprite sólo para la forma base.

    Los sprites de PokeAPI se indexan por `dexNr`, que las formas regionales y
    las megas comparten con la base: pedirlo para "Ninetales de Alola" mostraría
    un Ninetales común. Preferimos no poner ícono antes que poner el equivocado.
    """
    if form is None or (form.formKind or "base") != "base":
        return None
    return _SPRITE_URL.format(dex_nr=form.dexNr)


def _cp_rows(cp: CatchCp) -> list[UIBlock]:
    return [
        UIBlock(
            component="card-row",
            props={"title": format_number(cp.max), "description": "CP máximo"},
        ),
        UIBlock(
            component="card-row",
            props={
                "title": format_number(cp.maxBoosted),
                "description": "CP máximo con clima potenciado",
            },
        ),
    ]


def raid_catch_cp_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        data = RaidCatchCp.model_validate(raw)
        if data.catchCp is None:
            continue

        # En una raid mega el jefe es la mega pero lo que capturás es la base.
        boss = data.pokemon
        caught = data.catchPokemon or boss
        if caught is None:
            continue

        rows = _cp_rows(data.catchCp)
        if data.bossCp is not None:
            etiqueta = data.bossCp.tierLabel or data.bossCp.tier or "el jefe"
            rows.append(
                UIBlock(
                    component="card-row",
                    props={
                        "title": format_number(data.bossCp.cp),
                        "description": f"CP del jefe en la incursión ({etiqueta})",
                    },
                )
            )

        if boss is not None and boss.formId != caught.formId:
            description = f"Captura de {boss.label}"
        else:
            description = " · ".join(caught.types)

        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": caught.label,
                    "description": description,
                    "icon": _sprite(caught),
                    "items": rows,
                },
            )
        )
    return blocks


def raid_bosses_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        boss = RaidBoss.model_validate(raw)
        if boss.catchCp is None:
            continue

        rows = _cp_rows(boss.catchCp)
        if boss.bossCp is not None:
            rows.append(
                UIBlock(
                    component="card-row",
                    props={
                        "title": format_number(boss.bossCp),
                        "description": "CP del jefe en la incursión",
                    },
                )
            )

        detalle = boss.tierLabel or boss.tier or ""
        if boss.shadow:
            detalle = f"{detalle} · oscura".strip(" ·")

        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": boss.label,
                    "description": detalle,
                    "items": rows,
                },
            )
        )
    return blocks


pokemon_go_ui_blocks = {
    "raid_catch_cp_found": raid_catch_cp_to_ui_blocks,
    "raid_bosses_found": raid_bosses_to_ui_blocks,
}
