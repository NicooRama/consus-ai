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


# ---------- pokemon-go: CP de captura de incursiones ----------

def test_raid_catch_cp_shows_both_max_values():
    payload = {
        "resolved": True,
        "pokemon": {
            "formId": "LUGIA",
            "name": "Lugia",
            "nameEs": "Lugia",
            "formKind": "base",
            "dexNr": 249,
            "types": ["Psychic", "Flying"],
            "stats": {"attack": 193, "defense": 310, "stamina": 235},
        },
        "catchPokemon": None,
        "catchCp": {
            "min": 2028,
            "max": 2115,
            "minBoosted": 2535,
            "maxBoosted": 2645,
            "level": 20,
            "boostedLevel": 25,
            "ivFloor": 10,
        },
        "bossCp": None,
        "otherForms": [],
    }
    event = event_for_tool_result("get_raid_catch_cp", _mcp_content(payload))

    assert event is not None
    assert event.source == "pokemon_go"
    assert event.type == "raid_catch_cp_found"

    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["title"] == "Lugia"
    assert props["description"] == "Psychic · Flying"
    assert props["icon"].endswith("/249.png")
    assert [(r["props"]["title"], r["props"]["description"]) for r in props["items"]] == [
        ("2.115", "CP máximo"),
        ("2.645", "CP máximo con clima potenciado"),
    ]


def test_mega_raid_card_is_titled_by_the_pokemon_you_catch():
    """En una raid mega el jefe es la mega, pero se captura la forma base."""
    payload = {
        "resolved": True,
        "pokemon": {
            "formId": "CHARIZARD_MEGA_X",
            "name": "Mega Charizard X",
            "nameEs": "Mega-Charizard X",
            "formKind": "mega",
            "dexNr": 6,
            "types": ["Fire", "Dragon"],
        },
        "catchPokemon": {
            "formId": "CHARIZARD",
            "name": "Charizard",
            "nameEs": "Charizard",
            "formKind": "base",
            "dexNr": 6,
            "types": ["Fire", "Flying"],
        },
        "catchCp": {"min": 1574, "max": 1651, "minBoosted": 1968, "maxBoosted": 2064},
        "bossCp": {"tier": "mega", "tierLabel": "Mega", "cp": 53260},
    }
    event = event_for_tool_result("get_raid_catch_cp", _mcp_content(payload))

    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["title"] == "Charizard"
    assert props["description"] == "Captura de Mega-Charizard X"
    rows = [(r["props"]["title"], r["props"]["description"]) for r in props["items"]]
    assert rows == [
        ("1.651", "CP máximo"),
        ("2.064", "CP máximo con clima potenciado"),
        ("53.260", "CP del jefe en la incursión (Mega)"),
    ]


def test_regional_form_gets_no_sprite():
    """Los sprites se indexan por dexNr: el de Ninetales de Alola sería el común."""
    payload = {
        "resolved": True,
        "pokemon": {
            "formId": "NINETALES_ALOLA",
            "name": "Alolan Ninetales",
            "nameEs": "Ninetales de Alola",
            "formKind": "regional",
            "dexNr": 38,
            "types": ["Ice", "Fairy"],
        },
        "catchCp": {"min": 1235, "max": 1302, "minBoosted": 1544, "maxBoosted": 1628},
    }
    event = event_for_tool_result("get_raid_catch_cp", _mcp_content(payload))

    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["title"] == "Ninetales de Alola"
    assert props["icon"] is None


def test_unresolved_pokemon_produces_no_card():
    payload = {
        "resolved": False,
        "found": False,
        "message": "No hay ningun Pokemon que coincida con 'mewthree'.",
        "suggestions": [],
    }
    event = event_for_tool_result("get_raid_catch_cp", _mcp_content(payload))

    # El evento existe pero no hay CP que mostrar: no se emiten bloques.
    assert event is not None
    assert _semantic_to_ui(event)["blocks"] == []


