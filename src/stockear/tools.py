from langchain_core.tools import tool
from typing import List, Literal, Optional

from core.config import config
from core.models import SemanticEvent
from stockear.service import StockearService
from pydantic import BaseModel, Field

SemanticEventType = Literal["stock_listed", "stock_updated"]

class UpdateProductStockInput(BaseModel):
    product_id: str = Field(description="ID del producto en stock (no del producto en general)")
    quantity: int = Field(description="Cantidad a establecer")

StockLevel = Literal["none", "low", "high", "full"]

class ProductListParams(BaseModel):
    stock_level: Optional[StockLevel] = Field(
        default=None,
        description=(
            "OPCIONAL. Omitilo (no envíes el campo) si querés TODOS los productos del stock. "
            "Solo pasalo cuando el usuario pida explícitamente un nivel: "
            "'none' (sin stock), 'low' (stock bajo), 'high' (stock alto), 'full' (stock completo). "
            "NUNCA llames varias veces a esta tool con distintos stock_level para 'juntar todo' — "
            "una sola llamada SIN stock_level ya devuelve el listado completo."
        ),
    )

class StockearToolkit:
    service: StockearService

    def __init__(self):
        self.service = StockearService(
            base_url=config.stockear['base_url'],
            api_key=config.stockear['api_key'],
        )
    
    def get_tools(self):
        @tool
        async def list_stock_products(params: ProductListParams):
            """Lista los productos del stock del usuario.

            Por defecto devuelve TODOS los productos. Usá `stock_level` SOLO
            si el usuario pidió explícitamente filtrar por un nivel
            ('listame los productos sin stock', 'qué tengo con stock bajo',
            etc.). Para 'listame mis productos' / 'mi stock' / 'todo lo que
            tengo' → llamá UNA sola vez sin `stock_level`.
            """
            return await self.service.list_stock_products(params.stock_level)

        @tool(args_schema=UpdateProductStockInput)
        async def update_quantity_to_product_stock(product_id: str, quantity: int):
            """Modifica la cantidad de un producto en el stock"""
            return await self.service.update_product_stock(product_id, {"quantity": quantity})

        @tool
        async def final_response(
            event_type: SemanticEventType,
            payload: List[dict],
        ) -> str:
            """
            USALA SIEMPRE COMO ÚLTIMA TOOL para emitir el evento estructurado al usuario.

            Llamala una sola vez al final del turn, después de haber recolectado/modificado
            datos del stock. El `payload` debe ser la lista literal que devolvió la tool
            previa, sin recortes, sin renombrar campos, sin agregar nada.

            `event_type` MAPEO obligatorio según la tool previa:
            - `list_stock_products`             → "stock_listed"
            - `update_quantity_to_product_stock` → "stock_updated"

            Si la tool previa devolvió `[]`, igual llamá a `final_response` con `payload=[]`.
            Para `update_quantity_to_product_stock` (que devuelve UN producto), envolvelo en
            una lista de un elemento: `payload=[<producto>]`.
            """
            event = SemanticEvent(
                source="stockear",
                type=event_type,
                payload=payload,
            )
            return event.model_dump_json()

        return [
            list_stock_products,
            update_quantity_to_product_stock,
            final_response,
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
    