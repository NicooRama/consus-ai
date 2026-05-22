import logging
from typing import List, Literal, Optional

from langchain_core.tools import tool

from core.models import SemanticEvent
from power_sandwiches.models import (
    SandwichesRequest,
    SandwichesResponse,
    TargetPowerInput,
)
from power_sandwiches.service import PowerSandwichesService

logger = logging.getLogger("power-sandwiches-ai")

SemanticEventType = Literal["sandwiches_created"]


class PowerSandwichesToolkit:
    service: PowerSandwichesService

    def __init__(self, service: PowerSandwichesService):
        self.service = service

    def get_tools(self):
        @tool
        async def create_sandwiches(
            powers: List[TargetPowerInput],
            multiplayer: Optional[bool] = False,
            noHerba: Optional[bool] = False,
        ) -> SandwichesResponse:
            """
            Genera sandwiches creativos (combinaciones de fillings + condiments) que satisfacen los `powers` pedidos.

            Argumentos:
            - powers: lista de 1 a 3 `TargetPowerInput`. Cada uno con:
                * mealPower: nombre (Egg, Catching, Exp. Point, Item, Raid, Sparkling, Title, Humungo, Teensy, Encounter) o índice 0-9.
                * type: nombre del tipo Pokémon (Normal, Fighting, ... Fairy, All) o índice 0-18. OPCIONAL solo para Egg Power.
                * level: 1, 2 o 3.
            - multiplayer: si True, aumenta los topes de ingredientes (12 fillings / 8 condiments). Default False (6/4).
            - noHerba: si True, excluye soluciones que requieran Herba Mystica. Default False.

            Devuelve `SandwichesResponse` con `count` y una lista de `Sandwich` (fillings, condiments, powers resultantes, piezas a descartar, score).

            NOTA: el endpoint puede tardar 1-10 segundos según cuán restringido sea el pedido.
            """
            logger.info(
                "[tool:create_sandwiches] called powers=%r multiplayer=%r noHerba=%r",
                powers,
                multiplayer,
                noHerba,
            )
            request = SandwichesRequest(
                powers=powers,
                multiplayer=multiplayer,
                noHerba=noHerba,
            )
            result = await self.service.create_sandwiches(request)
            logger.info("[tool:create_sandwiches] returning %d sandwich(es)", result.count)
            return result

        @tool
        async def final_response(
            event_type: SemanticEventType,
            payload: List[dict],
        ) -> str:
            """
            USALA SIEMPRE COMO ÚLTIMA TOOL para emitir el evento estructurado al usuario.

            Llamala una sola vez al final del turn, después de haber generado los sandwiches.
            El `payload` debe ser la lista de sandwiches tal cual los devolvió `create_sandwiches.sandwiches`,
            sin recortes, sin renombrar campos.

            `event_type` MAPEO obligatorio:
            - `create_sandwiches` → "sandwiches_created"

            Si `create_sandwiches` devolvió `count=0`, igual llamá a `final_response` con `payload=[]`.
            """
            logger.info("[tool:final_response] event_type=%r payload_len=%d", event_type, len(payload))
            event = SemanticEvent(
                source="power_sandwiches",
                type=event_type,
                payload=payload,
            )
            return event.model_dump_json()

        return [create_sandwiches, final_response]