def test_current_raid_bosses_unwrap_and_render():
    envelope = {
        "count": 1,
        "fetchedAt": "2026-08-27T00:42:39.892Z",
        "stale": False,
        "bosses": [
            {
                "tier": "lvl5",
                "tierLabel": "Tier 5 (legendaria)",
                "shadow": False,
                "formId": "LUNALA",
                "name": "Lunala",
                "nameEs": "Lunala",
                "types": ["Psychic", "Ghost"],
                "shiny": False,
                "weatherBoost": ["windy", "fog"],
                "catchCp": {"min": 2219, "max": 2310, "minBoosted": 2774, "maxBoosted": 2887},
                "bossCp": 47461,
            }
        ],
    }
    event = event_for_tool_result("get_current_raid_bosses", _mcp_content(envelope))

    assert event is not None and event.type == "raid_bosses_found"
    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["title"] == "Lunala"
    assert props["description"] == "Tier 5 (legendaria)"
    assert [(r["props"]["title"], r["props"]["description"]) for r in props["items"]] == [
        ("2.310", "CP máximo"),
        ("2.887", "CP máximo con clima potenciado"),
        ("47.461", "CP del jefe en la incursión"),
    ]


# ---------- filtro local de productos ----------

def test_search_filter_narrows_to_matching_products(sample_products_payload):
    from stockear.tools import filter_products

    result = filter_products(sample_products_payload, "cafe")
    assert [p["name"] for p in result] == ["Café molido marca X 500g"]


def test_search_filter_ignores_accents_and_case(sample_products_payload):
    from stockear.tools import filter_products

    assert filter_products(sample_products_payload, "CAFÉ") == filter_products(
        sample_products_payload, "cafe"
    )


def test_search_filter_requires_all_terms_when_possible(sample_products_payload):
    from stockear.tools import filter_products

    # "agua mineral" describe al producto aunque su nombre no diga "mineral":
    # el filtro estricto no deja nada, así que cae al que sí matchea "agua".
    result = filter_products(sample_products_payload, "agua mineral")
    assert [p["name"] for p in result] == ["Agua mineral villa del sur 2.25L"]


def test_search_filter_without_search_returns_everything(sample_products_payload):
    from stockear.tools import filter_products

    assert filter_products(sample_products_payload, None) == sample_products_payload
    assert filter_products(sample_products_payload, "   ") == sample_products_payload


def test_search_filter_returns_empty_when_nothing_matches(sample_products_payload):
    from stockear.tools import filter_products

    assert filter_products(sample_products_payload, "quinoa") == []


# ---------- poke-collection: estado dentro de una colección ----------

def _collection_entry(name: str, number: int, collected: dict | None) -> dict:
    return {
        "id": number,
        "number": number,
        "name": name,
        "image": {
            "normal": f"https://sprites/{number}.png",
            "shiny": f"https://sprites/shiny/{number}.png",
        },
        "collected": collected,
    }


def test_collection_line_marks_owned_and_missing():
    envelope = {
        "evolutionChainId": 2,
        "pokemons": [
            _collection_entry(
                "charmander",
                4,
                {"status": "owned", "variant": "shiny", "variants": {"home": "owned"}},
            ),
            _collection_entry("charmeleon", 5, None),
        ],
    }
    event = event_for_tool_result("search_pokemon_in_collection", _mcp_content(envelope))

    assert event is not None
    assert event.source == "poke_collection"
    assert event.type == "collection_line_found"

    blocks = _semantic_to_ui(event)["blocks"]
    owned, missing = blocks[0]["props"], blocks[1]["props"]

    assert owned["title"] == "Charmander"
    assert owned["description"] == "Lo tenés · shiny"
    # Si lo tiene shiny, la tarjeta muestra el sprite shiny.
    assert owned["icon"] == "https://sprites/shiny/4.png"
    assert owned["items"][0]["props"] == {"title": "Home", "description": "Lo tenés"}

    assert missing["title"] == "Charmeleon"
    assert missing["description"] == "Te falta"
    assert missing["icon"] == "https://sprites/5.png"
    assert missing["items"] == []


