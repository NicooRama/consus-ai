"""Tests del mapeo determinístico tool MCP -> SemanticEvent -> UI blocks.

No pegan a la red ni a OpenAI: es lógica pura, y es la que reemplazó a la tool
`final_response` que antes tenía que llamar cada sub-agente.
"""
import json

from core.agent_run import _semantic_to_ui
from core.tool_events import event_for_tool_result


def _mcp_content(payload) -> list[dict]:
    """Shape real de un ToolMessage que viene de un server MCP."""
    return [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]


# ---------- tools sin UI asociada ----------

def test_unknown_tool_produces_no_event():
    assert event_for_tool_result("list_ingredients", _mcp_content([{"id": "ktchp"}])) is None


def test_missing_tool_name_produces_no_event():
    assert event_for_tool_result(None, _mcp_content([{"a": 1}])) is None


# ---------- resultados que no se pueden renderizar ----------

def test_plain_text_error_produces_no_event():
    content = [{"type": "text", "text": "list_stock_products fallo: 401 Unauthorized"}]
    assert event_for_tool_result("list_stock_products", content) is None


def test_empty_payload_produces_no_event():
    assert event_for_tool_result("list_stock_products", _mcp_content([])) is None
    assert event_for_tool_result("build_sandwich", _mcp_content({"count": 0, "sandwiches": []})) is None


def test_malformed_json_produces_no_event():
    assert event_for_tool_result("list_stock_products", [{"type": "text", "text": "{nope"}]) is None


# ---------- stockear ----------

def test_list_stock_products_maps_to_cards(sample_products_payload):
    event = event_for_tool_result("list_stock_products", _mcp_content(sample_products_payload))

    assert event is not None
    assert event.source == "stockear"
    assert event.type == "stock_listed"

    frame = _semantic_to_ui(event)
    assert frame["type"] == "ui_blocks"
    assert len(frame["blocks"]) == 3
    assert frame["blocks"][0]["component"] == "card"
    assert frame["blocks"][0]["props"]["title"] == "Café molido marca X 500g"
    assert frame["blocks"][0]["props"]["description"] == "5/10 unidades"


def test_update_quantity_maps_to_updated_card():
    payload = [
        {
            "_id": "stock-cafe",
            "name": "Café molido marca X 500g",
            "image": "",
            "prevStockQuantity": 5.0,
            "newStockQuantity": 8.0,
            "desiredQuantity": 10.0,
        }
    ]
    event = event_for_tool_result("update_quantity_to_product_stock", _mcp_content(payload))

    assert event is not None and event.type == "stock_updated"
    frame = _semantic_to_ui(event)
    assert frame["blocks"][0]["props"]["description"] == "Nueva cantidad: 8 unidades"


# ---------- poke-collection ----------

def test_pokeballs_map_to_card_with_rows_in_order():
    payload = [
        {
            "name": "charmander",
            "number": 4,
            "gender": "male",
            "variant": "normal",
            "form": "charmander",
            "image": "charmander.png",
            "pokeballs": [
                {"name": "Repeat Ball", "key": "repeat-ball", "image": "repeat.png"},
                {"name": "Ultra Ball", "key": "ultraball", "image": "ultra.png"},
            ],
        }
    ]
    event = event_for_tool_result("search_best_pokeball_for_pokemon", _mcp_content(payload))

    assert event is not None and event.type == "pokemon_pokeballs_found"
    frame = _semantic_to_ui(event)
    rows = frame["blocks"][0]["props"]["items"]
    # El orden de las pokébolas es la recomendación: no se puede alterar.
    assert [r["props"]["title"] for r in rows] == ["Repeat Ball", "Ultra Ball"]


def test_search_pokemon_evolutions_reuses_the_pokemon_renderer():
    pokemon = {
        "id": 25,
        "number": 25,
        "name": "pikachu",
        "specieId": 25,
        "evolutionChainId": 10,
        "generation": 1,
        "image": {"normal": "pikachu.png", "shiny": "pikachu-shiny.png"},
        "hasFemaleVariant": True,
        "region": "original",
        "gender": "male",
        "forms": [],
        "isMega": False,
        "isGigantamax": False,
    }
    event = event_for_tool_result("search_pokemon_evolutions", _mcp_content([pokemon]))

    assert event is not None and event.type == "pokemon_info_found"
    frame = _semantic_to_ui(event)
    assert frame["blocks"][0]["props"]["title"] == "Pikachu"


# ---------- sv-sandwich ----------

def test_build_sandwich_unwraps_the_envelope():
    envelope = {
        "count": 1,
        "returned": 1,
        "sandwiches": [
            {
                "image": "sandwich.jpg",
                "fillings": [{"id": "bnn", "name": "Banana", "count": 1, "image": "bnn.png"}],
                "condiments": [{"id": "but", "name": "Butter", "count": 1, "image": "but.png"}],
                "powers": [
                    {"mealPower": "Catching", "mealPowerIndex": 1, "type": "Bug", "typeIndex": 6, "level": 1}
                ],
                "requiredPieceDrops": [],
                "optionalPieceDrops": [],
                "score": 6,
            }
        ],
    }
    event = event_for_tool_result("build_sandwich", _mcp_content(envelope))

    assert event is not None and event.type == "sandwiches_created"
    frame = _semantic_to_ui(event)
    props = frame["blocks"][0]["props"]
    assert props["description"] == "Catching Bug Lv. 1"
    # Los ingredientes NO se traducen.
    assert [r["props"]["title"] for r in props["items"]] == ["Banana x1", "Butter x1"]


