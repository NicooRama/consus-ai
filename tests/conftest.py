import sys
from pathlib import Path
from unittest.mock import AsyncMock

from dotenv import load_dotenv

# Load .env before any test module evaluates os.getenv(...) at import time
# (e.g. the pytestmark skip in test_supervisor_e2e.py).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest
import pytest_asyncio


@pytest.fixture
def sample_products_payload():
    """Raw dicts matching the ProductStock schema. Used to build mock return values."""
    return [
        {
            "_id": "stock-cafe",
            "productId": "prod-cafe",
            "quantity": 5.0,
            "desiredQuantity": 10.0,
            "tags": [],
            "product": {
                "_id": "prod-cafe",
                "name": "Café molido marca X 500g",
                "image": "",
                "identifications": [],
                "categories": [],
            },
        },
        {
            "_id": "stock-agua",
            "productId": "prod-agua",
            "quantity": 3.0,
            "desiredQuantity": 6.0,
            "tags": [],
            "product": {
                "_id": "prod-agua",
                "name": "Agua mineral villa del sur 2.25L",
                "image": "",
                "identifications": [],
                "categories": [],
            },
        },
        {
            "_id": "stock-servilletas",
            "productId": "prod-servilletas",
            "quantity": 12.0,
            "desiredQuantity": 24.0,
            "tags": [],
            "product": {
                "_id": "prod-servilletas",
                "name": "Servilletas blancas",
                "image": "",
                "identifications": [],
                "categories": [],
            },
        },
    ]


@pytest.fixture
def update_mock():
    """Mock for StockearService.update_product_stock — exposed so tests can assert on calls."""
    return AsyncMock(return_value={"ok": True})


@pytest.fixture(autouse=True)
def mock_stockear_service(monkeypatch, sample_products_payload, update_mock):
    """Patch every StockearService method so tests don't hit the real backend."""
    from stockear.models import ProductStock
    from stockear.service import StockearService

    products = [ProductStock(**p) for p in sample_products_payload]

    monkeypatch.setattr(StockearService, "health_check", AsyncMock(return_value=True))
    monkeypatch.setattr(StockearService, "list_stock_products", AsyncMock(return_value=products))
    monkeypatch.setattr(StockearService, "update_product_stock", update_mock)


@pytest_asyncio.fixture
async def supervisor():
    from supervisor.agent import supervisor_agent
    return await supervisor_agent(response_mode="markdown")


@pytest_asyncio.fixture
async def supervisor_voice():
    from supervisor.agent import supervisor_agent
    return await supervisor_agent(response_mode="voice")
