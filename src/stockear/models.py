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
    model_config = {"populate_by_name": True}
    id: str = Field(alias="_id")
    name: str
    image: str
    unit: str
    presentationQuantity: int
    quantity: float
    desiredQuantity: float


class UpdatedProductStock(BaseModel):
    model_config = {"populate_by_name": True}
    id: str = Field(alias="_id")
    name: str
    image: str
    prevStockQuantity: float
    newStockQuantity: float
    desiredQuantity: float