from typing import Any

from dsl.models import UIBlock
from stockear.models import ReducedProductStock, UpdatedProductStock


def _format_quantity(q: float) -> str:
    return f"{int(q)}" if q == int(q) else f"{q}"


def products_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        product = ReducedProductStock.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": product.name,
                    "description": f"{_format_quantity(product.quantity)}/{_format_quantity(product.desiredQuantity)} unidades",
                    "icon": product.image,
                },
            )
        )
    return blocks


def updated_products_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    items = payload if isinstance(payload, list) else [payload]
    blocks: list[UIBlock] = []
    for raw in items:
        product = UpdatedProductStock.model_validate(raw)
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": product.name,
                    "description": f"Nueva cantidad: {_format_quantity(product.newStockQuantity)} unidades",
                    "icon": product.image,
                },
            )
        )
    return blocks

stockear_ui_blocks = {
    "stock_listed": products_to_ui_blocks,
    "stock_updated": updated_products_to_ui_blocks,
}