def test_collection_line_with_nothing_collected():
    """El caso que hacía alucinar al modelo: la línea entera sin coleccionar."""
    envelope = {
        "evolutionChainId": 67,
        "pokemons": [
            _collection_entry("eevee", 133, None),
            _collection_entry("vaporeon", 134, None),
        ],
    }
    event = event_for_tool_result("search_pokemon_in_collection", _mcp_content(envelope))

    blocks = _semantic_to_ui(event)["blocks"]
    assert [b["props"]["description"] for b in blocks] == ["Te falta", "Te falta"]


def test_collection_line_keeps_unknown_status_verbatim():
    envelope = {
        "pokemons": [
            _collection_entry("eevee-gmax", 10205, {"status": "shipped", "variant": "shiny"}),
            _collection_entry("sylveon", 700, {"status": "algo-nuevo", "variant": "normal"}),
        ]
    }
    event = event_for_tool_result("search_pokemon_in_collection", _mcp_content(envelope))

    blocks = _semantic_to_ui(event)["blocks"]
    assert blocks[0]["props"]["description"] == "Enviado · shiny"
    # Un estado que no conocemos se muestra tal cual antes que traducirlo mal.
    assert blocks[1]["props"]["description"] == "Algo-nuevo · normal"


def test_empty_collection_line_produces_no_blocks():
    envelope = {"evolutionChainId": None, "pokemons": []}
    assert event_for_tool_result("search_pokemon_in_collection", _mcp_content(envelope)) is None


def test_user_collections_map_to_cards():
    payload = [
        {"_id": "6610d82dfeb8ccffa1b93cc0", "name": "Pokemon GO"},
        {"_id": "6a8e20a7a24bfe7a8786c232", "name": "Pokemon Legacy Gen I"},
    ]
    event = event_for_tool_result("list_user_collections", _mcp_content(payload))

    assert event is not None and event.type == "user_collections_listed"
    blocks = _semantic_to_ui(event)["blocks"]
    assert [b["props"]["title"] for b in blocks] == ["Pokemon GO", "Pokemon Legacy Gen I"]


# ---------- recorte del payload de colección ----------

def test_slim_collection_line_drops_noise_but_keeps_collected():
    from poke_collection.tools import slim_collection_line

    raw = {
        "evolutionChainId": 2,
        "pokemons": [
            {
                "id": 4,
                "number": 4,
                "name": "charmander",
                "specieId": 4,
                "generation": 1,
                "region": "original",
                "forms": [{"name": "charmander", "url": "https://..."}],
                "pokedexNumbers": [{"entryNumber": 4, "pokedex": {"name": "national"}}] * 10,
                "image": {"normal": "n.png", "shiny": "s.png"},
                "collected": {
                    "_id": "66115d4d98cfb2ec9fe54f28",
                    "userId": "62a0c623bbf5e50016db77ab",
                    "collectionId": "6610d82dfeb8ccffa1b93cc0",
                    "__v": 0,
                    "observations": [],
                    "status": "owned",
                    "variant": "shiny",
                    "variants": {"home": "owned"},
                    "gender": "male",
                    "quantity": 0,
                },
            }
        ],
    }
    slim = slim_collection_line(raw)
    entry = slim["pokemons"][0]

    assert set(entry) == {"id", "number", "name", "image", "collected"}
    assert set(entry["collected"]) == {"status", "variant", "variants", "gender", "quantity"}
    assert entry["image"] == {"normal": "n.png", "shiny": "s.png"}


def test_slim_collection_line_preserves_null_collected():
    from poke_collection.tools import slim_collection_line

    raw = {"pokemons": [{"id": 133, "number": 133, "name": "eevee", "collected": None}]}
    entry = slim_collection_line(raw)["pokemons"][0]

    # Perder este null sería peor que el ruido que sacamos: es "te falta".
    assert "collected" in entry and entry["collected"] is None


# ---------- movie-fetch ----------

