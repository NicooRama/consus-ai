import logging
from datetime import datetime
from typing import List, Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from core.models import SemanticEvent
from finance.models import (
    ArcaBillingParams,
    ArcaBillingQueryResult,
    ArcaBillingResult,
    MoneyRequestParams,
    MoneyRequestResult,
)
from finance.service import FinanceService

logger = logging.getLogger("finance-ai")

SemanticEventType = Literal[
    "money_request_pending_confirmation",
    "money_request_submitted",
    "arca_billing_pending_confirmation",
    "arca_billing_submitted",
]


class SubmitMoneyRequestInput(BaseModel):
    receive_amount: float = Field(description="Monto que el usuario va a recibir")
    receive_type: Literal["cash_ars", "cash_usd"] = Field(
        description="cash_ars (pesos argentinos en efectivo) o cash_usd (dólares en efectivo)"
    )
    time: str = Field(description="Hora del retiro en formato HH:mm (24 horas)")
    user_confirmed: bool = Field(
        description="Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE el resumen del pedido en el turno anterior"
    )


class SubmitArcaBillingInput(BaseModel):
    amount: float = Field(description="Monto a facturar en pesos argentinos")
    user_confirmed: bool = Field(
        description="Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE el resumen de la factura en el turno anterior"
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

        @tool(args_schema=SubmitArcaBillingInput)
        async def submit_arca_billing(
            amount: float,
            user_confirmed: bool,
        ) -> ArcaBillingResult:
            """Emite / genera / crea una factura en ARCA (AFIP) por el monto indicado.

            REQUIERE confirmación explícita del usuario en el turno previo. Si `user_confirmed=False`,
            la tool aborta sin hacer la llamada. Antes de invocar esto:
            1. Recolectá el monto a facturar.
            2. Mostrá un resumen al usuario y pedile confirmación.
            3. Solo cuando el usuario diga "sí" / "confirmo" / equivalente, llamá esta tool con user_confirmed=True.
            """
            if not user_confirmed:
                logger.warning("submit_arca_billing called without user confirmation — aborting")
                return ArcaBillingResult(
                    success=False,
                    message="No se ejecutó: falta confirmación explícita del usuario.",
                )

            params = ArcaBillingParams(amount=amount)
            return await self.service.create_arca_billing(params, submit=True)

        @tool
        async def query_arca_billing() -> ArcaBillingQueryResult:
            """Consulta cuánto facturó el usuario en ARCA (AFIP) en lo que va del año en curso.

            Devuelve un objeto con `amount` (float, en pesos argentinos) — la suma total
            de los comprobantes emitidos desde el 1 de enero del año actual hasta hoy.

            Usala cuando el usuario pregunte cosas como "cuánto facturé este año",
            "cuánto llevo facturado", "cuánto facturé en ARCA", "consultame mi facturación", etc.
            NO requiere confirmación del usuario: es una consulta de solo lectura.
            """
            return await self.service.query_arca_billing()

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

        @tool
        async def final_response(
            event_type: SemanticEventType,
            payload: List[dict],
        ) -> str:
            """
            USALA SIEMPRE COMO ÚLTIMA TOOL para emitir el evento estructurado al usuario.

            Llamala una sola vez al final del turn. Los eventos posibles son:

            - "money_request_pending_confirmation": cuando ya recolectaste todos los datos
                y necesitás confirmación explícita del usuario ANTES de ejecutar el pedido.
                `payload` debe ser una lista de UN elemento con la forma:
                  [{
                    "receive_amount": <float>,
                    "receive_type": "cash_ars" | "cash_usd",
                    "time": "HH:mm",
                    "confirmation_message": "<pregunta verbatim, OBLIGATORIO incluir la hora>"
                  }]

            - "money_request_submitted": cuando ya ejecutaste `submit_money_request`. El
                `payload` debe ser una lista de UN elemento con el `MoneyRequestResult` que
                devolvió la tool (con `success`, `message`, etc.), sin recortes ni renombrar.

            - "arca_billing_pending_confirmation": cuando ya recolectaste el monto a facturar
                y necesitás confirmación explícita del usuario ANTES de emitir la factura.
                `payload` debe ser una lista de UN elemento con la forma:
                  [{
                    "amount": <float>,
                    "confirmation_message": "<pregunta verbatim que incluya el monto>"
                  }]

            - "arca_billing_submitted": cuando ya ejecutaste `submit_arca_billing`. El
                `payload` debe ser una lista de UN elemento con el `ArcaBillingResult` que
                devolvió la tool (con `success`, `message`), sin recortes ni renombrar.

            NO llames a `final_response` para errores ni para pedir aclaraciones por
            datos faltantes — para esos casos respondé al supervisor en texto natural.
            """
            event = SemanticEvent(
                source="finance",
                type=event_type,
                payload=payload,
            )
            return event.model_dump_json()

        return [
            submit_money_request,
            submit_arca_billing,
            query_arca_billing,
            get_current_time,
            final_response,
        ]
