"""Adaptadores locales sobre las tools del MCP de movie-fetch.

`cancelar` saca una descarga de qBittorrent y `eliminar` borra una película o
serie de Jellyfin; las dos borran archivos y no se pueden deshacer. El server
sólo le pide al modelo que confirme antes, y eso no alcanza: ante un "sí" suelto
el modelo ya declaró operaciones como hechas sin ejecutarlas, o las ejecutó sin
preguntar. Acá les agregamos `user_confirmed`, igual que las tools `submit_*` de
finance: sin confirmación explícita la tool aborta sin tocar el server.
"""
from __future__ import annotations

import json
import logging
from typing import Literal, Optional

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

logger = logging.getLogger("consus-ai")

CANCELAR = "cancelar"
ELIMINAR = "eliminar"

_USER_CONFIRMED = Field(
    description=(
        "Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE, en el turno "
        "anterior, que quiere borrar ESO."
    )
)


class CancelarInput(BaseModel):
    hash: str = Field(description="`hash` de la descarga, obtenido con `estado` o `descargar`.")
    borrar_archivos: bool = Field(
        default=True,
        description="Borra también lo descargado de la carpeta de descargas.",
    )
    user_confirmed: bool = _USER_CONFIRMED


class EliminarInput(BaseModel):
    nombre: str = Field(description="Nombre EXACTO de la película o serie, tal como lo devuelve `biblioteca`.")
    tipo: Literal["pelicula", "serie"]
    temporada: Optional[int] = Field(
        default=None,
        description="Sólo series: borra únicamente esa temporada. Sin ella se borra la serie entera.",
    )
    borrar_descarga: bool = Field(
        default=True,
        description="Quita también de qBittorrent los torrents de esos archivos (es lo que libera espacio).",
    )
    user_confirmed: bool = _USER_CONFIRMED


def _with_confirmation(inner: BaseTool, args_schema: type[BaseModel]) -> BaseTool:
    async def confirmed(user_confirmed: bool, **kwargs):
        if not user_confirmed:
            logger.warning("%s called without user confirmation — aborting", inner.name)
            return json.dumps(
                {
                    "success": False,
                    "message": "No se borró nada: falta confirmación explícita del usuario.",
                },
                ensure_ascii=False,
            )
        return await inner.ainvoke(kwargs)

    return StructuredTool.from_function(
        coroutine=confirmed,
        name=inner.name,
        description=(
            (inner.description or "")
            + "\nPrimero preguntale al usuario si confirma, nombrando qué se borra; "
            "llamala con `user_confirmed=true` recién en el turno en que confirme."
        ),
        args_schema=args_schema,
    )


_GATED = {CANCELAR: CancelarInput, ELIMINAR: EliminarInput}


def apply_local_overrides(tools: list[BaseTool]) -> list[BaseTool]:
    """Reemplaza las tools del MCP que necesitan un adaptador local."""
    return [
        _with_confirmation(tool, _GATED[tool.name]) if tool.name in _GATED else tool
        for tool in tools
    ]
