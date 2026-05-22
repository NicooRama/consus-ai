import logging
from typing import Optional, List, Dict, Any

from core.api_client import ApiClient
from stockear.models import ProductStock, ReducedProductStock, UpdatedProductStock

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
        self.api = ApiClient(base_url, api_key, logger_name="stockear-ai")
        self._initialized = True

    async def health_check(self) -> bool:
        return await self.api.health()

    async def list_stock_products(self, stock_level: Optional[str] = None) -> List[ReducedProductStock]:
        params = {"filters": f"stockLevel={stock_level}"} if stock_level else None
        data = await self.api.get("/api/stock/products", params=params)
        products = [ProductStock(**item) for item in data]
        reduced = [
            ReducedProductStock(
                _id=p.id,
                name=p.product.name,
                image=p.product.image,
                unit=p.product.unit or "",
                presentationQuantity=p.product.quantity or 0,
                quantity=p.quantity,
                desiredQuantity=p.desiredQuantity,
            )
            for p in products
        ]
        logger.info("Fetched %d products", len(reduced))
        return reduced

    async def update_product_stock(self, product_id: str, stock_data: Dict[str, Any]) -> UpdatedProductStock:
        current = await self.api.get("/api/stock/products")
        prev_raw = next((p for p in current if p.get("_id") == product_id), None)
        if prev_raw is None:
            raise ValueError(f"Product stock {product_id!r} not found")
        prev = ProductStock(**prev_raw)
        await self.api.patch(
            f"/api/stock/products/{product_id}", json=stock_data
        )
        logger.info("Stock updated successfully for product %s", product_id)
        return UpdatedProductStock(
            _id=prev.id,
            name=prev.product.name,
            image=prev.product.image,
            prevStockQuantity=prev.quantity,
            newStockQuantity=float(stock_data.get("quantity", prev.quantity)),
            desiredQuantity=prev.desiredQuantity,
        )

    async def list_order_templates(self) -> List[Dict[str, Any]]:
        return await self.api.get("/api/orders/templates", params={"full": "true"})

    async def create_order_from_template(self, template_id: str) -> Dict[str, Any]:
        return await self.api.post(f"/api/orders/{template_id}", timeout=300.0)
