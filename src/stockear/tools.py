from langchain_core.tools import tool

from core.config import config
from stockear.service import StockearService
from pydantic import BaseModel, Field

class UpdateProductStockInput(BaseModel):
    product_id: str = Field(description="ID del producto en stock (no del producto en general)")
    quantity: int = Field(description="Cantidad a establecer")

class StockearToolkit:
    service: StockearService

    def __init__(self):
        self.service = StockearService(
            base_url=config.stockear['base_url'],
            api_key=config.stockear['api_key'],
        )
    
    def get_tools(self):
        @tool
        async def list_stock_products():
            """Lista todos los productos en stock del usuario"""
            return await self.service.list_stock_products()

        @tool(args_schema=UpdateProductStockInput)
        async def update_quantity_to_product_stock(product_id: str, quantity: int):
            """Modifica la cantidad de un producto en el stock"""
            return await self.service.update_product_stock(product_id, {"quantity": quantity})

        return [
            list_stock_products,
            update_quantity_to_product_stock,
            # update_product_stock,
            # list_order_templates,
            # create_order_from_template,
        ]

    
    async def update_product_stock(self, product_id: str, stock_data: dict):
        return await self.service.update_product_stock(product_id, stock_data)
    
    async def list_order_templates(self):
        return await self.service.list_order_templates()
    
    async def create_order_from_template(self, template_id: str):
        return await self.service.create_order_from_template(template_id)
    