"""Tools locales de finanzas.

Son las únicas que todavía no viven en un server MCP. Siguen el mismo contrato
que las tools MCP: devuelven JSON como string, y `core.tool_events` se encarga
de traducir ese resultado al evento estructurado que consume la app.

El flujo es siempre `prepare_*` (arma y devuelve el resumen a confirmar) →
el usuario confirma → `submit_*` (ejecuta). El resumen lo construye Python, no
el LLM, así el monto y la hora del mensaje de confirmación no se pueden
inventar. Cuando exista el MCP de finanzas debería exponer el mismo par de
tools por operación.
"""
import json
import logging
from datetime import datetime

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from core.formatting import format_amount
from finance.models import (
    ArcaBillingParams,
    MoneyRequestParams,
    ReceiveType,
)
from finance.service import FinanceService

logger = logging.getLogger("finance-ai")

_RECEIVE_TYPE_LABELS: dict[str, str] = {
    "cash_ars": "pesos en efectivo",
    "cash_usd": "dólares en efectivo",
}


def _json(payload: list[dict]) -> str:
    return json.dumps(payload, ensure_ascii=False)


class PrepareMoneyRequestInput(BaseModel):
    receive_amount: float = Field(description="Monto que el usuario va a recibir")
    receive_type: ReceiveType = Field(
        description="cash_ars (pesos argentinos en efectivo) o cash_usd (dólares en efectivo)"
    )
    time: str = Field(description="Hora del retiro en formato HH:mm (24 horas)")


class SubmitMoneyRequestInput(PrepareMoneyRequestInput):
    user_confirmed: bool = Field(
        description="Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE el resumen del pedido en el turno anterior"
    )


class PrepareArcaBillingInput(BaseModel):
    amount: float = Field(description="Monto a facturar en pesos argentinos")


class SubmitArcaBillingInput(PrepareArcaBillingInput):
    user_confirmed: bool = Field(
        description="Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE el resumen de la factura en el turno anterior"
    )


class FinanceToolkit:
    service: FinanceService

    def __init__(self, service: FinanceService):
        self.service = service

    def get_tools(self):
        @tool(args_schema=PrepareMoneyRequestInput)
        async def prepare_money_request(
            receive_amount: float,
            receive_type: ReceiveType,
            time: str,
        ) -> str:
            """Arma el resumen de un pedido de cambio (USDT → ARS o USD en efectivo) para que el usuario lo confirme.

            LLAMALA SIEMPRE antes de `submit_money_request`, apenas tengas los tres
            datos. NO ejecuta el pedido: sólo devuelve el resumen y es lo que hace
            que la app le muestre al usuario el pedido a confirmar.
            """
            symbol = "$" if receive_type == "cash_ars" else "US$"
            label = _RECEIVE_TYPE_LABELS[receive_type]
            message = (
                f"Vas a retirar {format_amount(receive_amount, symbol)} en {label} "
                f"a las {time}. ¿Confirmás el pedido?"
            )
            logger.info("[tool:prepare_money_request] %s", message)
            return _json(
                [
                    {
                        "receive_amount": receive_amount,
                        "receive_type": receive_type,
                        "time": time,
                        "confirmation_message": message,
                    }
                ]
            )

        @tool(args_schema=SubmitMoneyRequestInput)
        async def submit_money_request(
            receive_amount: float,
            receive_type: ReceiveType,
            time: str,
            user_confirmed: bool,
        ) -> str:
            """Envía el pedido de cambio a la plataforma de VELC. EJECUTA la operación.

            REQUIERE que el usuario haya confirmado explícitamente el resumen que
            devolvió `prepare_money_request` en el turno anterior. Si
            `user_confirmed=False`, la tool aborta sin llamar al backend.
            """
            if not user_confirmed:
                logger.warning("submit_money_request called without user confirmation — aborting")
                return _json(
                    [
                        {
                            "success": False,
                            "message": "No se ejecutó: falta confirmación explícita del usuario.",
                        }
                    ]
                )

            params = MoneyRequestParams(
                receive_amount=receive_amount,
                receive_type=receive_type,
                name="Nicolas Rama",
                mail="nicolaserama@gmail.com",
                phone="1141712591",
                time=time,
            )
            result = await self.service.create_money_request(params, submit=True)
            return _json([result.model_dump(by_alias=True)])

        @tool(args_schema=PrepareArcaBillingInput)
        async def prepare_arca_billing(amount: float) -> str:
            """Arma el resumen de una factura de ARCA (AFIP) para que el usuario la confirme.

            LLAMALA SIEMPRE antes de `submit_arca_billing`, apenas sepas el monto.
            NO emite la factura: sólo devuelve el resumen y es lo que hace que la
            app le muestre al usuario la factura a confirmar.
            """
            message = f"Vas a emitir una factura por {format_amount(amount)} en ARCA. ¿Confirmás?"
            logger.info("[tool:prepare_arca_billing] %s", message)
            return _json([{"amount": amount, "confirmation_message": message}])

        @tool(args_schema=SubmitArcaBillingInput)
        async def submit_arca_billing(amount: float, user_confirmed: bool) -> str:
            """Emite la factura en ARCA (AFIP). EJECUTA la operación.

            REQUIERE que el usuario haya confirmado explícitamente el resumen que
            devolvió `prepare_arca_billing` en el turno anterior. Si
            `user_confirmed=False`, la tool aborta sin llamar al backend.
            """
            if not user_confirmed:
                logger.warning("submit_arca_billing called without user confirmation — aborting")
                return _json(
                    [
                        {
                            "success": False,
                            "message": "No se ejecutó: falta confirmación explícita del usuario.",
                        }
                    ]
                )

            result = await self.service.create_arca_billing(ArcaBillingParams(amount=amount), submit=True)
            return _json([result.model_dump()])

        @tool
        async def query_arca_billing() -> str:
            """Consulta cuánto facturó el usuario en ARCA (AFIP) en lo que va del año en curso.

            Devuelve `amount` (float, en pesos argentinos): la suma de los comprobantes
            emitidos desde el 1 de enero del año actual hasta hoy.

            Usala para "cuánto facturé este año", "cuánto llevo facturado", "mi
            facturación en ARCA", etc. Es SOLO LECTURA: no requiere confirmación.
            """
            result = await self.service.query_arca_billing()
            return _json([result.model_dump()])

        @tool
        async def get_current_time() -> str:
            """Devuelve la fecha y hora actuales del usuario en formato YYYY-MM-DD HH:mm.

            Usala para resolver expresiones relativas como "ahora", "en una hora",
            "en 30 minutos" o "esta tarde", y calcular el campo `time` (HH:mm) del pedido.
            """
            formatted = datetime.now().strftime("%Y-%m-%d %H:%M")
            logger.info("[tool:get_current_time] returning %s", formatted)
            return formatted

        return [
            prepare_money_request,
            submit_money_request,
            prepare_arca_billing,
            submit_arca_billing,
            query_arca_billing,
            get_current_time,
        ]
