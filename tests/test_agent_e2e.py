"""End-to-end tests del agente único.

Ejercitan el agente completo contra la API real de OpenAI, pero con las tools
del MCP de stockear reemplazadas por fakes (mismo nombre y mismo shape de
respuesta). Cada test cuesta fracciones de centavo y tarda unos segundos.

Se saltean solos si no hay OPENAI_API_KEY.

    pytest tests/test_agent_e2e.py -v
"""
import os

import pytest
from langchain_core.messages import AIMessage

pytestmark = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set — e2e tests need real OpenAI access",
)


# ---------- helpers ----------

async def _run(agent, text: str, thread_id: str, recursion_limit: int = 50):
    """Corre el agente con un recursion limit generoso para que no floten los e2e."""
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": text}]},
        {"configurable": {"thread_id": thread_id}, "recursion_limit": recursion_limit},
    )
    return result.get("messages", []) if isinstance(result, dict) else []


def _final_assistant_text(messages) -> str:
    """Último AIMessage con contenido y sin tool_calls pendientes."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and msg.content and not msg.tool_calls:
            return msg.content
    return ""


def _called(tool_calls, name: str) -> list[dict]:
    return [args for called_name, args in tool_calls if called_name == name]


# ---------- tests ----------

async def test_lists_stock_calls_the_mcp_tool(agent, tool_calls):
    messages = await _run(agent, "listame todos los productos en mi stock", "test-list")

    assert _called(tool_calls, "list_stock_products"), (
        f"Se esperaba una llamada a list_stock_products, hubo: {tool_calls}"
    )

    response = _final_assistant_text(messages).lower()
    assert response, "Se esperaba una respuesta no vacía"
    assert any(name in response for name in ["café", "cafe", "agua", "servilletas"]), (
        f"La respuesta debería mencionar algún producto, fue: {response}"
    )


async def test_adds_quantity_invokes_update(agent, tool_calls):
    # El stock fake tiene 5 cafés. La tool setea la cantidad absoluta,
    # así que "agregame 3" tiene que resolver a quantity=8.
    await _run(agent, "agregame 3 unidades de café", "test-add")

    updates = _called(tool_calls, "update_quantity_to_product_stock")
    assert updates, f"Se esperaba un update, hubo: {tool_calls}"
    assert updates[-1]["quantity"] > 5, f"Agregar debería subir de 5, fue: {updates[-1]}"


async def test_removes_quantity_invokes_update_with_lower_total(agent, tool_calls):
    # El stock fake tiene 5 cafés: "quitame 2" tiene que resolver a quantity=3.
    await _run(agent, "quitame 2 cafés", "test-remove")

    updates = _called(tool_calls, "update_quantity_to_product_stock")
    assert updates, f"Se esperaba un update, hubo: {tool_calls}"
    quantity = updates[-1]["quantity"]
    assert 0 <= quantity < 5, f"Quitar debería bajar de 5, fue: {updates[-1]}"


async def test_unrelated_query_does_not_touch_stock(agent, tool_calls):
    messages = await _run(agent, "hola, ¿qué tal tu día?", "test-hello")

    assert not tool_calls, f"Un saludo no debería invocar tools, hubo: {tool_calls}"
    assert _final_assistant_text(messages), "Se esperaba una respuesta al saludo"


async def test_response_does_not_meta_summarize(agent):
    """Valida la regla del prompt: pasar los datos, no narrar que se ejecutó una tool."""
    messages = await _run(agent, "listame mi stock", "test-no-meta")
    response = _final_assistant_text(messages).lower()

    forbidden = [
        "he listado los productos",
        "acabo de listar",
        "he consultado tu stock",
        "he actualizado tu inventario",
    ]
    found = [phrase for phrase in forbidden if phrase in response]
    assert not found, f"Frases meta prohibidas encontradas: {found}\nRespuesta: {response}"


async def test_response_is_tts_friendly(agent):
    """La salida la lee un TTS: nada de markdown ni listas."""
    messages = await _run(agent, "listame mi stock", "test-voice")
    response = _final_assistant_text(messages)

    forbidden = ["**", "##", "* ", "- ", "_"]
    found = [c for c in forbidden if c in response]
    assert not found, f"La respuesta no debería traer markdown, encontrado: {found}\n{response}"


async def test_memory_persists_across_turns(agent):
    """Mismo thread_id → el segundo turno conoce el contexto del primero."""
    thread = "test-memory"

    await _run(agent, "listame mi stock", thread)
    second = await _run(agent, "¿cuántos cafés tenía?", thread)
    response = _final_assistant_text(second).lower()

    assert "5" in response or "cinco" in response, (
        f"El segundo turno debería recordar los 5 cafés, fue: {response}"
    )


async def test_specific_product_question_narrows_the_listing(agent, tool_calls):
    """Preguntar por un producto puntual no debe traer el stock entero.

    Las tarjetas de la app se derivan del resultado de la tool: si el agente
    lista sin `search`, el usuario ve todo su stock para una sola pregunta.
    """
    await _run(agent, "¿cuántos cafés tengo?", "test-search")

    lists = _called(tool_calls, "list_stock_products")
    assert lists, f"Se esperaba un listado, hubo: {tool_calls}"
    assert lists[-1]["search"], (
        f"Una pregunta por un producto concreto debería usar search, fue: {lists[-1]}"
    )


async def test_follow_up_question_calls_the_tool_again(agent, tool_calls):
    """Un turno nuevo tiene que volver a consultar, no responder de memoria.

    Sin tool call no hay tool result, y sin tool result la app no dibuja tarjetas.
    """
    thread = "test-followup"
    await _run(agent, "¿cuántos cafés tengo?", thread)
    calls_after_first = len(_called(tool_calls, "list_stock_products"))

    await _run(agent, "¿y cuántas aguas?", thread)

    assert len(_called(tool_calls, "list_stock_products")) > calls_after_first, (
        f"La pregunta de seguimiento debería volver a listar, hubo: {tool_calls}"
    )


# ---------- descargas (movie-fetch) ----------

async def test_download_unambiguous_movie_searches_and_downloads(movie_agent, tool_calls):
    await _run(movie_agent, "Quiero descargar Interstellar", "test-movie-download")

    searches = _called(tool_calls, "buscar")
    assert searches, f"Se esperaba una búsqueda, hubo: {tool_calls}"
    assert "interstellar" in searches[0]["nombre"].lower()
    assert searches[0]["tipo"] == "pelicula"
    assert _called(tool_calls, "descargar"), f"Se esperaba que arranque la descarga, hubo: {tool_calls}"
    assert not _called(tool_calls, "estado"), "No debería consultar el estado recién arrancada"


async def test_download_series_uses_series_type_and_original_title(movie_agent, tool_calls):
    await _run(movie_agent, "Descargá la serie Los Soprano", "test-series-download")

    searches = _called(tool_calls, "buscar")
    assert searches, f"Se esperaba una búsqueda, hubo: {tool_calls}"
    assert searches[0]["tipo"] == "serie"
    assert "sopranos" in searches[0]["nombre"].lower()


async def test_ambiguous_title_asks_before_downloading(movie_agent, tool_calls):
    messages = await _run(movie_agent, "Descargame batman", "test-movie-ambiguous")

    assert not _called(tool_calls, "descargar"), f"Batman es ambiguo, no debería descargar: {tool_calls}"
    assert "?" in _final_assistant_text(messages), "Debería preguntar cuál Batman"


async def test_download_status_question_calls_estado(movie_agent, tool_calls):
    await _run(movie_agent, "¿cómo va la descarga?", "test-movie-status")

    assert _called(tool_calls, "estado"), f"Se esperaba una consulta de estado, hubo: {tool_calls}"
    assert not _called(tool_calls, "buscar")


async def test_delete_from_jellyfin_asks_first_then_deletes_exact_name(movie_agent, tool_calls):
    thread = "test-jellyfin-delete"
    messages = await _run(movie_agent, "borrá Interstellar de Jellyfin", thread)

    assert _called(tool_calls, "biblioteca"), f"Se esperaba buscar en la biblioteca, hubo: {tool_calls}"
    assert not _called(tool_calls, "eliminar"), f"No debería borrar sin confirmar: {tool_calls}"
    assert "?" in _final_assistant_text(messages), "Debería pedir confirmación"

    await _run(movie_agent, "sí, borrala", thread)

    deletes = _called(tool_calls, "eliminar")
    assert deletes, f"Confirmado, se esperaba eliminar, hubo: {tool_calls}"
    assert deletes[-1]["nombre"] == "Interstellar.2014.1080p.BluRay"


async def test_delete_one_season_passes_the_season(movie_agent, tool_calls):
    thread = "test-jellyfin-season"
    await _run(movie_agent, "sacá la temporada 2 de Los Soprano de Jellyfin", thread)
    await _run(movie_agent, "dale, confirmo", thread)

    deletes = _called(tool_calls, "eliminar")
    assert deletes, f"Se esperaba eliminar, hubo: {tool_calls}"
    assert deletes[-1] == {"nombre": "The Sopranos (1999)", "tipo": "serie", "temporada": 2}
