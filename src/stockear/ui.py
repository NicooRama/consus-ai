from typing import Any

from core.formatting import format_amount, shop_label, week_days_label
from dsl.models import UIBlock
from stockear.models import (
    Discount,
    ProductPriceComparison,
    ReducedProductStock,
    ShoppingListItem,
    ShoppingListSearch,
    UpdatedProductStock,
)


def _format_quantity(q: float) -> str:
    return f"{int(q)}" if q == int(q) else f"{q}"


def _items(payload: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
    return payload if isinstance(payload, list) else [payload]


def products_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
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
    blocks: list[UIBlock] = []
    for raw in _items(payload):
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


def _discount_headline(discount: Discount) -> str:
    if discount.type == "percentage" and discount.value is not None:
        return f"{_format_quantity(discount.value)}% en {shop_label(discount.shopId)}"
    return f"{discount.name} en {shop_label(discount.shopId)}"


def _discount_rows(discount: Discount) -> list[UIBlock]:
    rows: list[UIBlock] = []
    if discount.paymentMethods:
        rows.append(
            UIBlock(
                component="card-row",
                props={"title": ", ".join(discount.paymentMethods), "description": "Medios de pago"},
            )
        )
    if discount.channels:
        canales = {"store": "En el local", "online": "Online"}
        rows.append(
            UIBlock(
                component="card-row",
                props={
                    "title": ", ".join(canales.get(c, c) for c in discount.channels),
                    "description": "Dónde aplica",
                },
            )
        )
    if discount.refundLimit is not None:
        periodo = {"weekly": "por semana", "monthly": "por mes"}.get(
            discount.refundLimit.type or "", ""
        )
        rows.append(
            UIBlock(
                component="card-row",
                props={
                    "title": f"{format_amount(discount.refundLimit.value)} {periodo}".strip(),
                    "description": "Tope de reintegro",
                },
            )
        )
    for condition in discount.conditions:
        rows.append(UIBlock(component="card-row", props={"title": condition}))
    return rows


def discounts_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        discount = Discount.model_validate(raw)
        emisor = discount.bank or discount.benefit
        detalle = week_days_label(discount.weekDays)
        if emisor:
            detalle = f"{detalle} con {shop_label(emisor)}"
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": _discount_headline(discount),
                    "description": detalle,
                    "items": _discount_rows(discount),
                },
            )
        )
    return blocks


def _price_label(shop) -> str:
    if shop.price is None:
        return "Sin precio"
    if shop.available is False:
        return f"{format_amount(shop.price)} (sin stock)"
    return format_amount(shop.price)


def price_comparison_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        product = ProductPriceComparison.model_validate(raw)
        cheapest = product.cheapest
        description = (
            f"Más barato en {shop_label(cheapest.shopId)}: {format_amount(cheapest.price)}"
            if cheapest is not None
            else ""
        )
        rows = [
            UIBlock(
                component="card-row",
                props={"title": shop_label(shop.shopId), "description": _price_label(shop)},
            )
            # Los que no tienen precio van al final.
            for shop in sorted(product.shops, key=lambda s: (s.price is None, s.price or 0))
        ]
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": product.name,
                    "description": description,
                    "icon": product.image,
                    "items": rows,
                },
            )
        )
    return blocks




def _units(quantity: float) -> str:
    return "1 unidad" if quantity == 1 else f"{_format_quantity(quantity)} unidades"


def shopping_list_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    """La lista entera en una sola tarjeta: es una lista, no un catálogo."""
    items = [ShoppingListItem.model_validate(raw) for raw in _items(payload)]
    return [
        UIBlock(
            component="card",
            props={
                "title": "Lista de compras",
                "description": f"{len(items)} {'producto' if len(items) == 1 else 'productos'}",
                "items": [
                    UIBlock(component="card-row", props={"title": item.name, "description": _units(item.quantity)})
                    for item in items
                ],
            },
        )
    ]


def _missing_label(missing: list[str]) -> str:
    if not missing:
        return "tiene todo"
    return f"falta {missing[0]}" if len(missing) == 1 else f"faltan {len(missing)}"


def shopping_list_search_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    """Primero el resumen por súper (dónde conviene), después un producto por tarjeta."""
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        search = ShoppingListSearch.model_validate(raw)
        best = search.recommendedShop
        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": (
                        f"Conviene {shop_label(best.shopId)}: {format_amount(best.total)}"
                        if best is not None
                        else "No encontré la lista en ningún súper"
                    ),
                    "description": f"{len(search.items)} productos buscados",
                    "items": [
                        UIBlock(
                            component="card-row",
                            props={
                                "title": shop_label(total.shopId),
                                "description": f"{format_amount(total.total)}, {_missing_label(total.missing)}",
                            },
                        )
                        for total in search.totals
                    ],
                },
            )
        )
        for item in search.items:
            cheapest = item.byShop[0] if item.byShop else None
            blocks.append(
                UIBlock(
                    component="card",
                    props={
                        "title": f"{item.name} x{_format_quantity(item.quantity)}",
                        "description": (
                            f"Más barato en {shop_label(cheapest.shopId)}: {format_amount(cheapest.price)}"
                            if cheapest is not None and cheapest.price is not None
                            else "No se encontró en ningún súper"
                        ),
                        "icon": item.image or "",
                        "items": [
                            UIBlock(
                                component="card-row",
                                props={
                                    "title": shop_label(shop.shopId),
                                    "description": (
                                        f"{format_amount(shop.price)} · {shop.product}"
                                        if shop.product
                                        else format_amount(shop.price)
                                    )
                                    if shop.price is not None
                                    else "Sin precio",
                                },
                            )
                            for shop in item.byShop
                        ],
                    },
                )
            )
    return blocks


stockear_ui_blocks = {
    "stock_listed": products_to_ui_blocks,
    "stock_updated": updated_products_to_ui_blocks,
    "discounts_found": discounts_to_ui_blocks,
    "prices_compared": price_comparison_to_ui_blocks,
    "shopping_list_listed": shopping_list_to_ui_blocks,
    "shopping_list_updated": shopping_list_to_ui_blocks,
    "shopping_list_searched": shopping_list_search_to_ui_blocks,
}
