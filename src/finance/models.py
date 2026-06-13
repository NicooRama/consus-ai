from typing import Literal, Optional

from pydantic import BaseModel, Field


ReceiveType = Literal["cash_ars", "cash_usd"]


class MoneyRequestParams(BaseModel):
    receive_amount: float = Field(description="Monto que el usuario va a recibir")
    receive_type: ReceiveType = Field(description="cash_ars (pesos argentinos en efectivo) o cash_usd (dólares en efectivo)")
    name: str = Field(description="Nombre completo del usuario")
    mail: str = Field(description="Email del usuario")
    phone: str = Field(description="Teléfono del usuario (10 caracteres)")
    time: str = Field(description="Hora del retiro en formato HH:mm")


class MoneyRequestResult(BaseModel):
    success: bool
    message: Optional[str] = None
    confirmation_url: Optional[str] = Field(default=None, alias="confirmationUrl")

    model_config = {"populate_by_name": True}


class ArcaBillingParams(BaseModel):
    amount: float = Field(description="Monto a facturar en pesos argentinos")


class ArcaBillingResult(BaseModel):
    success: bool
    message: Optional[str] = None


class ArcaBillingQueryResult(BaseModel):
    amount: float = Field(description="Monto total facturado en el año en curso, en pesos argentinos")
