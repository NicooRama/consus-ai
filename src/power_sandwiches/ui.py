from typing import Any

from dsl.models import UIBlock
from power_sandwiches.models import Sandwich


def _format_power(power) -> str:
    meal = power.mealPower or "???"
    parts = [meal] + ([power.type] if power.type else [])
    return f"{' '.join(parts)} Lv. {power.level}"


def sandwiches_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        sw = Sandwich.model_validate(raw)
        ingredients = list(sw.fillings) + list(sw.condiments)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": "Sandwich",
                    "description": ", ".join(_format_power(p) for p in sw.powers),
                    "icon": sw.image,
                    "items": [
                        UIBlock(
                            component="card-row",
                            props={
                                "title": f"{ing.name} x{ing.count}",
                                "icon": ing.image,
                            },
                        )
                        for ing in ingredients
                    ],
                },
            )
        )
    return blocks

power_sandwiches_ui_blocks = {
    "sandwiches_created": sandwiches_to_ui_blocks,
}
