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
