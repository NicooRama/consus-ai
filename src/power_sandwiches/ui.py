from typing import Any

from dsl.models import UIBlock
from power_sandwiches.models import Recipe, Sandwich


def _format_power(power) -> str:
    meal = power.mealPower or "???"
    parts = [meal] + ([power.type] if power.type else [])
    return f"{' '.join(parts)} Lv. {power.level}"


def _ingredient_rows(*groups) -> list[UIBlock]:
    return [
        UIBlock(
            component="card-row",
            props={
                "title": f"{ing.name} x{ing.count}",
                "icon": ing.image,
            },
        )
        for group in groups
        for ing in group
    ]


def sandwiches_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        sw = Sandwich.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": "Sandwich",
                    "description": ", ".join(_format_power(p) for p in sw.powers),
                    "icon": sw.image,
                    "items": _ingredient_rows(sw.fillings, sw.condiments),
                },
            )
        )
    return blocks


def recipes_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    """Recetas oficiales del juego (`find_recipes`): tienen número y nombre propios."""
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        recipe = Recipe.model_validate(raw)
        title = f"#{recipe.number} {recipe.name}" if recipe.number else recipe.name
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": title,
                    "description": ", ".join(_format_power(p) for p in recipe.powers),
                    "items": _ingredient_rows(recipe.fillings, recipe.condiments),
                },
            )
        )
    return blocks


power_sandwiches_ui_blocks = {
    "sandwiches_created": sandwiches_to_ui_blocks,
    "recipes_found": recipes_to_ui_blocks,
}
