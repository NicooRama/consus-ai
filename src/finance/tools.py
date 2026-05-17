import logging
from datetime import datetime
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from finance.models import MoneyRequestParams, MoneyRequestResult
from finance.service import FinanceService

logger = logging.getLogger("finance-ai")


class SubmitMoneyRequestInput(BaseModel):
    receive_amount: float = Field(description="Monto que el usuario va a recibir")
    receive_type: Literal["cash_ars", "cash_usd"] = Field(
        description="cash_ars (pesos argentinos en efectivo) o cash_usd (dólares en efectivo)"
    )
    time: str = Field(description="Hora del retiro en formato HH:mm (24 horas)")
    user_confirmed: bool = Field(
        description="Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE el resumen del pedido en el turno anterior"
    )


class FinanceToolkit:
    service: FinanceService

    def __init__(self, service: FinanceService):
        self.service = service

    def get_tools(self):
        @tool(args_schema=SubmitMoneyRequestInput)
        async def submit_money_request(
            receive_amount: float,
            receive_type: Literal["cash_ars", "cash_usd"],
            time: str,
            user_confirmed: bool,
        ) -> MoneyRequestResult:
            """Envía el pedido de cambio (USDT → ARS efectivo o USDT → USD efectivo) a la plataforma de VELC.

            REQUIERE confirmación explícita del usuario en el turno previo. Si `user_confirmed=False`,
            la tool aborta sin hacer la llamada. Antes de invocar esto:
            1. Recolectá todos los datos.
            2. Mostrá un resumen al usuario y pedile confirmación.
            3. Solo cuando el usuario diga "sí" / "confirmo" / equivalente, llamá esta tool con user_confirmed=True.
            """
            if not user_confirmed:
                logger.warning("submit_money_request called without user confirmation — aborting")
                return MoneyRequestResult(
                    success=False,
                    message="No se ejecutó: falta confirmación explícita del usuario.",
                )

            params = MoneyRequestParams(
                receive_amount=receive_amount,
                receive_type=receive_type,
                name="Nicolas Rama",
                mail="nicolaserama@gmail.com",
                phone="1141712591",
                time=time,
            )
            return await self.service.create_money_request(params, submit=True)

        @tool
        async def get_current_time() -> str:
            """Devuelve la fecha y hora actuales del usuario en formato ISO 8601 (YYYY-MM-DD HH:mm).
            Usalo cuando necesites resolver expresiones relativas como "ahora", "en una hora",
            "en 30 minutos", "esta tarde", etc., para calcular el campo `time` (HH:mm) del pedido.
            """
            now = datetime.now()
            formatted = now.strftime("%Y-%m-%d %H:%M")
            logger.info("[tool:get_current_time] returning %s", formatted)
            return formatted

        return [submit_money_request, get_current_time]