def _download(**overrides) -> dict:
    """Shape real de `estado` / `descargar` del MCP de movie-fetch."""
    return {
        "hash": "53666f631ce2281ad3ec397f843a62f82d65887a",
        "nombre": "Night of the Living Dead 1968 Remastered 720p BluRay x264",
        "tipo": "pelicula",
        "progreso": "45.3%",
        "tamano_gb": 0.97,
        "velocidad_mb_s": 3.2,
        "seeders": 12,
        "eta_min": 4,
        "estado_qbittorrent": "downloading",
        "organizado": False,
        **overrides,
    }


def test_search_results_map_to_cards():
    payload = [
        {"id": "abc123", "nombre": "Interstellar 2014 1080p", "tamano_gb": 2.4,
         "seeders": 1500, "fuente": "piratebay"},
        {"id": "def456", "nombre": "Interstellar 2014 2160p", "tamano_gb": 60.0, "seeders": 80},
    ]
    event = event_for_tool_result("buscar", _mcp_content(payload))

    assert event is not None
    assert event.source == "movie_fetch" and event.type == "torrents_found"

    blocks = _semantic_to_ui(event)["blocks"]
    assert [(b["props"]["title"], b["props"]["description"]) for b in blocks] == [
        ("Interstellar 2014 1080p", "2,4 GB · 1.500 seeders · piratebay"),
        ("Interstellar 2014 2160p", "60 GB · 80 seeders"),
    ]


def test_empty_search_produces_no_event():
    assert event_for_tool_result("buscar", _mcp_content([])) is None


def test_download_started_shows_progress_speed_and_eta():
    payload = {"ya_existia": False, **_download()}
    event = event_for_tool_result("descargar", _mcp_content(payload))

    assert event is not None and event.type == "download_started"
    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["description"] == "Película · Descargando"
    assert [(r["props"]["title"], r["props"]["description"]) for r in props["items"]] == [
        ("45,3%", "Progreso"),
        ("0,97 GB", "Tamaño"),
        ("3,2 MB/s", "Velocidad"),
        ("4 min", "Tiempo restante"),
    ]


def test_organized_download_says_it_is_in_jellyfin():
    payload = [_download(progreso="100.0%", organizado=True, estado_qbittorrent="stalledUP",
                         destino="/home/consus/Media/Movies", eta_min=None)]
    event = event_for_tool_result("estado", _mcp_content(payload))

    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["description"] == "Película · Lista en Jellyfin"
    # Terminada: no tiene sentido mostrar velocidad ni tiempo restante
    assert [r["props"]["description"] for r in props["items"]] == ["Progreso", "Tamaño"]


def test_stalled_download_without_seeders_says_no_sources():
    payload = [_download(tipo="serie", estado_qbittorrent="stalledDL", seeders=0, eta_min=None)]
    props = _semantic_to_ui(event_for_tool_result("estado", _mcp_content(payload)))["blocks"][0]["props"]

    assert props["description"] == "Serie · Sin fuentes"


def test_download_with_organize_error_shows_it():
    payload = [_download(progreso="100.0%", error="Permission denied")]
    props = _semantic_to_ui(event_for_tool_result("estado", _mcp_content(payload)))["blocks"][0]["props"]

    assert props["description"] == "Película · Error al organizarla"
    assert props["items"][-1]["props"] == {"title": "Permission denied", "description": "Error"}


def test_cancelar_has_no_ui():
    payload = {"cancelado": "Interstellar 2014 1080p", "archivos_borrados": True}
    assert event_for_tool_result("cancelar", _mcp_content(payload)) is None


def test_library_lists_movies_and_series():
    payload = [
        {"nombre": "Interstellar.2014.1080p", "tipo": "pelicula", "tamano_gb": 2.4},
        {"nombre": "The Sopranos (1999)", "tipo": "serie", "tamano_gb": 48.0, "temporadas": [1, 2, 3]},
    ]
    event = event_for_tool_result("biblioteca", _mcp_content(payload))

    assert event is not None and event.type == "library_listed"
    blocks = _semantic_to_ui(event)["blocks"]
    assert [(b["props"]["title"], b["props"]["description"]) for b in blocks] == [
        ("Interstellar.2014.1080p", "Película · 2,4 GB"),
        ("The Sopranos (1999)", "Serie · 3 temporadas · 48 GB"),
    ]


