"""Adaptadores locales sobre las tools del MCP de movie-fetch.

`cancelar` saca la descarga de qBittorrent y por defecto borra los archivos. El
server sólo le pide al modelo que confirme antes, y eso no alcanza: ante un "sí"
suelto el modelo ya declaró operaciones como hechas sin ejecutarlas, o las
ejecutó sin preguntar. Acá le agregamos `user_confirmed`, igual que las tools
`submit_*` de finance: sin confirmación explícita la tool aborta sin tocar el
server.
"""
from __future__ import annotations

import json
import logging

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

logger = logging.getLogger("consus-ai")

CANCELAR = "cancelar"


class CancelarInput(BaseModel):
    hash: str = Field(description="`hash` de la descarga, obtenido con `estado` o `descargar`.")
    borrar_archivos: bool = Field(
        default=True,
        description="Borra también lo descargado de la carpeta de descargas.",
    )
    user_confirmed: bool = Field(
        description=(
            "Solo true cuando el usuario haya confirmado EXPLÍCITAMENTE, en el turno "
            "anterior, que quiere cancelar ESA descarga."
        )
    )


def _wrap_cancelar(inner: BaseTool) -> BaseTool:
    async def cancelar(hash: str, user_confirmed: bool, borrar_archivos: bool = True):
        if not user_confirmed:
            logger.warning("cancelar called without user confirmation — aborting")
            return json.dumps(
                {
                    "success": False,
                    "message": "No se canceló nada: falta confirmación explícita del usuario.",
                },
                ensure_ascii=False,
            )
        return await inner.ainvoke({"hash": hash, "borrar_archivos": borrar_archivos})

    return StructuredTool.from_function(
        coroutine=cancelar,
        name=inner.name,
        description=(
            (inner.description or "")
            + "\nPrimero preguntale al usuario si confirma, nombrando la descarga; "
            "llamala con `user_confirmed=true` recién en el turno en que confirme."
        ),
        args_schema=CancelarInput,
    )


def apply_local_overrides(tools: list[BaseTool]) -> list[BaseTool]:
    """Reemplaza las tools del MCP que necesitan un adaptador local."""
    return [_wrap_cancelar(tool) if tool.name == CANCELAR else tool for tool in tools]
