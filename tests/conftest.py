import json
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load .env before any test module evaluates os.getenv(...) at import time
# (e.g. the pytestmark skip in test_agent_e2e.py).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest
import pytest_asyncio
from langchain_core.tools import tool

from stockear.tools import filter_products


@pytest.fixture
def sample_products_payload():
    """Shape que devuelve `list_stock_products` del MCP de stockear."""
    return [
        {
            "_id": "stock-cafe",
            "name": "Café molido marca X 500g",
            "image": "",
            "unit": "un",
            "presentationQuantity": 1,
            "quantity": 5.0,
            "desiredQuantity": 10.0,
        },
        {
            "_id": "stock-agua",
            "name": "Agua mineral villa del sur 2.25L",
            "image": "",
            "unit": "un",
            "presentationQuantity": 1,
            "quantity": 3.0,
            "desiredQuantity": 6.0,
        },
        {
            "_id": "stock-servilletas",
            "name": "Servilletas blancas",
            "image": "",
            "unit": "un",
            "presentationQuantity": 1,
            "quantity": 12.0,
            "desiredQuantity": 24.0,
        },
    ]


@pytest.fixture
def tool_calls():
    """Registro de las tool calls que hizo el agente durante el test."""
    return []


@pytest.fixture
def fake_mcp_tools(sample_products_payload, tool_calls):
    """Tools que imitan a las del MCP de stockear (mismo nombre, mismo shape).

    Devuelven JSON como string, igual que el server MCP real, para que
    `core.tool_events` las traduzca a UI blocks exactamente igual.
    """

    @tool
    async def list_stock_products(
        search: str | None = None, stock_level: str | None = None
    ) -> str:
        """Lista los productos del stock del usuario.

        Usá `search` (nombre o parte del nombre) para acotar el listado a los
        productos que le interesan al usuario; sin él se devuelve todo el stock.
        """
        tool_calls.append(
            ("list_stock_products", {"search": search, "stock_level": stock_level})
        )
        # Mismo filtro que aplica el adaptador real sobre la tool del MCP.
        return json.dumps(
            filter_products(sample_products_payload, search), ensure_ascii=False
        )

    @tool
    async def update_quantity_to_product_stock(product_id: str, quantity: float) -> str:
        """Modifica la cantidad de un producto en el stock.

        `product_id` es el `_id` que devuelve `list_stock_products`.
        """
        tool_calls.append(
            ("update_quantity_to_product_stock", {"product_id": product_id, "quantity": quantity})
        )
        previous = next(
            (p for p in sample_products_payload if p["_id"] == product_id),
            sample_products_payload[0],
        )
        return json.dumps(
            [
                {
                    "_id": product_id,
                    "name": previous["name"],
                    "image": previous["image"],
                    "prevStockQuantity": previous["quantity"],
                    "newStockQuantity": quantity,
                    "desiredQuantity": previous["desiredQuantity"],
                }
            ],
            ensure_ascii=False,
        )

    return [list_stock_products, update_quantity_to_product_stock]


@pytest_asyncio.fixture
async def agent(fake_mcp_tools):
    from assistant.agent import build_agent

    return await build_agent(tools=fake_mcp_tools)


@pytest.fixture
def fake_movie_tools(tool_calls):
    """Tools que imitan a las del MCP de movie-fetch (mismo nombre, mismo shape)."""
    from typing import Literal

    @tool
    async def buscar(
        nombre: str, tipo: Literal["pelicula", "serie"] = "pelicula", limite: int = 10
    ) -> str:
        """Busca torrents de una película o serie. Devuelve resultados ordenados por
        seeders, cada uno con un `id` para pasarle a `descargar`.

        Películas: nombre + año. Series: nombre + temporada. Usala cuando el usuario
        quiere bajar algo nuevo; para ver descargas en curso está `estado`.
        """
        tool_calls.append(("buscar", {"nombre": nombre, "tipo": tipo}))
        title = nombre.strip()
        return json.dumps(
            [
                {"id": "r1", "nombre": f"{title} 1080p BluRay x264", "tamano_gb": 2.4,
                 "seeders": 1500, "fuente": "piratebay"},
                {"id": "r2", "nombre": f"{title} 720p WEB", "tamano_gb": 1.1,
                 "seeders": 400, "fuente": "piratebay"},
            ],
            ensure_ascii=False,
        )

    @tool
    async def descargar(id: str, tipo: Literal["pelicula", "serie"] | None = None) -> str:
        """Empieza a descargar un resultado de `buscar` usando su `id`. Vuelve enseguida
        con el `hash` de la descarga; cuando termina se organiza sola para Jellyfin."""
        tool_calls.append(("descargar", {"id": id, "tipo": tipo}))
        return json.dumps({
            "ya_existia": False, "hash": "h1", "nombre": "descarga", "tipo": tipo or "pelicula",
            "progreso": "0.0%", "tamano_gb": 2.4, "velocidad_mb_s": 0.0, "seeders": 0,
            "eta_min": None, "estado_qbittorrent": "metaDL", "organizado": False,
        })

    @tool
    async def estado(hash: str | None = None) -> str:
        """Estado de las descargas: progreso, velocidad, ETA y si ya está en Jellyfin."""
        tool_calls.append(("estado", {"hash": hash}))
        return "[]"

    @tool
    async def biblioteca(tipo: Literal["pelicula", "serie"] | None = None, buscar: str | None = None) -> str:
        """Lista las películas o series que ya están en la biblioteca de Jellyfin. `buscar` filtra
        por palabras del nombre. Usala para conseguir el `nombre` exacto antes de `eliminar`."""
        tool_calls.append(("biblioteca", {"tipo": tipo, "buscar": buscar}))
        items = [
            {"nombre": "Interstellar.2014.1080p.BluRay", "tipo": "pelicula", "tamano_gb": 2.4},
            {"nombre": "The Sopranos (1999)", "tipo": "serie", "tamano_gb": 48.0, "temporadas": [1, 2, 3]},
        ]
        terms = (buscar or "").lower().split()
        return json.dumps([i for i in items if all(t in i["nombre"].lower() for t in terms)
                           and (tipo is None or i["tipo"] == tipo)])

    from movie_fetch.tools import apply_local_overrides

    @tool
    async def eliminar(
        nombre: str, tipo: Literal["pelicula", "serie"], temporada: int | None = None,
        borrar_descarga: bool = True,
    ) -> str:
        """Elimina de la biblioteca de Jellyfin una película, una serie o una temporada. `nombre`
        es el nombre EXACTO que devuelve `biblioteca`. No se puede deshacer: confirmá antes."""
        tool_calls.append(("eliminar", {"nombre": nombre, "tipo": tipo, "temporada": temporada}))
        return json.dumps({"eliminado": nombre, "tipo": tipo, "temporada": temporada,
                           "tamano_gb": 2.4, "descargas_borradas": [nombre]})

    # El gate de confirmación real, igual que con las tools del MCP
    return apply_local_overrides([buscar, descargar, estado, biblioteca, eliminar])


@pytest_asyncio.fixture
async def movie_agent(fake_movie_tools):
    from assistant.agent import build_agent

    return await build_agent(tools=fake_movie_tools)