def test_library_deletion_shows_what_was_freed():
    payload = {"eliminado": "The Sopranos (1999)", "tipo": "serie", "temporada": 2, "tamano_gb": 8.1,
               "descargas_borradas": ["The.Sopranos.S02.1080p"]}
    event = event_for_tool_result("eliminar", _mcp_content(payload))

    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props["description"] == "Temporada 2 · Eliminada de Jellyfin"
    assert [(r["props"]["title"], r["props"]["description"]) for r in props["items"]] == [
        ("8,1 GB", "Liberado de la biblioteca"),
        ("The.Sopranos.S02.1080p", "Descarga borrada"),
    ]


def test_aborted_deletion_produces_no_card():
    payload = {"success": False, "message": "No se borró nada: falta confirmación explícita del usuario."}
    assert event_for_tool_result("eliminar", _mcp_content(payload)) is None


# ---------- stockear: lista de compras ----------

def test_shopping_list_renders_one_card_per_item_with_its_photo():
    payload = [
        {"_id": "1", "name": "Leche", "quantity": 1, "image": "leche.jpg"},
        {"_id": "2", "name": "Huevos", "quantity": 24},
    ]
    event = event_for_tool_result("list_shopping_list", _mcp_content(payload))

    assert event is not None and event.type == "shopping_list_listed"
    blocks = _semantic_to_ui(event)["blocks"]
    assert [b["props"] for b in blocks] == [
        {"title": "Leche", "description": "1 unidad", "icon": "leche.jpg"},
        # La foto se busca en segundo plano: recién agregado puede no tenerla.
        {"title": "Huevos", "description": "24 unidades", "icon": ""},
    ]


def test_adding_to_shopping_list_shows_the_updated_list():
    payload = {"message": "ok", "added": ["pan"], "list": [{"_id": "1", "name": "Pan", "quantity": 2}]}
    event = event_for_tool_result("add_to_shopping_list", _mcp_content(payload))

    assert event is not None and event.type == "shopping_list_updated"
    props = _semantic_to_ui(event)["blocks"][0]["props"]
    assert props == {"title": "Pan", "description": "2 unidades", "icon": ""}


def test_emptying_the_shopping_list_produces_no_cards():
    payload = {"removed": ["Pan"], "notFound": [], "ambiguous": [], "list": []}
    assert event_for_tool_result("remove_from_shopping_list", _mcp_content(payload)) is None


def test_shopping_list_search_shows_totals_and_one_card_per_item():
    payload = {
        "shops": ["coto", "carrefour"],
        "itemCount": 2,
        "recommendedShop": {"shopId": "coto", "total": 45300, "found": 2, "missing": []},
        "totals": [
            {"shopId": "coto", "total": 45300, "found": 2, "missing": []},
            {"shopId": "carrefour", "total": 41200, "found": 1, "missing": ["Yerba"]},
        ],
        "items": [
            {
                "_id": "1",
                "name": "Leche",
                "quantity": 2,
                "found": True,
                "image": "leche.jpg",
                "cheapest": {"shopId": "carrefour", "product": "Leche Carrefour", "price": 1200},
                "byShop": [
                    {"shopId": "carrefour", "product": "Leche Carrefour", "price": 1200},
                    {"shopId": "coto", "product": "Leche Serenísima", "price": 1500},
                ],
            },
            {"_id": "2", "name": "Yerba", "quantity": 1, "found": False, "byShop": []},
        ],
    }
    event = event_for_tool_result("search_shopping_list_in_shops", _mcp_content(payload))

    assert event is not None and event.type == "shopping_list_searched"
    blocks = _semantic_to_ui(event)["blocks"]
    assert len(blocks) == 3
    summary = blocks[0]["props"]
    assert summary["title"] == "Conviene Coto: $45.300"
    assert [r["props"]["description"] for r in summary["items"]] == ["$45.300, tiene todo", "$41.200, falta Yerba"]
    leche = blocks[1]["props"]
    assert leche["title"] == "Leche x2"
    assert leche["description"] == "Más barato en Carrefour: $1.200"
    assert leche["items"][0]["props"] == {"title": "Carrefour", "description": "$1.200 · Leche Carrefour"}
    assert blocks[2]["props"]["description"] == "No se encontró en ningún súper"


