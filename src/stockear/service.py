import logging
from typing import Optional, List, Dict, Any
import httpx

from stockear.models import ProductStock

logger = logging.getLogger("stockear-ai")


class StockearService:
    _instance: Optional["StockearService"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, base_url: str, api_key: Optional[str] = None):
        if getattr(self, "_initialized", False):
            return
        self.base_url = base_url
        self.headers = {
            "Content-Type": "application/json",
            **({"x-api-key": api_key} if api_key else {})
        }
        self._initialized = True

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(verify=False) as client:
                response = await client.get(f"{self.base_url}/api/health")
                response.raise_for_status()
                return True
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False

    async def list_stock_products(self) -> List[ProductStock]:
        logger.info("Fetching stock products from API")
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.get(f"{self.base_url}/api/stock/products", headers=self.headers)
            response.raise_for_status()
            products = [ProductStock(**item) for item in response.json()]
            logger.info(f"Fetched {len(products)} products")
            return products

    async def update_product_stock(self, product_id: str, stock_data: Dict[str, Any]) -> Dict[str, Any]:
        logger.info(f"Updating stock for product {product_id}: {stock_data}")
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.patch(
                f"{self.base_url}/api/stock/products/{product_id}",
                json=stock_data,
                headers=self.headers
            )
            response.raise_for_status()
            logger.info(f"Stock updated successfully for product {product_id}")
            return response.json()

    async def list_order_templates(self) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(verify=False) as client:
            response = await client.get(f"{self.base_url}/api/orders/templates", params={"full": "true"}, headers=self.headers)
            response.raise_for_status()
            return response.json()

    async def create_order_from_template(self, template_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(verify=False, timeout=300.0) as client:
            response = await client.post(f"{self.base_url}/api/orders/{template_id}", headers=self.headers)
            response.raise_for_status()
            return response.json()
