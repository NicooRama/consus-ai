from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Union


class ProductIdentification(BaseModel):
    model_config = {"populate_by_name": True}
    id: Optional[str] = Field(default=None, alias="_id")
    type: str  # 'UPC' | 'EAN' | 'SKU' | 'PLU' | 'SID' | 'RID'
    value: str
    shopId: Optional[str] = None


class Product(BaseModel):
    model_config = {"populate_by_name": True}
    id: str = Field(alias="_id")
    name: str
    group: Optional[str] = None
    image: str
    identifications: List[ProductIdentification] = []
    unit: Optional[str] = None
    quantity: Optional[int] = None
    isVariableQuantity: Optional[bool] = False
    shopTypes: Optional[List[str]] = []
    categories: List[str] = []


class ProductStock(BaseModel):
    model_config = {"populate_by_name": True}
    id: str = Field(alias="_id")
    product: Product
    productId: str
    quantity: float
    desiredQuantity: float
    tags: List[Union[str, dict]] = []

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, v):
        return [t["name"] if isinstance(t, dict) else t for t in v]

class ReducedProductStock(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    id: str = Field(alias="_id")
    name: str
    image: str
    # El backend manda presentaciones fraccionarias (1.35 L, 0.35 kg) y `unit`
    # vacío para los productos que se cuentan por unidad.
    unit: Optional[str] = ""
    presentationQuantity: float = 0
    quantity: float
    desiredQuantity: float
    stockLevel: Optional[str] = None


class UpdatedProductStock(BaseModel):
    model_config = {"populate_by_name": True}
    id: str = Field(alias="_id")
    name: str
    image: str
    prevStockQuantity: float
    newStockQuantity: float
    desiredQuantity: float

class RefundLimit(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    value: float
    type: Optional[str] = None


class Discount(BaseModel):
    """Descuento vigente de supermercado devuelto por `search_discounts`."""

    model_config = {"populate_by_name": True, "extra": "allow"}
    id: Optional[str] = Field(default=None, alias="_id")
    name: str
    shopId: str
    description: Optional[str] = None
    value: Optional[float] = None
    type: Optional[str] = None
    weekDays: List[str] = []
    channels: List[str] = []
    bank: Optional[str] = None
    benefit: Optional[str] = None
    paymentMethods: List[str] = []
    refundLimit: Optional[RefundLimit] = None
    conditions: List[str] = []


class CheapestPrice(BaseModel):
    model_config = {"extra": "allow"}
    shopId: str
    price: float


class ShopPrice(BaseModel):
    model_config = {"extra": "allow"}
    shopId: str
    name: Optional[str] = None
    # Los productos discontinuados vienen SIN `price` (sólo `listPrice: 0`).
    price: Optional[float] = None
    listPrice: Optional[float] = None
    available: Optional[bool] = None
    url: Optional[str] = None


class ProductPriceComparison(BaseModel):
    """Precio de un producto en cada super, devuelto por `compare_product_prices`."""

    model_config = {"extra": "allow"}
    name: str
    ean: Optional[str] = None
    image: Optional[str] = None
    cheapest: Optional[CheapestPrice] = None
    shops: List[ShopPrice] = []


class ShoppingListItem(BaseModel):
    """Renglón de la lista de compras: texto libre + cantidad."""

    model_config = {"populate_by_name": True, "extra": "allow"}
    id: Optional[str] = Field(default=None, alias="_id")
    name: str
    quantity: float = 1
    # Foto de referencia; la completa el server en segundo plano, puede faltar.
    image: Optional[str] = None


class ShoppingListShopTotal(BaseModel):
    model_config = {"extra": "allow"}
    shopId: str
    total: float = 0
    found: int = 0
    missing: List[str] = []


class ShoppingListItemShop(BaseModel):
    model_config = {"extra": "allow"}
    shopId: str
    product: Optional[str] = None
    price: Optional[float] = None
    url: Optional[str] = None


class ShoppingListItemResult(BaseModel):
    model_config = {"populate_by_name": True, "extra": "allow"}
    id: Optional[str] = Field(default=None, alias="_id")
    name: str
    quantity: float = 1
    found: bool = False
    image: Optional[str] = None
    byShop: List[ShoppingListItemShop] = []


class ShoppingListSearch(BaseModel):
    """Resultado de `search_shopping_list_in_shops`."""

    model_config = {"extra": "allow"}
    shops: List[str] = []
    recommendedShop: Optional[ShoppingListShopTotal] = None
    totals: List[ShoppingListShopTotal] = []
    items: List[ShoppingListItemResult] = []