# ---------- poke-collection: 100% de la colección de GO ----------

def _hundo_envelope(**extra) -> dict:
    return {
        **extra,
        "anchor": {"key": "CHARMANDER", "name": "Charmander", "nameEs": "Charmander"},
        "pokemons": [
            {"key": "CHARMANDER", "name": "Charmander", "dexNr": 4, "kind": "base",
             "image": "https://go/4.png", "hundo": "owned"},
            {"key": "CHARMELEON", "name": "Charmeleon", "dexNr": 5, "kind": "base",
             "image": "https://go/5.png", "hundo": "transfer"},
            {"key": "CHARIZARD", "name": "Charizard", "dexNr": 6, "kind": "base",
             "image": "https://go/6.png", "hundo": None},
        ],
        "summary": {"total": 3, "owned": 1, "transfer": 1, "missing": 1},
    }


def test_go_hundos_map_each_family_member_to_a_card():
    event = event_for_tool_result("search_go_hundos", _mcp_content(_hundo_envelope()))

    assert event is not None
    assert event.source == "poke_collection"
    assert event.type == "go_hundos_found"

    blocks = _semantic_to_ui(event)["blocks"]
    assert [b["props"]["title"] for b in blocks] == ["Charmander", "Charmeleon", "Charizard"]
    assert [b["props"]["description"] for b in blocks] == [
        "100% · Lo tenés",
        "100% · En camino",
        "100% · Te falta",
    ]
    assert blocks[0]["props"]["icon"] == "https://go/4.png"


def test_go_hundos_prefer_the_spanish_name():
    envelope = {
        "pokemons": [
            {"key": "VULPIX_ALOLA", "name": "Vulpix (Alola)", "nameEs": "Vulpix (Alola) ES",
             "hundo": None},
        ]
    }
    event = event_for_tool_result("search_go_hundos", _mcp_content(envelope))
    assert _semantic_to_ui(event)["blocks"][0]["props"]["title"] == "Vulpix (Alola) ES"


def test_go_hundos_not_found_produces_no_card():
    envelope = {"anchor": None, "pokemons": [], "summary": {"total": 0}}
    assert event_for_tool_result("search_go_hundos", _mcp_content(envelope)) is None


def test_update_go_hundo_status_renders_the_updated_family():
    envelope = _hundo_envelope(updated=["CHARMANDER"], status="owned")
    event = event_for_tool_result("update_go_hundo_status", _mcp_content(envelope))

    assert event is not None and event.type == "go_hundos_updated"
    assert len(_semantic_to_ui(event)["blocks"]) == 3


def test_update_go_hundo_status_error_produces_no_card():
    content = [{"type": "text", "text": "No se pudo marcar el 100%: PATCH ... -> 404"}]
    assert event_for_tool_result("update_go_hundo_status", content) is None


def test_go_hundos_female_gets_its_own_card():
    envelope = {
        "pokemons": [
            {"key": "PIKACHU", "name": "Pikachu", "kind": "base", "hundo": "owned"},
            {"key": "PIKACHU_FEMALE", "name": "Pikachu ♀", "nameEs": "Pikachu ♀",
             "kind": "female", "gender": "female", "hundo": None},
        ]
    }
    event = event_for_tool_result("search_go_hundos", _mcp_content(envelope))

    blocks = _semantic_to_ui(event)["blocks"]
    assert [(b["props"]["title"], b["props"]["description"]) for b in blocks] == [
        ("Pikachu", "100% · Lo tenés"),
        ("Pikachu ♀", "100% · Te falta"),
    ]