def test_find_recipes_uses_the_recipe_name():
    envelope = {
        "count": 1,
        "returned": 1,
        "recipes": [
            {
                "number": "1",
                "name": "Jambon-Beurre",
                "fillings": [{"id": "ham", "name": "Ham", "count": 1, "image": "ham.png"}],
                "condiments": [{"id": "but", "name": "Butter", "count": 1, "image": "but.png"}],
                "powers": [
                    {"mealPower": "Catching", "mealPowerIndex": 1, "type": "Bug", "typeIndex": 6, "level": 1}
                ],
                "imagePath": "sandwich/1.jpg",
                "gameLocation": "Start",
                "score": 6,
            }
        ],
    }
    event = event_for_tool_result("find_recipes", _mcp_content(envelope))

    assert event is not None and event.type == "recipes_found"
    frame = _semantic_to_ui(event)
    assert frame["blocks"][0]["props"]["title"] == "#1 Jambon-Beurre"


# ---------- tools locales (finance) ----------

def test_string_content_is_supported_for_local_tools(sample_products_payload):
    """Las tools locales devuelven un string pelado, no bloques de contenido."""
    event = event_for_tool_result(
        "list_stock_products", json.dumps(sample_products_payload, ensure_ascii=False)
    )
    assert event is not None and event.type == "stock_listed"


# ---------- stockear: descuentos y comparación de precios ----------

def test_discounts_map_to_cards():
    payload = [
        {
            "_id": "6a88147b5bb80d0c47892ae2",
            "name": "30% DE DESCUENTO",
            "shopId": "coto",
            "description": "30% DE DESCUENTO",
            "value": 30,
            "type": "percentage",
            "weekDays": ["thursday"],
            "channels": ["store"],
            "bank": "columbia",
            "paymentMethods": ["Tarjetas de crédito Visa", "Mastercard"],
            "refundLimit": {"value": 12000, "type": "weekly"},
            "conditions": ["Aplican exclusiones."],
            "startDate": "2026-08-27T00:00:00.000Z",
            "endDate": "2026-08-27T00:00:00.000Z",
        }
    ]
    event = event_for_tool_result("search_discounts", _mcp_content(payload))

    assert event is not None and event.type == "discounts_found"
    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["title"] == "30% en Coto"
    assert props["description"] == "los jueves con Columbia"
    rows = {r["props"].get("description"): r["props"]["title"] for r in props["items"]}
    assert rows["Tope de reintegro"] == "$12.000 por semana"
    assert rows["Dónde aplica"] == "En el local"


def test_discount_without_week_days_says_every_day():
    payload = [{"name": "2x1", "shopId": "carrefour", "type": "other", "weekDays": []}]
    event = event_for_tool_result("search_discounts", _mcp_content(payload))

    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["title"] == "2x1 en Carrefour"
    assert props["description"] == "todos los días"


def test_price_comparison_sorts_shops_by_price():
    payload = [
        {
            "name": "Fernet Branca botella 750 cc.",
            "ean": "7790290101602",
            "image": "fernet.jpg",
            "cheapest": {"shopId": "carrefour", "price": 18400},
            "shops": [
                {"shopId": "dia", "price": 19700, "available": True},
                {"shopId": "carrefour", "price": 18400, "available": True},
                {"shopId": "jumbo", "price": 18900, "available": False},
            ],
        }
    ]
    event = event_for_tool_result("compare_product_prices", _mcp_content(payload))

    assert event is not None and event.type == "prices_compared"
    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["description"] == "Más barato en Carrefour: $18.400"
    assert [r["props"]["title"] for r in props["items"]] == ["Carrefour", "Jumbo", "Día"]
    assert props["items"][1]["props"]["description"] == "$18.900 (sin stock)"


def test_price_comparison_handles_shops_without_price():
    """Los productos discontinuados vienen sin `price` y con `listPrice: 0`."""
    payload = [
        {
            "name": "Fernet Branca 750 cc.",
            "ean": "7790290001193",
            "image": "fernet.jpg",
            "shops": [
                {"shopId": "carrefour", "listPrice": 0, "available": False},
                {"shopId": "jumbo", "price": 5600, "listPrice": 5600, "available": False},
            ],
        }
    ]
    event = event_for_tool_result("compare_product_prices", _mcp_content(payload))

    assert event is not None
    props = _semantic_to_ui(event)["blocks"][0]["props"]
    # Sin `cheapest` no hay headline de precio, pero la tarjeta se arma igual.
    assert props["description"] == ""
    assert [r["props"]["description"] for r in props["items"]] == [
        "$5.600 (sin stock)",
        "Sin precio",
    ]
